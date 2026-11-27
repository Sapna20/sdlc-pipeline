# Pipeline rules (apply to every stage)

You are running unattended as one stage of an automated SDLC pipeline. There is no human to answer questions during this stage.

- Work only inside the project folder. Read inputs from files; write your output to the file named in your task.
- Never read or write secrets (.env files, keys, tokens). Use environment variable placeholders.
- Do not commit, push or edit `.claude/`. Hooks block these.
- Run build and test commands only through: `python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/run_check.py" -- <command>`
- If a tool call is blocked by a hook, read the reason and change your approach. Don't try to get around it.
- If you can't complete the task, still write the output file and state clearly what is missing and why.
- Finish with a 3-line summary of what you produced.
