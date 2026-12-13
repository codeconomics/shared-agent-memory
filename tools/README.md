# Tools for the main computer

Two scripts that keep the store in sync and check it. They were written for Claude Code on macOS; read them before use and adjust paths to your setup.

| File | What it does |
|---|---|
| `brain-sync.sh` | Pulls the store when a session starts; commits and pushes when it ends |
| `brain.py` | `check` (links, sync, secrets, the drive), `link` (connect local project folders to the store), `new` (create a project), `guard` (pre-commit check), `incoming` (list and check what other devices changed) |

## Install

Copy both files **out of the store**, for example to `~/.claude/hooks/`. Other devices can write to the store, so nothing inside it should ever be executed on your computer.

1. Clone your private store to `~/brain`.
2. Copy the two scripts to `~/.claude/hooks/` and make them executable.
3. Add a pre-commit hook in `~/brain/.git/hooks/pre-commit` that runs `brain.py guard`.
4. In `~/.claude/settings.json`, add hooks: at `SessionStart` run `brain-sync.sh pull` and then `brain.py check --quiet`; at `Stop` and `SessionEnd` run `brain-sync.sh push`.
5. In `~/.claude/CLAUDE.md`, import the rules and profile: `@~/brain/AGENTS.md` and `@~/brain/me/profile.md`.
6. Name the Google account that holds your large files in `~/.claude/hooks/brain-drive-account`, one line.

`brain.py` reads the header block at the top of each project's `README.md` to know where that project's local folder and drive folder are.
