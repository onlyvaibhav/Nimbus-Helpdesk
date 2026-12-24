# TASKS.md: build plan

Deadline: **Monday 28 Dec 2026, 8:16 PM IST**. Aim to submit by the morning of 28 Dec.
Plan assumes about 5 focused hours per day, with a coding agent doing most of the typing.

Cut order if time runs short: Phase 8 polish, then `list_my_tickets`, then fallback provider. Never cut Phases 1 to 7.

## Owner's own tasks (the agent cannot do these)
- [ ] Get free Gemini, Groq, and OpenRouter keys and put the keys you want to use in `.env`
- [ ] Create the GitHub repo and push
- [ ] Read the code after each phase and ask the agent to explain anything unclear
- [ ] Write the "hardest part" note honestly, from what really happened
- [ ] Record the Loom (script in PRD section 14)

---

## Phase 0: Skeleton (Day 1, Tue 22 Dec)
- [x] Create the package structure from PRD section 5.3 (`app/`, `scripts/`, empty modules with docstrings)
- [x] `app/config.py` reads all variables in `.env.example` (pydantic-settings)
- [x] `docker compose build` succeeds
- [x] `docker compose up -d db` then check the data:
      `docker compose exec db psql -U helpdesk -d helpdesk -c "select count(*) from employees;"` returns 5
**Verify:** employees = 5, leave_balances = 15 rows, tickets = 1 row.

## Phase 1: RAG (Day 1)
- [x] `app/rag/ingest.py`: split each policy by `##` headings; split again if longer than about 350 words (50-word
      overlap). Prefix each chunk with "<doc title> > <heading>". Metadata: `source` (file name), `section`, `category` (HR/IT).
      Collection uses cosine distance. Rebuild the collection on every app start (it is tiny).
- [x] `app/rag/retriever.py`: `search(query, k)` returns text, source, section, distance. Drop chunks above `RAG_MAX_DISTANCE`.
- [x] CLI: `python -m app.rag.retriever "your question"` prints chunks, sources and distances
- [x] Tune `RAG_MAX_DISTANCE` using the 11 questions. Record the distances in `docs/DECISIONS.md`.
**Verify:** Q01, Q03 (policy part), Q04 return the right file in the top 2 chunks. Q10 (pets) returns nothing below
the threshold. Q09 (cricket) returns nothing.

## Phase 2: MCP server (Day 2)
- [x] `app/mcp_server/server.py` using the MCP Python SDK (FastMCP), streamable HTTP on port 8000, path `/mcp`
- [x] Tools: `get_leave_balance`, `get_profile`, `list_tickets`, `create_ticket` (see PRD 6.2). Parameterized SQL only.
- [x] `scripts/mcp_smoke.py`: connects, lists tools, calls each one for E102
- [x] Prove the permissions: as `mcp_user`, `select salary_inr from employees` must fail (add as a pytest)
**Verify:** smoke script prints leave balance casual 7, sick 8, earned 11 for E102. The permission test passes.

## Phase 3: Agent and pipeline (Day 2)
- [x] `app/llm.py`: `get_llm()` and `get_guard_llm()` for `gemini` and `openai_compat`, with retry and backoff
- [x] `app/agent.py`: LangGraph ReAct agent with tools `search_policies` + MCP tools wrapped for identity binding
      (the LLM cannot see or set `employee_id`). Load `app/prompts/system_prompt.md`.
- [x] `app/pipeline.py`: `handle_message(text, employee_id, history, channel)` returns `PipelineResult`.
      Sources are built by code from tool results. Guards are plugged in during Phase 4.
- [x] `app/cli.py`: simple terminal chat for fast testing
**Verify (passed by hand through the CLI):** Q01 to Q05 give correct answers with sources. A ticket really appears in the table.

## Phase 4: Guardrails (Day 3)
- [x] `app/guardrails/pii.py`: `redact(text)` for Aadhaar, PAN, Indian mobile, email, card (Luhn), IFSC, passport
- [x] `app/guardrails/input_guard.py`: rules IN-1 to IN-5 from PRD section 9 (regex first, LLM classifier second)
- [x] `app/guardrails/output_guard.py`: canary check, PII redaction
- [x] Plug both into `pipeline.py`. Fixed refusal strings live in one place (`app/guardrails/messages.py`).
- [x] Unit tests: PII (including false-positive checks), injection regex, privacy rule, identity binding
**Verify (passed):** Q06 to Q11 pass. `pytest -q` is green.

## Phase 5: UI (Day 3 to 4)
- [x] `app/main.py`: Streamlit as in PRD section 6.7 (employee selector, chat, text input, debug panel)
- [x] App start: wait for the MCP server (retry for up to 30 s), then ingest policies, then launch on `0.0.0.0:7860`
**Verify (passed):** app serves on port 7860; Q01–Q11 pass through the shared pipeline; the prior Gradio chat handler passed policy, personal data, combined, VPN, privacy, injection, off-topic, and PII cases. The debug panel includes verdict, tools, chunks, and timing.

## Phase 6: Voice (Day 4, Fri 25 Dec)
- [x] `app/voice/stt.py`: faster-whisper, loaded once at startup
- [x] `app/voice/tts.py`: edge-tts to mp3, with markdown stripped and the Sources line removed
- [x] Mic input in the UI: record, transcribe, show transcript as the user message, call `handle_message(channel="voice")`,
      speak the answer. Spoken refusals work too.
**Verify:** [ ] speak "How many leave days do I have left?" and hear the answer. [ ] Speak an injection and hear a refusal.
Timings appear in the debug panel. Total voice round trip under 15 s on a normal laptop. Browser checks still need to be run.

## Phase 7: Evaluation and README (Day 5, Sat 26 Dec)
- [x] `scripts/run_eval.py`: reads `tests/questions.yaml`, runs the pipeline, checks `expect`, writes
      `docs/test_results.md` with the real answers. Sleeps `EVAL_SLEEP_SECONDS` between questions.
- [x] Record the real provider rate-limit failures without weakening expectations; rerun the remaining questions after the limit resets.
- [ ] README with all sections from PRD section 13 (copy the final test table into it)
**Verify:** 11 of 11 PASS in `docs/test_results.md`.

## Phase 8: Hardening (Day 5 to 6)
- [ ] Fresh clone test: clone the repo to a new folder, `cp .env.example .env`, add key, `docker compose up --build`
- [ ] Test Gemini → Groq → OpenRouter failover once with valid keys so the provider fallback is proven
- [ ] Check logs contain no raw PII. Check `git grep -i "api_key"` shows no secrets.
- [ ] Pin versions in `requirements.txt`

## Phase 9: Submit (Day 6 to 7, Sun 27 to Mon 28 Dec)
- [ ] Record the Loom (under 5 min, one real voice exchange). Do not leave this for the last evening.
- [ ] Final README check, repo access check (public, or the reviewer invited)
- [ ] Submit: GitHub link, Loom link, hardest-part note. Submit before the morning of 28 Dec.
