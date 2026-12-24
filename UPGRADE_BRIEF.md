# UPGRADE BRIEF: bug fixes, a modern chat UI, and a live-feeling voice mode

Give this file to the coding agent. Put it in the repo root. First message to the agent:

> Read AGENTS.md, PRD.md and this UPGRADE_BRIEF.md. Commit the current working state, create the branch `ui-v2`, and do the phases in order. After each phase, run its checks, commit, and give me a 5-line plain-English summary.

---

## 0. Context and ground rules

The app already works: RAG, MCP + Postgres, guardrails, ticket tool, text chat and basic voice. All 11 evaluation questions
must keep passing. Today is **Thu 24 Dec 2026**. The assignment deadline is **Mon 28 Dec, 8:16 PM IST**.
Plan: Thu = Phase U0 to U2, Fri = U3 to U4, Sat = U5, Sun = U6 plus Loom. Cut order if time runs short: U4, then the light theme, then Kokoro.

Everything in `AGENTS.md` still applies. In particular:
- **One pipeline.** Text and voice use the same guardrails. No copied guard code.
- **Free only.** No paid services. Do NOT use Gemini Live or OpenAI Realtime. They send audio straight to the model and
  skip our text guardrails (injection check, PII redaction), which the assignment requires for voice.
- Keep code simple and explainable. The owner must explain it in an interview.
- Do not weaken a test to make it pass. Check library docs before using any API.
- Work on branch `ui-v2`. The current **Streamlit** UI stays working until the new UI passes all checks (see U2).
- Note: `PRD.md` and `AGENTS.md` say Gradio, but the app was built with **Streamlit**. Streamlit is the truth. Write this in `docs/DECISIONS.md` and fix the PRD wording.

## Problems seen in the running app (fix first)

1. The mic produced text the user never said: *"Let's talk about it in the comments and we'll see you in the next one."*
   This is a known Whisper hallucination on silent or noisy audio.
2. The short follow-up message "My ticket raised" got "I'm having a temporary problem" and then
   "The model is temporarily unavailable". Likely causes: free-tier rate limit, and a classifier that fails closed on
   every error, including rate limits.
3. The UI looks basic. Voice is only record, wait, then play.

---

## Phase U0: Bug fixes (P0, do first)

### U0.1 Stop speech-to-text hallucinations
- Use faster-whisper with `vad_filter=True`, `condition_on_previous_text=False`, a `no_speech_threshold`, and
  `language="en"`. Check the current parameter names in the installed version.
- Reject a recording if it is shorter than about 0.4 s, or if it has almost no speech after VAD.
- Add a **phantom phrase filter** (case-insensitive, in one list in `app/voice/stt.py`): "thanks for watching",
  "see you in the next one", "in the comments", "subscribe", "like and subscribe", "thank you." when it is the whole
  transcript, "you" when it is the whole transcript, and similar. If the whole transcript matches, treat it as no speech.
- When there is no speech: do NOT call the pipeline. Show "I didn't catch that. Please try again." Add the reason in debug.
- Add unit tests with sample phantom strings, and a test that real sentences are not filtered.

### U0.2 Better LLM error handling
- In `app/llm.py`, classify errors: `rate_limit` (429), `overloaded` (503), `auth` (bad key), `timeout`, `other`.
- Each has its own friendly message. For rate limit: "The free AI quota is busy. Retrying in N seconds." Never show raw exceptions.
- Retry with exponential backoff and jitter (max about 3 tries, total under about 20 s).
- **Automatic fallback:** after retries fail on `rate_limit` or `overloaded`, try a second model. This is `GEMINI_FALLBACK_MODEL`
  if set, otherwise the OpenAI-compatible provider if configured. Add the new variables to `.env.example`.
- On startup, make one tiny LLM call and log a clear status (OK, bad key, quota). Show a small banner in the UI if not OK.
- The guard classifier must not fail closed on a rate limit with a scary message. Use the fallback model first. If it still
  fails, return the `error` refusal text and set `verdict=error` (this is not a security verdict).

### U0.3 Fewer LLM calls and better context for short messages
- Give the classifier the **last 2 chat turns** as context, so replies like "My ticket raised", "yes please", "thanks" are judged
  in context and are not marked off-topic. Keep the classifier rule: unsure + short + polite = `ok`.
- Add an allow-list shortcut for pure acknowledgements ("thanks", "ok", "hi", "hello", "yes", "no", "thank you")
  that skips the LLM classifier. The regex injection check still runs first.
