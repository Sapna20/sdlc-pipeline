---
name: acceptance-testing
description: How to write one automated acceptance test per acceptance criterion so the test gate can prove every AC is covered and passing - naming convention, test style for Spring Boot (MockMvc) and the test-report.json format. Use in the test stage.
---

# Acceptance testing

## The one rule the gate depends on
Every acceptance criterion `AC-<n>` gets at least one test whose **method name starts with `ac<n>_`**, for example `ac1_createsTaskWithValidTitle`. The test gate reads the JUnit XML reports and matches this prefix to prove each AC has a passing test. A test without the prefix doesn't count toward coverage.

## Spring Boot style
- Put acceptance tests in `src/test/java/<base package>/acceptance/<Feature>AcceptanceTest.java`.
- Use `@SpringBootTest` + `@AutoConfigureMockMvc` and `MockMvc` to call the real HTTP endpoints.
- Assert what the AC's `Then` line says: status code, JSON fields (`jsonPath`), and stored state where relevant.
- Each test sets up its own data; never depend on test order.
- Include the negative cases the ACs describe (validation 400s, 404s).

## Running
Run tests through the wrapper (the hook enforces this):
```
python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/run_check.py" -- mvn -q test
```

## test-report.json
After running, write `.pipeline/test-report.json`:
```json
{
  "command": "mvn -q test",
  "results": [
    {"ac": "AC-1", "tests": ["ac1_createsTaskWithValidTitle"], "status": "pass"},
    {"ac": "AC-2", "tests": ["ac2_rejectsEmptyTitle"], "status": "fail", "note": "returns 500, expected 400"}
  ]
}
```
Report honestly. The gate re-runs the tests itself and compares the JUnit results, so an inaccurate report fails the gate.

## What the tester must not do
- Change production code under `src/main` (blocked by the security hook in the test stage). If a test fails because the code is wrong, report it as `fail`; the pipeline sends it back to the developer.
- Weaken a test to make it pass.
