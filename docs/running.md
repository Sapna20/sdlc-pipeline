# Running the pipeline

## Prerequisites (Mac)
- Claude Code installed and logged in with your subscription (`claude`, then `/status`)
- No `ANTHROPIC_API_KEY` set in your shell (`echo $ANTHROPIC_API_KEY` prints nothing), or Claude Code would bill the API instead of your subscription
- Python 3 (`python3 --version`)
- For Spring Boot projects: Java 17+ and Maven (`java -version`, `mvn -v`). Install with `brew install openjdk maven` if missing.

## 1. Check the pipeline itself (no AI, about 5 seconds)
```bash
cd sdlc-pipeline
python3 -m unittest discover -s tests -t .
```
All tests should pass. They check the hooks, the gates and five dry-run scenarios with a fake Claude.

## 2. First real run: the task-tracker example
Keep target projects **outside** the pipeline repo, each in its own folder (ideally its own Git repo):
```bash
cp -r examples/task-tracker ../task-tracker
cd ../task-tracker && git init && cd ../sdlc-pipeline
python3 pipeline/run.py --project ../task-tracker
```
What you'll see:
1. **spec**: Claude writes `.pipeline/spec.md`. The gate checks it, then the run **pauses for your approval**. Open the spec and read it. Press Enter to approve, or edit it and type `e`.
2. **plan → build → test → review**: each stage prints its gate result, cost, turns and time.
3. **release**: SHIP or BLOCK, with the reasons.

A full run on a small API can take 20–60 minutes of agent time. Each stage runs as a headless Claude Code session (`claude -p`).

## 3. Read the results
| Look at | For |
|---|---|
| `.pipeline/run-summary.md` | cost per stage, gate catches, security blocks, interventions |
| `.pipeline/spec.md`, `plan.md`, `dev-notes.md`, `test-report.json`, `review.json` | each stage's output |
| `.pipeline/decision.json` | SHIP/BLOCK and why |
| `.pipeline/logs/` | full build/test logs, every tool call, every security block |

## 4. Log every time you step in
```bash
python3 pipeline/intervene.py --project ../task-tracker --stage build --kind fix \
  --minutes 10 --caused-by me --note "Maven wasn't installed; installed it and re-ran from build"
```
Log the small ones and the ones that were your own fault too. The evaluation depends on an honest log.

## 5. Resume instead of starting over
```bash
python3 pipeline/run.py --project ../task-tracker --from build
```
Stages before `--from` are not re-run; their files in `.pipeline/` are reused.

## 6. Change models, tools, limits or checkpoints
Edit `pipeline/config.json` (stage tools, timeouts, `max_attempts_per_stage`, `human_checkpoints`). Change a role's model in its `.claude/agents/<name>.md` frontmatter. Re-run the unit tests after any change.

## 7. Optional: traces in Langfuse
Claude Code can export OpenTelemetry telemetry. Follow Langfuse's Claude Code integration guide (langfuse.com/integrations/developer-tools/claude-code) to set the environment variables in the terminal you run `pipeline/run.py` from. The pipeline's own logs work without it.

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `stopped: agent process failed ...` | `claude` not found, not logged in, or a usage limit was hit. Run `claude` interactively to see the error. |
| A stage fails 3 times | Read the gate reasons in the console or the summary. Fix the cause (often an environment issue), log an intervention, then `--from <stage>`. |
| "Blocked by check_runner_guard" in the logs | Expected: the agent tried raw `mvn`; it's told to use `run_check.py`, and usually retries correctly. |
| Test gate: "no JUnit results found" | Check `test_reports_glob` in project.json matches where your build writes JUnit XML. |