- Cache classifier results for identical messages for 5 minutes (in memory).

**Verify U0:** (a) feed 3 silent or noise audio files to STT: no pipeline call, no fake text. (b) Simulate a 429 in a unit test:
fallback is used, and the user sees a friendly message. (c) Conversation "raise a ticket for my laptop" then "My ticket raised"
works. (d) `pytest -q` is green and `scripts/run_eval.py` gives 11 of 11.

---

## Phase U1: Streaming backend (P0)

Goal: the UI can show the answer as it is written, and voice can start speaking the first sentence early.

- Add `handle_message_stream(...)` in `app/pipeline.py`: an async generator that yields events:
  - `{"type": "status", "text": "Checking company policies…"}` (from tool calls: policies, leave balance, creating ticket)
  - `{"type": "sentence", "text": "..."}` (complete sentences that already passed the output guard)
  - `{"type": "final", "result": PipelineResult}` (full answer, sources, tools, verdict, debug, timings)
  - `{"type": "blocked", ...}` for input-guard refusals (no streaming needed)
- **Guards must still work while streaming.** Input guard runs fully before anything else. For output, buffer text until a
  sentence ends, then run PII redaction and the canary check on that sentence (and on a rolling buffer, so a canary or PII
  split across chunks is caught). If the canary appears, stop the stream and send the injection refusal. Never send raw,
  un-redacted text to the client.
- Keep ONE implementation: `handle_message(...)` must call the stream and collect the final result. Do not duplicate logic.
- Support cancel: if the consumer stops (client disconnected), cancel the agent task cleanly.
- Add `spoken_sentences` rules: for `channel="voice"`, each sentence event has markdown stripped, and the `Sources:` line is never spoken.

**Verify U1:** test that the streamed text equals the non-stream answer; PII split across chunks is redacted; a canary in the
stream is blocked; cancel works. Eval still 11 of 11.

---

## Phase U2: New web UI (P0)

### Technology decision
Replace Streamlit with **FastAPI + one static frontend** (plain HTML, CSS and JavaScript, no Node build step), served by the existing
`app` service on port 7860 so `docker-compose.yml` does not change. Keep the existing Streamlit UI (move it to `app/ui_streamlit.py`, or leave it where it is) and choose with
`UI=web|streamlit` (default `web` only after all U2 checks pass). Streamlit cannot do the orb animation, live captions, browser-side silence detection or barge-in well, because it re-runs the whole script on every interaction. That is why voice mode needs the web layer. Vendor any JS library (markdown renderer, sanitizer) into
`app/web/static/vendor/` so the demo never depends on a CDN. Fonts: Inter with a system-font fallback.

### Backend API (`app/web/api.py`)
| Endpoint | What it does |
|---|---|
| `GET /` | Serves the page |
| `GET /api/config` | App name (`APP_NAME`, default "Nimbus Helpdesk"), employees list, LLM status |
| `POST /api/chat` | Body: text, employee_id, history, channel. Response: **streamed events** (Server-Sent Events over fetch). Uses `handle_message_stream` |
| `POST /api/voice/transcribe` | Audio file in, transcript out (with the U0.1 filter) |
| `POST /api/tts` | Sentence in, mp3 bytes out (edge-tts) |

Security for the web layer: validate `employee_id` against the seeded list; max upload 5 MB and max 30 s of audio; simple
per-IP rate limit; same-origin only; add a Content-Security-Policy header; never put model text into the page with raw
`innerHTML` (render markdown, then sanitize); the client may send history, but the server still applies every guard.

### Look and feel (what to build)
- **Layout:** slim collapsible left sidebar (app name, employee switcher, New chat, Details toggle, theme toggle).
  Main area is one **centered column, about 760 px wide**, lots of white space.
