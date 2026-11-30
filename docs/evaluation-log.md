# Evaluation log

Fill this in as you run the pipeline. It becomes the evidence for the "Impact, Evaluation & Learnings" slide.
Write the acceptance criteria and baseline **before** each run, not after.

## Run 1: task-tracker (the task the pipeline was built on)
**Acceptance criteria (written before running):**
- [ ] Pipeline completes with SHIP
- [ ] Every AC in the approved spec has a passing `ac<n>_` test
- [ ] No Critical/High review findings left open

**Baseline:** how long would this take you by hand? ___8hrs___ hours

| Metric | Value |
|---|---|
| Result | SHIP / BLOCK |
| Wall-clock time (start → decision) | |
| Agent time (from run-summary) | |
| Cost at API prices (from run-summary) | |
| Stage attempts / gate failures caught | |
| Security blocks | |
| Human interventions (count, total minutes) | |

**Interventions (copy from run-summary, add context):**
| Time | Stage | What happened | Caused by | Fixed how | Minutes |
|---|---|---|---|---|---|

## Run 2: interview-coach backend (a different, unseen task)
Same tables. Then the **re-skinning ledger**:
| Artifact | Kept / Re-authored / Modified | Notes |
|---|---|---|
| pipeline/run.py, gates.py | | |
| .claude/agents/* | | |
| .claude/hooks/* | | |
| .claude/skills/spec-writer, planner | | |
| .claude/skills/spring-boot-conventions | | |

If you had to change `run.py`, `gates.py` or the agents, that's a **coupling finding**: write down where and why.

## Verdict
- Reusable? GO / NO-GO, and why (cite the numbers above)
- What I'd fix first:
- The one metric to judge it on going forward (and its baseline):
