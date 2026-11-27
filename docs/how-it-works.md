# How the pipeline works

This is the study guide. If you can explain every section of this page in your own words, you can defend the design.

## 1. The big picture

```
requirement.md + project.json            (written by a human)
        │
        ▼
┌─ run.py (Python harness: decides the order, never the model) ────────────────────────────┐
│                                                                                             │
│  SPEC ──gate──► PLAN ──gate──► BUILD ──gate──► TEST ──gate──► REVIEW ──gate──► RELEASE     │
│  spec-writer    planner        developer       tester         reviewer         re-verify   │
│  skill          skill          agent           agent          agent (Opus)     → SHIP/BLOCK │
│                                  ▲               │               │                          │
│                                  └─ failing tests ┘               │                          │
│                                  └────────── Critical/High findings                         │
│                                                                                             │
│  Human checkpoint after SPEC · max 3 attempts per stage · run-log.jsonl for every attempt  │
└─────────────────────────────────────────────────────────────────────────────────────────────┘
```

## 2. Stages

| Stage | Who does it | Reads | Writes | Gate checks (deterministic) |
|---|---|---|---|---|
| spec | `spec-writer` skill (Sonnet) | requirement.md, project.json | `.pipeline/spec.md` | required sections; AC-1..n with no gaps; every AC has Given/When/Then; no TBD/TODO |
| plan | `planner` skill (Sonnet) | spec.md | `.pipeline/plan.md` | every task has Files: and ACs:; every AC covered; no unknown ACs |
| build | `developer` agent (Sonnet) | spec, plan | code + `.pipeline/dev-notes.md` | gate **re-runs the build**; scans all code for secrets; dev-notes maps every AC |
| test | `tester` agent (Sonnet) | spec, dev-notes, code | acceptance tests + `.pipeline/test-report.json` | gate **re-runs the tests** and reads the JUnit XML: every AC has a passing `ac<n>_` test; the report must match the real results |
| review | `reviewer` agent (**Opus**, read-only) | everything | `.pipeline/review.json` | valid findings with file and fix; every AC checked; no Critical/High |
| release | `gates.release_gate` (no AI) | final code | `.pipeline/decision.json` | re-runs build and tests and re-checks the review on the final code → SHIP or BLOCK |

Every gate also checks the output file was written **during this stage**, so a stale file from an earlier run can't pass.

## 3. Design decisions, and why

**A script orchestrates, not an orchestrator agent.**
The order of stages is fixed and known in advance, so it belongs in code. An "orchestrator agent" would spend tokens deciding something that never changes, and could skip a step. Agents do the work that needs judgment (writing specs, code, tests, reviews). The harness does everything that should be predictable (order, gates, retries, limits). This is Anthropic's "workflow vs agent" distinction applied deliberately.

**Each stage is an isolated session, handing over through files (context management).**
Each stage runs as its own `claude -p` session with only the files it needs. No stage inherits another's conversation, so context stays small and focused, and a stage can be re-run from its input files alone (`--from build`). The agent files in `.claude/agents/` are the single source of each role's instructions, model and tools. The harness loads them as the role prompt of each headless session, which gives the same isolation as a subagent but with the script controlling when each one runs. The same files also work as normal subagents when you use Claude Code interactively.

**Least-privilege tools, per stage, enforced twice.**
`--allowedTools` limits each stage's tools (the reviewer has no Bash and no Edit). The security hook also limits which **paths** each stage may write: the tester cannot touch `src/main`, the reviewer can only write `review.json`, and no stage can edit `.claude/`. So the tester cannot "fix" a failing test by changing the code, and nobody can weaken the guardrails.

**Rules guide; hooks and gates enforce.**
`CLAUDE.md`, skills and agent prompts are guidance, and the model usually follows them. Anything that must **never** happen is enforced deterministically:
- `security_guard` (PreToolUse) blocks secrets files, hard-coded secrets, dangerous commands, commits during stages, and writes outside the stage's allowed paths.
- `check_runner_guard` (PreToolUse) blocks raw `mvn`/`npm test` and forces them through `run_check.py`.
- The gates re-check every output.

