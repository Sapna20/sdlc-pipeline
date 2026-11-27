# sdlc-pipeline

An agentic SDLC pipeline for Claude Code: plain-language requirement → spec → plan → code → tests → review → **SHIP / BLOCK**.

- **Agents do the judgment work** (spec, plan, code, tests, review). **A Python harness controls the flow** (order, quality gates, retries, limits).
- **Every stage is gated** by deterministic checks that re-run the build and tests themselves instead of trusting the agents.
- **Hooks enforce what rules can only suggest:** no secrets, no dangerous commands, and each stage can only write its own files.
- **Every run is measured:** cost, tokens, turns and time per stage, every tool call, every security block and every human intervention.

## Quick start
```bash
python3 -m unittest discover -s tests -t .          # check the pipeline (no AI, ~5 s)
cp -r examples/task-tracker ../task-tracker
python3 pipeline/run.py --project ../task-tracker   # real run with Claude Code
```

## Docs
- [How it works](docs/how-it-works.md): architecture and design decisions
- [Running it](docs/running.md): setup, first run, reading results, troubleshooting
- [Adoption note](docs/adoption-note.md): using it on your own project
- [Evaluation log](docs/evaluation-log.md): fill in as you run it

## Layout
```
.claude/   agents/ skills/ hooks/ settings.json   ← copied into each target project on every run
pipeline/  run.py gates.py claude_runner.py report.py intervene.py config.json prompts/
tests/     hook + gate unit tests, dry-run scenarios with a fake Claude
examples/  task-tracker (Spring Boot)
docs/
```
