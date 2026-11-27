---
name: planner
description: Breaks .pipeline/spec.md into an ordered implementation plan (.pipeline/plan.md) where every task lists the files it touches and the acceptance criteria it satisfies, and every acceptance criterion is covered by at least one task. Use at the plan stage, after the spec gate has passed.
---

# Planner

Write `.pipeline/plan.md` using `template.md` (next to this file).

## Steps
1. Read `.pipeline/spec.md` and `project.json`. List every `AC-<n>`.
2. Order the work so each task builds on the previous ones: project setup → domain model → persistence → service logic → API layer → error handling.
3. Write tasks as `- **T-1**: <title>`, `T-2`, … Each task has:
   - `Files:` the files it creates or changes (real paths for the stack, e.g. `src/main/java/.../TaskController.java`)
   - `ACs:` the acceptance criteria it contributes to, e.g. `AC-1, AC-3` (or `none` for pure setup)
   - `Done when:` one observable check
4. Every AC must appear in at least one task's `ACs:` line. Do not reference ACs that don't exist.
5. Keep tasks small: one concern each, roughly 1 to 3 files.
6. Do not plan tests in detail. The tester stage writes acceptance tests per AC. Unit tests for tricky logic may be listed under the task that needs them.

## Quality bar (checked by the plan gate)
- At least one task; tasks numbered T-1..T-n.
- Every task has `Files:` and `ACs:` lines.
- Every AC from the spec is covered; no unknown AC ids.
