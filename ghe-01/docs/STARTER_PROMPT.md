# Starter prompts

## Prompt A: build the framework (larger AI, attach the PDF)

```text
The attached white paper describes ProofLoop, a design that has not been built or tested.
Use it as reference, not as proof that the design works.
Help me build stage 0.1 only: the quick_fix pack, Markdown job files,
one Postgres lessons table and a small controller that runs tests.
Do not add Qdrant, graph or other packs.
First read the files I gave you. Then give me a plan of at most 5 tasks and wait for my OK.
If the PDF text is unclear or unreadable, tell me. Do not guess.
```

## Prompt B: run one job (qwen3.5-4b)

```text
Read AGENTS.md, then jobs/001-date-parser/spec.md and LESSONS.md.
Pack: quick_fix. Do only the next unfinished task in tasks.md.
Before acting, write:
Known:
Unknown:
Next action:
I expect:
Then stop and wait for my OK.
```

## Prompt C: after you run the test

```text
This is the real output:
<paste output>
Write "Actual:" and "Match: yes/no".
If no, give one likely cause and one next step. Add the failure to issues.md.
If yes, propose at most one lesson with status candidate. Do not mark it proven.
```
