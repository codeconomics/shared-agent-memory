# Shared agent memory: a starter store

One private store of plain Markdown that all your AI agents read and write, from every device. This repo is a small working example with two made-up projects, to copy and make your own.

It goes with the post [I Built a Shared Brain for All My AI Agents](https://dev.to/aidenzhanming/i-built-a-shared-brain-for-all-my-ai-agents-1h2m).

## What is here

| Path | What it is |
|---|---|
| `AGENTS.md` | The rules every agent reads first: layout, reading order, write rules, what stays out |
| `me/profile.md` | Who the owner is. A made-up person here |
| `index.md` | Catalog of what exists. Agents read it first |
| `log.md` | One line per change, append only |
| `questions.md` | Questions for the owner that no agent could answer from the store |
| `projects/personal/apartment-move/` | Example personal project |
| `projects/research/workshop-paper/` | Example research project |
| `inbox/` | Where a phone or cloud agent leaves what it cannot place |
| `templates/` | A project README and a pointer note for large files |
| `tools/` | The checking and sync scripts for the main computer. Copy them out before use |

The two projects show the store at the end of the example week in the post: a status page with a review date, a decision log, a checklist, an agent memory note, and one open question.

## Use it

1. Create your own **private** repo from this one. Keep it private: it will hold your notes.
2. Replace `me/profile.md` with your own, and delete the two example projects.
3. Read `AGENTS.md` and change what does not fit you. Decide what stays out before any agent reads anything.
4. Connect each agent to that one repo and tell it to read `AGENTS.md` first.
5. On your main computer, set up the tools: see `tools/README.md`.

## What is not here

- Large files. They go in a cloud drive on its own account, with a pointer note in the store (`templates/pointer-note.md`).
- Secrets, identity documents, and other people's confidential material. They stay in a local folder.

## License

MIT. See `LICENSE`.
