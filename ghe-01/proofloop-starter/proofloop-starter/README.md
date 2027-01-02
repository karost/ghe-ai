# ProofLoop starter pack

| File | Purpose |
|---|---|
| `STARTER_PROMPT.md` | Prompts to paste into the chat |
| `AGENTS.md` | Short rules the agent reads in every session |
| `LESSONS.md` | Temporary lesson list, until Postgres is set up |
| `jobs/001-date-parser/spec.md` | What to do and how to check it |
| `jobs/001-date-parser/notes.md` | Research notes |
| `jobs/001-date-parser/tasks.md` | Tasks and their state |
| `jobs/001-date-parser/issues.md` | Failures |

**How to use**

- To design or build ProofLoop: give a larger AI the white paper PDF and Prompt A.
- To run a job with `qwen3.5-4b`: do not load the PDF. Use `AGENTS.md`, the job folder and Prompt B.
- For a new job: copy the job folder, rename it and clear the contents.

The controller is not built yet, so **you** run the test and decide pass or fail.
Check that your tool loads `AGENTS.md`; if not, attach it.
