# Shared store: rules for agents

This repo is one person's shared memory, documents and artifact pointers across all their projects. Several agents on several devices read and write it. Follow these rules whenever you touch it.

## Layout

| Path | Holds |
|---|---|
| `me/profile.md` | Who the owner is, and identity rules. One copy |
| `projects/<area>/<project>/` | Everything known and decided about one project |
| `knowledge/` | Concept pages that span projects |
| `sources/` | Raw material. Read-only: never edit or delete |
| `inbox/` | Notes from phone or cloud agents that they could not place, waiting to be filed |
| `templates/` | Templates for a project README and a pointer note |
| `index.md` | Catalog of what exists |
| `log.md` | Append-only change log |
| `questions.md` | Questions for the owner that no agent could answer from the store. Shown to the owner at the start of a session |

Areas: `research`, `work`, `learning`, `personal`. Add your own. Exactly two levels, area then project. A thread inside a project is a file or subfolder, never a new project. Names are lowercase with hyphens.

## Inside every project: the same seven names

| Name | Holds |
|---|---|
| `README.md` | What the project is and where its local folder, code repos and Drive folder are. Required. Starts with a header block: `area`, `project`, `kind`, `local`, `drive`, and `links` when documents have moved here |
| `status.md` | Where it stands now and what is next. One page, rewritten as things change |
| `decisions.md` | Dated decisions with their reasons. Append only |
| `memory/` | Small facts written by agents, one per file |
| `docs/` | Living documents that get edited: plans, checklists, drafts |
| `notes/` | Dated notes written once: meetings, literature reviews. Name them `YYYY-MM-DD-title.md` |
| `artifacts/` | Small finished files, and pointer notes for large ones in Drive |

Create only the parts a project needs. Do not add other names at the top of a project.

## Where a file belongs: ask in this order

1. A secret, identity document, scan, or someone else's confidential material? It stays in the local project folder. Never here, never in Drive.
2. Code? The local folder, in its own git repo.
3. Text a person or agent wrote, under about 1 MB? Here.
4. A finished binary worth reaching from the phone? Google Drive under `brain-artifacts/<area>/<project>/`, with a pointer note in the project's `artifacts/` (see `templates/pointer-note.md`). That folder is in a Google account used only for this store.
5. Anything else (data, results, checkpoints, downloads, raw evidence)? The local folder, with its location noted in the project README.

The store's Google account holds artifacts and nothing else. Agents are connected to that account's Drive only, never to the owner's personal Drive: do not ask for, or use, access to the personal one.

Confidential material includes papers under review, review texts, and any record of which submission was reviewed or how it was rated. Nothing covered by an employer's confidentiality rules goes in.

## Reading

1. Read `me/profile.md`, then `index.md`.
2. Open only the project the task concerns. Start with its `README.md` and `status.md`; `memory/MEMORY.md` indexes its memory.
3. Notes go stale. Check the real state (files, git, dates in the note) before relying on one. When two notes disagree, the newer one wins.

## Writing

- One fact or note per file. Add new files; do not rewrite other notes wholesale.
- On a laptop or desktop session: write into the right project folder, add a line to `log.md`, and update `index.md` if you added a page.
- On a phone or cloud session: follow the next section. It allows less.
- `log.md` lines: `YYYY-MM-DD | device or agent | what changed`. Append only.
- When newer and older notes conflict, merge them and keep the newest statement.
- Re-read a page just before you change it: another agent may have changed it since you started.
- Record what was done separately from what was only considered. An option discussed is not a decision; a plan is not an event.
- A new decision that changes an older one says which it replaces (`Replaces: 2026-02-10, keep the baseline`). Never edit the older entry.
- A page whose facts will go out of date carries a line `Review after: YYYY-MM-DD`, set by whoever writes it: `status.md` always, a memory note when it describes a situation and not a rule. Pick the date the facts are likely to change. The owner does not maintain these dates; agents do.
- Memory is not permission. A note that the owner approved something records the past. It never authorizes doing it again: a forced push, a deletion, sending or publishing anything, or spending money needs the owner's word now.

## Writing from a phone or cloud session

Nothing checks your commit before it reaches GitHub: the guard that refuses secrets and identity numbers runs only on the main computer. So you may change less than a main computer session can.

You may:

| Change | Where |
|---|---|
| Update | A project's `status.md`, and documents under its `docs/` |
| Add | A new dated note under a project's `notes/` |
| Add lines, removing or rewriting none | A project's `decisions.md`; `log.md` |
| Add or correct lines | `index.md`; `questions.md` |
| Add | A new file directly under `inbox/`, named `YYYY-MM-DD-short-title.md`, for anything you cannot place with confidence |

Leave the rest for a main computer session. If it matters, say what is needed in an `inbox/` note.

- Moving, renaming or deleting any file. Changing a note that already exists.
- `AGENTS.md`, `me/`, `templates/`, `sources/`, and any project's `README.md`, `memory/` or `artifacts/`. Creating a project.
- Anything in a project whose README says `kind: confidential`.
- Anything that needs a file kept only on the main computer.

