---
name: spec-writer
description: Turns a plain-language requirement (requirement.md) into a testable specification (.pipeline/spec.md) with numbered Given/When/Then acceptance criteria, scope and non-functional requirements. Use at the spec stage of the pipeline or whenever a requirement must become a spec before planning or coding.
---

# Spec writer

Write `.pipeline/spec.md` using the structure in `template.md` (next to this file).

## Steps
1. Read `requirement.md` and `project.json` in the project root. Note the users, the goal and the stack.
2. Write a one-paragraph **Goal** and list the **Users**.
3. Write **Acceptance criteria** as `AC-1`, `AC-2`, … in order with no gaps. Each one:
   - starts on its own line as `- **AC-<n>**: <short title>`
   - has `Given`, `When` and `Then` lines underneath
   - is observable from outside the code (an HTTP status and body, a screen state, a stored record), so a test can prove it
   - covers the happy path, validation errors and "not found" cases
4. List **Out of scope** items explicitly, so later stages don't add them.
5. Add **Non-functional** requirements only if the requirement implies them (validation, error format, performance limits).
6. If something is genuinely ambiguous, make the most common-sense assumption and record it under **Assumptions**. Do not write TBD, TODO or questions in the spec. The gate rejects them.

## Quality bar (checked by the spec gate)
- Sections present: Goal, Users, Acceptance criteria, Out of scope, Assumptions.
- At least one AC; numbering AC-1..AC-n with no gaps or duplicates.
- Every AC has Given, When and Then.
- No TBD / TODO / ??? / lorem ipsum anywhere.

## Example AC
```
- **AC-2**: Reject a task without a title
  - Given the API is running
  - When a client sends POST /api/tasks with an empty "title"
  - Then the response is 400 with a JSON body whose "errors" field names "title"
```