- **Empty state:** large greeting "Hi Rohan, how can I help?" (use the employee's first name) with 4 suggestion chips
  (policy, leave balance, raise a ticket, a harmless injection example labelled "Try to trick me").
- **Messages:** the user message is a soft bubble on the right. The assistant message is plain text on the page background
  (no heavy bubble), with a small avatar. Markdown support: lists, bold, links, code. Copy button on hover.
- **Streaming:** text appears sentence by sentence with a subtle fade. While the agent works, show small status steps that
  update in place ("Checking company policies…", "Looking up your leave balance…", "Creating your ticket…") and collapse when
  the answer starts. A thinking indicator with three animated dots until the first sentence.
- **Sources:** small clickable chips under the answer (for example `leave_policy.md · Carry Forward`). Click opens a small
  popover with the chunk text. The database source chip shows "HR database".
- **Refusals** look different from normal answers: calm style and a small shield icon, no red error look.
- **Composer:** rounded input pill fixed at the bottom. Auto-growing textarea. Enter sends, Shift+Enter makes a new line.
  Buttons: mic (dictate into the box), voice mode (waveform icon), send. Disable send while a reply is streaming and show Stop.
- **Details drawer** (hidden by default): guard verdict and reason, tools called, retrieved chunks with distances, timings
  (STT, guard, agent, TTS). This keeps the main screen clean but still shows the work to the reviewer.
- **Theme:** dark and light with `prefers-color-scheme` plus a toggle. Warm neutral palette, ONE accent color. CSS variables for
  all colors. Suggested start: light background `#faf9f6`, dark `#1e1e1c`, text `#1f1f1d` / `#ecebe6`, accent `#5b6cff`. Rounded corners 12 to 16 px.
- **Polish:** smooth scroll to the newest message, keyboard focus states, `aria-label`s, `prefers-reduced-motion` support,
  works on a phone-width screen. Show the LLM status banner from U0.2 when needed.
- Employee switch starts a fresh chat. The header shows the logged-in employee name.

**Verify U2:** every question in `tests/questions.yaml` works from the browser. Streaming shows status steps. Source chips open.
Blocked messages show the refusal style. Page works at 390 px width. Lighthouse accessibility score is 90 or more if easy to run.
Keep `UI=streamlit` working as a fallback until all of this is checked, and note the decision in `docs/DECISIONS.md`.

---

## Phase U3: Live voice mode, level 1 (P0)

A full-screen **voice mode** opened from the waveform button in the composer.

### Screen
- Dark, calm full-screen overlay. A big animated **orb** in the center with four states:
  - **idle:** slow breathing
  - **listening:** reacts to the microphone volume (use a Web Audio `AnalyserNode`)
  - **thinking:** slow rotating gradient or soft pulse
  - **speaking:** pulses with the assistant's audio volume (analyser on the playing audio)
- Build the orb with CSS gradients, blur and transforms or a small canvas. No heavy library. Respect reduced motion.
- **Live captions** under the orb: what the user said (final transcript) and the assistant's sentence being spoken, in sync.
- Controls: mute mic, end (close the overlay), and a small "tap to talk" fallback. A short hint line: "Use headphones for the best result."
- When voice mode closes, the conversation (transcripts and answers) stays in the normal chat.

### Conversation flow
1. The user opens voice mode and taps the orb (or it starts listening after permission).
2. The browser records with `getUserMedia` (`echoCancellation`, `noiseSuppression`, `autoGainControl` on) using MediaRecorder.
3. **End-of-speech detection in the browser:** simple volume-based detector. Speech starts above a threshold, ends after
   about 1.0 s of silence. Minimum 0.4 s of speech, maximum 30 s. Tune thresholds on a real laptop mic.
4. Send audio to `/api/voice/transcribe` (U0.1 filter applies). Show the transcript as the user's caption and as a chat message.
5. Call `/api/chat` with `channel="voice"` and read the sentence events.
6. For each sentence: call `/api/tts`, queue the mp3, and **start playing the first sentence while the next ones are still being
   generated**. Keep a small audio queue so playback is smooth with no gaps.
7. Blocked messages (injection, off-topic, privacy) are spoken too, with the same fixed refusal text.
8. After the assistant finishes, go back to **listening** automatically (see U4 for the hands-free loop). In level 1, a tap may be acceptable if hands-free is not ready yet.

### Rules for spoken answers
- Voice answers are short: at most 3 sentences (the `channel="voice"` hint). No markdown, no `Sources:` line spoken.
  After the answer, show the source chips on screen only.
- If TTS fails (no internet), show captions only and a small notice. Never crash.
- If the mic permission is denied, show a friendly message that explains it works on `localhost` or HTTPS.
- Timings go to the Details drawer. Targets: first audio within about 6 seconds after the user stops speaking on a normal laptop.

**Verify U3:** speak "How many leave days do I have left?" and hear the answer, with the first sentence starting before the whole
answer is done. Speak an injection and hear the refusal. Silence or background noise produces no fake text. The orb changes state correctly.

---

## Phase U4: Hands-free and interruption (P1, only if U0 to U3 are done)

- **Hands-free loop:** after the assistant finishes speaking, listen again automatically. The user can talk back and forth with no taps.
- **Barge-in:** if the user starts speaking while the assistant is talking, immediately stop playback, clear the audio queue,
  cancel the in-flight `/api/chat` request (this cancels the agent on the server, see U1), and start listening.
  Use a slightly higher volume threshold while the assistant is speaking to avoid echo false triggers, and ignore sounds shorter than about 250 ms.
- Add a 90-second idle timeout that closes voice mode politely.
- Use plain browser code. Do NOT add Pipecat, LiveKit or Vapi unless the custom loop clearly fails and the reason is written in `docs/DECISIONS.md`.

**Verify U4:** a 3-turn spoken conversation with no taps. Interrupting the assistant mid-sentence stops it within about half a second. No audio overlap.

---

## Phase U5: Tests and documentation (P0)

- Add tests: stream and non-stream parity, PII across chunk boundaries, canary in the stream, phantom-phrase filter,
  LLM error classification and fallback, API tests with FastAPI TestClient (chat events, blocked cross-employee request,
  invalid employee id rejected, oversized upload rejected).
- Re-run `python -m scripts.run_eval`. It must show 11 of 11 PASS. Save the new `docs/test_results.md`.
- Update the README: new screenshots or a short GIF (UI and voice mode), the new architecture diagram (streaming and the web layer),
  a "Voice mode" section (how it works, headphones tip, browser support, why we did NOT use Gemini Live or Realtime: it would skip
  the same text guardrails), the new env variables, and an honest "limitations" list.
- Update `docs/DECISIONS.md` with the UI technology choice, VAD thresholds, and fallback model choice.
- Keep `.env.example` complete, including `APP_NAME`, `UI`, `GEMINI_FALLBACK_MODEL`.

## Phase U6: Hardening (P0)

- Fresh-clone test: new folder, `cp .env.example .env`, add key, `docker compose up --build`, open the URL. Everything works,
  including voice mode on `localhost`.
- Test with `LLM_PROVIDER=openai_compat` once.
- Check the logs contain no raw PII. Check `git grep -i key` shows no secrets.
- Check the image still builds in a reasonable time, and that startup is under about 60 seconds after the first build.
- Merge `ui-v2` into `main` only when the Definition of Done below is complete.

---

## Fallback route: stay on Streamlit (only if the FastAPI UI is not finished by Fri 25 Dec night)

If time runs out, polish the existing Streamlit app instead of leaving it basic. All of this is possible in Streamlit:
- Use `st.chat_message` and `st.chat_input`, and `st.write_stream` fed by `handle_message_stream` (needs U0 and U1 first).
- Use `st.status` for the step labels ("Checking company policies…"), and `st.pills` or buttons for the suggestion chips.
- Add custom CSS with `st.markdown(..., unsafe_allow_html=True)`: centered column about 760 px, warm palette, rounded bubbles, hide the default header and footer.
- Put the debug info in `st.expander("Details")`. Show source chips as small styled badges with the chunk text in a popover.
- Voice: keep `st.audio_input`, play the answer with autoplay, and show a small animated orb with `st.components.v1.html`
  (CSS animation only, with states set from Python). Say honestly in the README that it is push-to-talk, not hands-free.
- Store chat history in `st.session_state`. Do not start the pipeline outside a button or chat-input callback, or it will run again on every rerun.
- Do the U0 fixes and the U1 streaming either way. They help both routes.

## Do not

- Do not use Gemini Live, OpenAI Realtime, or any speech-to-speech API.
- Do not add Node.js, a bundler, or a big frontend framework. Plain HTML, CSS and JS only.
- Do not let a model answer reach the browser without passing the output guard.
- Do not remove the old UI until the new one passes U2.
- Do not change the policy documents, SQL seed, or test expectations to hide problems.

## Definition of done

- [ ] No fake speech text from silence or noise. Phantom phrases are filtered
- [ ] Rate limit gives a friendly message, an automatic fallback, and never a raw error
- [ ] "My ticket raised" style follow-ups work in context
- [ ] New UI: greeting, suggestion chips, streaming with status steps, source chips, details drawer, dark and light theme, mobile-friendly
- [ ] Voice mode: orb with 4 states, live captions, sentence-by-sentence audio, same guardrails as text
- [ ] (P1) Hands-free loop and barge-in work
- [ ] 11 of 11 evaluation questions PASS, unit tests green
- [ ] README and DECISIONS updated, fresh-clone `docker compose up --build` works
- [ ] Final report to the owner: what changed, which files matter, what to say about it in the interview