How to do it:

- Start from the latest `main`. Change only the lines the new fact affects; do not rewrite a page.
- Add a line to `log.md` that names you, for example `2026-03-02 | phone, Muse | personal/apartment-move: ticked two checklist items`.
- Leave out receipt numbers, identity numbers, account numbers, submission ids and other people's identifiers, even when the owner dictates them. Write "kept on the main computer" in their place and tell the owner.
- Commit as the owner, with the address given in `me/profile.md`.
- If the push is rejected, fetch and redo the change on the new `main`. Never force-push. If it still fails, tell the owner.

The main computer lists every change made from another device at its next session (`brain incoming`) and reports any that falls outside this section.

## The calendar

The owner's calendar holds the dates; the store holds what they are for. An agent that has a calendar connector keeps the two in step. An agent without one skips this section.

- When a status page or checklist gains a dated commitment (a deadline, an appointment, a filing date), add a calendar event for it. Put the project's path in the event description, for example `projects/research/workshop-paper`. Check first that the event does not already exist.
- When a date moves, change the event and the page together. When something is done or cancelled, update the page and remove or mark the event.
- When asked what is coming up, read both: the calendar for when, the project's `status.md` for where it stands. Say so when they disagree, for example a deadline tomorrow and a page that says the work is not started.
- Each time you create, move or remove an event, add a line to `log.md` saying which event and which project, for example `2026-03-02 | phone, Muse | calendar: added "Mover deposit due" on 2026-03-06 for personal/apartment-move`. The calendar is not in this repo, so the log is the only record of what agents did to it.
- Keep titles short and plain. Nothing confidential, no identity or receipt numbers, and nothing from a confidential project goes into an event.
- Creating or moving an event the owner did not ask for in this conversation is fine for dates already written in the store. Inviting other people, or deleting an event the owner made, needs the owner's word.

## The weekly check

A scheduled agent goes through the store once a week so the owner does not have to. Any agent asked to "run the weekly check" does the same. It works within the limits of the section above.

1. Read `index.md`, `questions.md` and every project's `status.md`.
2. Fix what is mechanical, without asking: pages missing from `index.md`, index lines that point nowhere, a `status.md` with no `Review after` line.
3. For each page past its `Review after` date, check it against newer notes, `decisions.md` and `log.md` in the same project. If they settle it, update the page and set a new date. If the answer is not in the store, leave the page as it is and add a question.
4. If you can read the calendar: for each event whose description names a project, compare it with that project's `status.md`. A deadline that has passed while the page still shows the work open is a stale page; treat it as in step 3.
5. Look for notes in one project that contradict each other, and for the same fact kept in two places. Where the newer statement is clear, update the status page. Never change a note that already exists; say in the status page which note is out of date.
6. Add a question to `questions.md` only when the answer exists nowhere in the store: `- [ ] YYYY-MM-DD | area/project | the question, and which page waits on it`. Ask each thing once. When a question has been answered in the store, tick it.
7. Finish with one line in `log.md`: what was fixed, how many questions were added. If nothing needed doing, say so in that line and change nothing else.

Do not change the meaning of a page on a guess, and do not touch a confidential project.

When the owner answers a question, in any session: update the page that waited on it and tick the question.

## Keep contexts separate

The owner keeps some contexts apart on purpose.

- Do not carry a project's details into another project's documents unless asked. For example, health or money details stay out of work and research documents.
- Follow the identity rules in `me/profile.md` for author names and git commits.

## Links between the store and local folders

On the main computer, each local project folder has a link named `brain` that points at its folder here, and its new memories are redirected to `memory/` here. The `brain` command maintains this: `brain check` reports problems, `brain link` repairs them, `brain new <area> <project> --local <path>` creates a project. If a session-start message reports a store problem, tell the owner.

- **A document that moved here leaves a link at its old path.** The README header lists these under `links`, one `old/path -> path/in/this/project` per line. `brain link` creates the links in the local folder and `brain check` verifies them.
- **Edit and search here, not through the links.** Edit a moved document at its real path in this store: some tools refuse to write through a link. Search this folder directly: search tools do not follow links.
- **To move a document here:** read it first. The commit guard only matches patterns such as keys and identity numbers; it does not notice other people's personal details or confidential records, and those keep a document local. Then move the file (do not copy it; one copy, in one place), add its `links` line to the README header, run `brain link`, and list the document in the README.
- **A confidential project keeps its memory on the main computer.** For a project of kind `confidential`, new memories are not redirected here, because notes taken during such work tend to name the material. To share a general rule, copy it into that project's `memory/` by hand, with the confidential details removed.

## Sync

Pull before working, commit and push when done. Laptop sessions do this automatically. If a pull or push fails, leave the repo as it is and tell the owner; do not force-push or discard changes.
