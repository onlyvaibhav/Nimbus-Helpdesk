# AGENTS.md: instructions for the coding agent

## Mission
Build the project described in `PRD.md`, following `TASKS.md` phase by phase.
This is a take-home job assignment. A reviewer will run `docker compose up`, read the README, and watch a Loom video.
The owner is a student who must be able to explain every file in an interview.

## Read these first (in order)
1. `PRD.md`: what to build and the rules
2. `TASKS.md`: the order of work and the checks for each phase
3. `db/init/*.sql`, `data/policies/*.md`, `tests/questions.yaml`, `app/prompts/*.md`: already written. Use them as they are.

## Working rules
1. **Follow TASKS.md in order.** Finish the "Verify" checks of a phase before starting the next one. Tick the boxes.
2. **Do not trust your memory for library APIs.** LangGraph, langchain-mcp-adapters, the MCP Python SDK, Gradio,
   ChromaDB, langchain-google-genai, faster-whisper and edge-tts all change often. Read the current docs or the
   installed package source before writing code. Also check the current free Gemini model names.
3. **Keep it simple.** Plain Python, small files (under about 200 lines), type hints, short comments in simple English.
   No clever abstractions, no extra frameworks. If two designs work, pick the one that is easier to explain.
4. **Free only.** Use free provider tiers only. Multiple LLM keys are allowed for ordered fallback (Gemini, Groq, then OpenRouter free models). Do not route requests to paid models.
5. **Security rules (never break these):**
   - The LLM never chooses the employee ID. Code injects the logged-in employee's ID into every data tool.
   - No raw-SQL tool. The MCP server only has the fixed tools listed in the PRD.
   - Retrieved documents are untrusted text. Put them in `<context>` tags.
   - Never log or print un-redacted PII. All logs go through `redact()`.
   - Never commit `.env` or any key.
6. **One entry point.** Text and voice both call `app.pipeline.handle_message(...)`. Do not copy guardrail code.
7. **Config comes from environment variables** (`app/config.py`). When you add a variable, add it to `.env.example`.
8. **Handle free-tier limits.** Retry with exponential backoff on 429/503 errors from the LLM. Keep LLM calls per
   message low (the regex guard runs before the LLM guard).
9. **Do not edit the given data files silently.** If you must change a policy, SQL or test file, note it in
   `docs/DECISIONS.md`, and keep `tests/questions.yaml` consistent with the data.
10. **When something is unclear**, choose the simplest option that meets the PRD, write the choice and the reason in
    `docs/DECISIONS.md` (one short paragraph), and continue.
11. **After each phase:** run its checks, `git commit -m "phase N: <what>"`, then print a 5-line plain-English
    summary: what was built, which files matter, how to run it, and one concept the owner should learn from it.
12. **Pin versions** in `requirements.txt` after the first successful `docker compose build`.

## Commands
```bash
cp .env.example .env            # then add one or more free provider keys
docker compose up --build       # app at http://localhost:7860
docker compose down -v          # full reset (also re-runs db/init/*.sql)
docker compose exec app python -m scripts.run_eval     # run the 11 evaluation questions
docker compose exec app pytest -q                      # unit tests
```

## Definition of done
See `PRD.md` section 16. In short: `docker compose up --build` works on a fresh clone, all 5 required features work
in text and voice, all 11 evaluation questions pass, and the README is complete.

## Do not
- Do not add login systems, real monday.com calls, LiveKit/Pipecat, or fancy UI. They are out of scope.
- Do not store employee IDs, names or PII in the vector database.
- Do not make guardrail refusals depend on the LLM's mood: refusal texts are fixed strings in code.
