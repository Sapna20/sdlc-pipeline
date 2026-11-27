# Adoption note: run this pipeline on your own project

**What you get:** a pipeline that turns a plain-language requirement into a reviewed, tested implementation and tells you whether to ship it. It refuses to ship when tests fail or the review finds Critical/High issues. Trust a BLOCK; it means a gate found something real.

## Before your first run (about 1–2 hours)
1. **Install and check** (10 min): Claude Code logged in, Python 3, your build tool. Run `python3 -m unittest discover -s tests -t .` and get all green.
2. **Create `project.json`** for your project (10 min): `build_cmd`, `test_cmd` and `test_reports_glob` (where JUnit XML lands). Copy `examples/task-tracker/project.json` and change the values.
3. **Re-skin for a different stack** (only if not Java Spring Boot, about 1 hour):
   - add `.claude/skills/<your-stack>-conventions/SKILL.md` (copy the Spring one's structure, replace every rule)
   - in `acceptance-testing/SKILL.md`, keep the `ac<n>_` test-name rule but change the test style
   - list the new skill in `.claude/agents/developer.md`
   - add your noisy build commands to `check_runner_guard.py`
4. **Write `requirement.md`** in plain language (15 min). Say what the user needs, not how to build it.

## What you must NOT change
- The stage order, gates and routing in `pipeline/run.py` and `pipeline/gates.py`, unless you treat it as a fork and own it. The validation above no longer applies to a fork.
- The security hook's rules, without re-running `tests/test_hooks.py`. If those tests don't pass, your guardrail is decorative.

## What still needs a human, every time
- Writing the requirement, and **approving the spec** at the checkpoint.
- The final decision to merge and deploy. The pipeline recommends; you decide.
- Committing and pushing (blocked inside stages on purpose).

## Known rough edges
- The conventions are Java Spring Boot only; other stacks need a re-skin (step 3).
- A full run takes 20–60 minutes of agent time on a small API, and uses your Claude plan's usage.
- Secret detection is pattern-based; it won't catch every possible secret.

## If something goes wrong
Read `.pipeline/run-summary.md` first: it lists every gate failure with its reason. Then see `docs/running.md` → Troubleshooting.