**Gates don't trust the agents.**
The tester writes a report, but the gate re-runs the tests and compares the report with the JUnit XML. A dishonest or mistaken report fails. The release gate re-verifies everything on the final code.

**Failures are routed, and retries are bounded.**
A gate failure becomes feedback for the next attempt. Failing tests and Critical/High review findings go back to the **developer** (the code is wrong), then through test and review again. Missing tests go back to the **tester**. Each stage gets at most 3 attempts, then the run stops and asks for a human. If the agent process itself fails (not installed, not logged in, usage limit), the run stops immediately instead of wasting attempts.

**A different model reviews the code.**
The developer and tester use Sonnet; the reviewer uses Opus. The review also uses a specific checklist (ACs, security, correctness, maintainability, weak tests) and a fresh context. This reduces, but doesn't remove, the bias of the same model family reviewing its own output. The deterministic gates are the second line of defense.

**Huge outputs are kept out of the context window.**
Build and test logs can be thousands of lines. A hook cannot rewrite a command's output after it runs, so `check_runner_guard` blocks noisy commands up front and `run_check.py` prints the first 40 lines, the error lines from the middle and the last 40, with `[TRUNCATED lines a-b]` markers, and saves the full log to `.pipeline/logs/`.

**Human in the loop where it matters most.**
After the spec, a human approves (or edits) it before any code is written, because a wrong spec is the most expensive mistake. Committing, pushing and deploying stay human actions (the security hook blocks `git commit/push` inside stages).

## 4. Observability: what gets recorded

| File | What's in it |
|---|---|
| `.pipeline/run-log.jsonl` | every stage attempt: model, cost (USD), input/output/cache tokens, turns, duration, gate result and reasons |
| `.pipeline/logs/tool-calls.jsonl` | every tool call (stage, attempt, tool, file or command), from the PostToolUse hook |
| `.pipeline/logs/security.jsonl` | every action the security hook blocked, and why |
| `.pipeline/logs/check-*.log` | full build and test logs |
| `.pipeline/interventions.jsonl` | every time a human stepped in (logged with `pipeline/intervene.py`) |
| `.pipeline/run-summary.md` | all of the above rolled up per run: cost table, cost share by stage, gate catches, blocks, interventions |

Cost and tokens come from `claude -p --output-format json`, which reports `total_cost_usd` and token usage per call. For traces in a dashboard, Claude Code can also export OpenTelemetry to Langfuse (see `running.md`).

## 5. How the course concepts map to this repo

| Concept | Where |
|---|---|
| Rules | `CLAUDE.md`, `pipeline/prompts/_common.md` |
| Skills | `.claude/skills/*` (loaded only when a stage needs them) |
| Agents / subagents | `.claude/agents/*` (role, model, tools) |
| Hooks | `.claude/hooks/*`, registered in `.claude/settings.json` |
| Harness and loop | `pipeline/run.py` (order, gates, routing, attempt limits, stop conditions) |
| Context management | isolated sessions, file handoffs, output truncation, small rule files |
| Model selection | Sonnet for building, Opus for review, set per stage |
| Evaluation | gates per stage, the release gate, tests in `tests/`, the evaluation log |
| Observability | run log, tool-call log, security log, run summary |
| Security | security_guard hook, path policy per stage, secret scan in the build gate, reviewer checklist |

## 6. Known limitations (say these before the panel finds them)
- **Conventions:** the skills are written for Java Spring Boot. Another stack needs its own conventions skill and test-name convention (a "re-skin").
- **Secret detection** is pattern-based: it catches common key formats and `key = "literal"` assignments, but not every possible secret, and can occasionally flag a harmless string.
- **The dry-run tests** prove the harness logic, not the quality of the model's code. Real quality evidence comes from real runs: gate catches, review findings and your intervention log.
- **Requirement ambiguity** is resolved by the spec writer's assumptions, which is why the human checkpoint is after the spec.
- **Cost on a subscription:** `total_cost_usd` shows what the run would cost at API prices. Interactive usage limits apply separately.
