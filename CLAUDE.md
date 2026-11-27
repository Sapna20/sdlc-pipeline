# sdlc-pipeline

A general-purpose agentic SDLC pipeline for Claude Code. It takes a plain-language
requirement and produces a spec, a plan, code, tests and a review, with deterministic
quality gates between stages and a final SHIP/BLOCK release decision.

## Repository structure
- `.claude/skills/`   reusable know-how: spec-writer, planner, spring-boot-conventions, acceptance-testing
- `.claude/agents/`   role definitions: developer, tester, reviewer
- `.claude/hooks/`    deterministic guardrails: security_guard, check_runner_guard (+ run_check), log_tool_call
- `.claude/settings.json`  registers the hooks
- `pipeline/`         orchestrator (run.py), gates (gates.py), metrics report, intervention log, prompts
- `tests/`            unit tests for hooks and gates + dry runs with a fake Claude
- `examples/`         sample projects to run the pipeline on
- `docs/`             how it works, how to run it, adoption note, evaluation log

## How stages work
- Every stage reads its input from a file and writes its output to a file in `.pipeline/`. Never rely on chat history.
- A stage may start only when the previous stage's gate passed.
- Never skip, weaken or edit a gate to make it pass. Report the failure instead.

## Security rules
- Never read, print or commit `.env` files, API keys, tokens or passwords.
- Secrets come from environment variables only. Never hard-code them.
- Never run destructive commands (`rm -rf`, `git push --force`, dropping databases).

## Working style
- For any change larger than one file, show a short plan first and wait for approval.
- Keep changes small; one concern per commit.
- After changing pipeline code, run: `python3 -m unittest discover -s tests -t .`
