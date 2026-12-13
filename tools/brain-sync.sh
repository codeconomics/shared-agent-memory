#!/bin/bash
# Keeps ~/brain in sync with its GitHub remote. Called by Claude Code hooks.
#
#   brain-sync.sh pull   Fast-forward only. Safe to interrupt. Runs at session start.
#   brain-sync.sh push   Returns at once and does the work in the background:
#                        commit local changes, rebase onto the remote, push.
#
# It never blocks or fails a session and prints nothing. Problems go to the log.
# This script lives outside ~/brain on purpose: the repo is writable by other
# devices, so nothing inside it should ever be executed.

BRAIN="$HOME/brain"
LOG="$HOME/.claude/hooks/brain-sync.log"
LOCK="$HOME/.claude/hooks/brain-sync.lock"
PATH="/usr/local/bin:/usr/bin:/bin:$PATH"
export GIT_TERMINAL_PROMPT=0

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

[ -d "$BRAIN/.git" ] || exit 0
cd "$BRAIN" || exit 0

in_progress() {
  [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ] || [ -f .git/MERGE_HEAD ]
}

do_pull() {
  in_progress && { log "pull: a merge or rebase is in progress; skipped"; return; }
  git pull --ff-only --quiet >> "$LOG" 2>&1 \
    || log "pull: could not fast-forward (offline, or local and remote have diverged); left as is"
}

do_push() {
  # One run at a time. A lock older than 10 minutes is treated as stale.
  if ! mkdir "$LOCK" 2>/dev/null; then
    if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +10 2>/dev/null)" ]; then
      rmdir "$LOCK" 2>/dev/null; mkdir "$LOCK" 2>/dev/null || return
    else
      return
    fi
  fi
  trap 'rmdir "$LOCK" 2>/dev/null' EXIT

  in_progress && { log "push: a merge or rebase is in progress; skipped"; return; }

  git add -A >> "$LOG" 2>&1
  if ! git diff --cached --quiet; then
    # The pre-commit guard (brain.py guard) refuses large files and secrets.
    if ! git commit -q -m "sync: MacBook $(date '+%Y-%m-%d %H:%M')" >> "$LOG" 2>&1; then
      log "push: commit refused by the store guard (reasons on the lines above). Nothing was pushed."
      return
    fi
  fi

  # Nothing new locally: skip the network entirely.
  [ "$(git rev-parse HEAD)" = "$(git rev-parse '@{u}' 2>/dev/null)" ] && return

  if ! git pull --rebase --quiet >> "$LOG" 2>&1; then
    if in_progress; then
      git rebase --abort >> "$LOG" 2>&1
      log "push: conflict with the remote. Local commits are kept but not pushed. Resolve in ~/brain."
    else
      log "push: could not reach the remote; will retry next time"
    fi
    return
  fi
  git push --quiet >> "$LOG" 2>&1 || log "push: failed; will retry next time"
}

case "$1" in
  pull)     do_pull ;;
  push)     nohup "$0" push-now > /dev/null 2>&1 & ;;
  push-now) do_push ;;
esac
exit 0
