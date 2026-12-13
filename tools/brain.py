#!/usr/bin/env python3
"""brain: keeps the shared store (~/brain) and the local project folders linked and tidy.

  brain check           Report every problem: missing links, memory written outside
                        the store, files that do not belong, sync trouble.
  brain check --quiet   Print one line only if something is wrong (used at session start).
  brain link            Create or repair, for every project that names a local folder:
                        the `brain` link, the memory redirect, the links at old paths,
                        and the git excludes.
  brain new AREA PROJECT [--local PATH] [--kind code|documents|confidential]
                        Create a project in the store and link it.
  brain guard           Pre-commit check for the store: refuse large files, risky file
                        types and anything that looks like a secret or identity number.
  brain incoming        List what other devices (phone and cloud agents) changed in the
                        store since the last review, and which changes fall outside
                        what they may do.
  brain incoming --done Mark those changes as reviewed.

Each project's README.md starts with a block like:

    ---
    area: research
    project: aimc
    kind: code
    local: ~/Desktop/Projects/Research Project/aimc
    drive: brain-artifacts/research/aimc
    links:
      - docs/old-name -> docs/new-name
    ---

`links` is optional. Each entry keeps a link in the local folder, at the path a document
had before it moved into the store, pointing at the document's place in the store. The
right-hand side is relative to the project's folder in the store.

This file lives outside the store on purpose: other devices can write to the store,
so nothing inside it is ever executed.
"""
import ctypes
import ctypes.util
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
STORE = os.path.join(HOME, "brain")
PROJECTS = os.path.join(STORE, "projects")
SYNC_LOG = os.path.join(HOME, ".claude", "hooks", "brain-sync.log")
CLAUDE_PROJECTS = os.path.join(HOME, ".claude", "projects")
DRIVE_GLOB = os.path.join(HOME, "Library", "CloudStorage", "GoogleDrive-*", "My Drive")
DRIVE_FOLDER = "brain-artifacts"
DRIVE_ACCOUNT_FILE = os.path.join(HOME, ".claude", "hooks", "brain-drive-account")
DRIVE_ID_ATTR = b"com.google.drivefs.item-id#S"   # set by the Drive app on items that reached Drive
DRIVE_GRACE_SECONDS = 600                         # a new item gets this long to upload
REMOTE_REF = "refs/remotes/origin/main"
INCOMING_SEEN = os.path.join(HOME, ".claude", "hooks", "brain-incoming-seen")

ALLOWED = {"README.md", "status.md", "decisions.md", "memory", "docs", "notes", "artifacts"}
KINDS = {"code", "documents", "confidential"}
WARN_BYTES = 1024 * 1024        # report files over 1 MB
BLOCK_BYTES = 5 * 1024 * 1024   # refuse to commit files over 5 MB
BAD_EXT = {".zip", ".tar", ".gz", ".tgz", ".7z", ".pem", ".key", ".p12", ".pfx", ".env",
           ".sqlite", ".db", ".ckpt", ".pt", ".pth", ".bin", ".safetensors", ".parquet",
           ".mp4", ".mov", ".pptx", ".docx", ".xlsx"}
TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ""}
SECRET_RE = re.compile(
    r"((?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b\d{3}-\d{2}-\d{4}\b"                       # US social security number
    r"|\bA-?\d{8,9}\b"                              # alien registration number
    r"|\b(?:EAC|WAC|LIN|SRC|NBC|MSC|IOE)\d{10}\b)"  # USCIS receipt number
)


def find_secret(text):
    """Return the first thing in text that looks like a secret or identity number, or None."""
    for m in SECRET_RE.finditer(text):
        s = m.group(0)
        # An API key mixes capitals and digits. Hyphenated words in a web address
        # ("...autodesk-ai-construction-...") do not, so they are not reported.
        if s.startswith("sk-") and not (re.search(r"[A-Z]", s) and re.search(r"\d", s)):
            continue
        return s
    return None


def run(args, cwd=None):
    try:
        p = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True)
        return p.returncode, p.stdout.strip()
    except OSError:
        return 1, ""


def expand(path):
    return os.path.realpath(os.path.expanduser(path))


def short(path):
    return path.replace(HOME, "~", 1) if path.startswith(HOME) else path


def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def frontmatter(readme):
    """Return the header block at the top of a README as a dict, or None.

    A `key: value` line gives a string. A key followed by `- item` lines gives a list.
    """
    try:
        with open(readme, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    if not lines or lines[0].strip() != "---":
        return None
    out, key = {}, None
    for line in lines[1:]:
        item = line.strip()
        if item == "---":
            return out
        if item.startswith("- "):
            if key:
                if not isinstance(out.get(key), list):
                    out[key] = []
                out[key].append(unquote(item[2:]))
            continue
        if not item or item.startswith("#") or line.startswith((" ", "\t")) or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip()
        out[key] = unquote(v)
    return None


def text_value(fm, key):
    """A header value, only if it is a plain non-empty string."""
    value = fm.get(key)
    return value if isinstance(value, str) and value else None


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def old_path_links(fm, lp, sp):
    """Links kept at old paths in the local folder, from the README header's `links` list.

    Each entry reads `old/path -> path/in/the/store/project`. Returns a list of
    (label, local_path, store_target, error); error says why an entry cannot be used.
    """
    items = fm.get("links") or []
    if isinstance(items, str):
        items = [items]
    out = []
    for item in items:
        old, arrow, target = [x.strip() for x in item.partition("->")]
        if not arrow or not old or not target:
            out.append((item, None, None, "not in the form `old/path -> store/path`"))
            continue
        local_path = os.path.normpath(os.path.join(lp, old))
        store_target = os.path.normpath(os.path.join(sp, target))
        local_root = os.path.normpath(lp)
        if os.path.isabs(old) or local_path == local_root or not inside(local_path, local_root):
            out.append((old, None, None, "not a path inside the local folder"))
        elif local_path == os.path.join(local_root, "brain"):
            out.append((old, None, None, "the name reserved for the store link"))
        elif os.path.isabs(target) or not inside(store_target, STORE):
            out.append((old, None, None, "pointing outside the store"))
        else:
            out.append((old, local_path, store_target, None))
    return out


def projects():
    """Yield (area, project, store_path) for every project folder."""
    if not os.path.isdir(PROJECTS):
        return
    for area in sorted(os.listdir(PROJECTS)):
        ap = os.path.join(PROJECTS, area)
        if not os.path.isdir(ap) or area.startswith("."):
            continue
        for project in sorted(os.listdir(ap)):
            pp = os.path.join(ap, project)
            if os.path.isdir(pp) and not project.startswith("."):
                yield area, project, pp


def default_memory_dir(local):
    """Where Claude Code keeps a project's memory when it is not redirected."""
    return os.path.join(CLAUDE_PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", local), "memory")


def stray_memories(local, store_mem):
    """Memory files in Claude Code's default folder that the store lacks or has older."""
    src = default_memory_dir(local)
    out = []
    if not os.path.isdir(src):
        return out
    for name in sorted(os.listdir(src)):
        if not name.endswith(".md"):
            continue
        s, d = os.path.join(src, name), os.path.join(store_mem, name)
        if not os.path.exists(d) or os.path.getmtime(s) > os.path.getmtime(d) + 1:
            out.append(s)
    return out


def drive_mounts():
    """{account: its My Drive folder} for every Google Drive account signed in on this Mac."""
    out = {}
    for path in sorted(glob.glob(DRIVE_GLOB)):
        folder = os.path.basename(os.path.dirname(path))
        out[folder.split("-", 1)[1] if "-" in folder else folder] = path
    return out


def drive_account():
    """The Google account that holds the artifacts, from a one-line local file, or None."""
    try:
        with open(DRIVE_ACCOUNT_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    except OSError:
        pass
    return None


def drive_root():
    """My Drive of the account that holds the artifacts, or None.

    The artifacts have a Google account of their own, so that an agent given access to them
    cannot read the owner's personal Drive. Once that account is named, no other is used,
    even when it is the only one signed in.
    """
    mounts, account = drive_mounts(), drive_account()
    if account:
        return mounts.get(account)
    return list(mounts.values())[0] if len(mounts) == 1 else None


def check_drive_setup():
    """Problems with which Google account holds the artifacts."""
    problems = []
    mounts, account = drive_mounts(), drive_account()
    if account and account not in mounts:
        problems.append("the Google Drive account for artifacts is not signed in on this Mac: open "
                        "Google Drive and add the account named in %s" % short(DRIVE_ACCOUNT_FILE))
    if not account and len(mounts) > 1:
        problems.append("%d Google Drive accounts are signed in and none is named for artifacts: "
                        "write the account's address in %s" % (len(mounts), short(DRIVE_ACCOUNT_FILE)))
    chosen = drive_root()
    for name, path in mounts.items():
        if path != chosen and os.path.isdir(os.path.join(path, DRIVE_FOLDER)):
            problems.append("%s also exists in another Google Drive account (%s): move what it holds "
                            "to the artifact account and remove it there" % (DRIVE_FOLDER, name))
    return problems


def has_drive_id(path):
    """True once Google Drive has given the item an id, which it does when the item reaches
    Drive. None when that cannot be read on this machine."""
    if sys.platform != "darwin":
        return None
    try:
        fn = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True).getxattr
        fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p,
                       ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int]
        fn.restype = ctypes.c_ssize_t
        return fn(os.fsencode(path), DRIVE_ID_ATTR, None, 0, 0, 0) > 0
    except (OSError, AttributeError, TypeError):
        return None


def check_drive(drive):
    """One problem line when items under brain-artifacts have sat in the local Drive folder
    without reaching Google Drive. The Drive app can stop syncing without saying so."""
    root = os.path.join(drive, DRIVE_FOLDER)
    if not os.path.isdir(root):
        return []
    waiting, now = [], time.time()
    for folder, _, files in os.walk(root):
        for path in [folder] + [os.path.join(folder, f) for f in files if not f.startswith(".")]:
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if now - max(st.st_mtime, st.st_ctime) > DRIVE_GRACE_SECONDS and has_drive_id(path) is False:
                waiting.append(os.path.relpath(path, drive))
    if not waiting:
        return []
    waiting.sort()
    return ["Google Drive has not uploaded %d item(s) under %s (first: %s). The Drive app may have "
            "stopped syncing: quit and reopen Google Drive, then run brain check again"
            % (len(waiting), DRIVE_FOLDER, waiting[0])]


def git_root(path):
    code, out = run(["git", "rev-parse", "--show-toplevel"], cwd=path)
    return out if code == 0 and out else None


def is_ignored(repo, relpath):
    code, _ = run(["git", "check-ignore", "-q", relpath], cwd=repo)
    return code == 0


def local_only_items(old_links):
    """Paths in a local folder that exist only for the store and must stay out of a code repo."""
    return (["brain", os.path.join(".claude", "settings.local.json")]
            + [label for label, lpath, _, err in old_links if not err])


# ---------------------------------------------------------------- check

def check_project(area, project, sp, drive):
    problems = []
    name = "%s/%s" % (area, project)
    fm = frontmatter(os.path.join(sp, "README.md"))
    if fm is None:
        return ["%s: no README.md with a header block" % name]
    if fm.get("area") != area or fm.get("project") != project:
        problems.append("%s: README header says %s/%s, which does not match its folder"
                        % (name, fm.get("area"), fm.get("project")))
    if fm.get("kind") not in KINDS:
        problems.append("%s: README header needs kind: code, documents or confidential" % name)
    for entry in sorted(os.listdir(sp)):
        if not entry.startswith(".") and entry not in ALLOWED:
            problems.append("%s: '%s' is not one of the seven standard names" % (name, entry))

    local = text_value(fm, "local")
    if fm.get("links") and not local:
        problems.append("%s: README header lists links but names no local folder" % name)
    if local:
        lp = os.path.expanduser(local)
        if not os.path.isdir(lp):
            problems.append("%s: local folder is missing: %s" % (name, local))
        else:
            link = os.path.join(lp, "brain")
            if not os.path.islink(link) or expand(link) != expand(sp):
                problems.append("%s: no `brain` link in %s (run: brain link)" % (name, local))
            old_links = old_path_links(fm, lp, sp)
            for label, lpath, target, err in old_links:
                if err:
                    problems.append("%s: links entry '%s' is %s" % (name, label, err))
                elif not os.path.exists(target):
                    problems.append("%s: '%s' should link to %s, which is not in the store"
                                    % (name, label, os.path.relpath(target, STORE)))
                elif os.path.islink(lpath):
                    if expand(lpath) != expand(target):
                        problems.append("%s: '%s' links to the wrong place (run: brain link)"
                                        % (name, label))
                elif os.path.lexists(lpath):
                    problems.append("%s: '%s' in the local folder is a real file or folder, not a link "
                                    "to the store copy. Compare the two, keep the right one in the "
                                    "store, remove the local one, then run: brain link" % (name, label))
                else:
                    problems.append("%s: no link at '%s' (run: brain link)" % (name, label))
            store_mem = os.path.join(sp, "memory")
            cfg = os.path.join(lp, ".claude", "settings.local.json")
            target = None
            try:
                with open(cfg, encoding="utf-8") as f:
                    target = json.load(f).get("autoMemoryDirectory")
            except (OSError, ValueError):
                pass
            if fm.get("kind") == "confidential":
                # What an agent notes during confidential work can name the material itself,
                # so these memories stay on this machine and are never sent to the store.
                if isinstance(target, str) and inside(expand(target), expand(STORE)):
                    problems.append("%s: confidential project, but its new memories are sent to the "
                                    "store (run: brain link)" % name)
            else:
                if not target or expand(target) != expand(store_mem):
                    problems.append("%s: new memories are not redirected to the store (run: brain link)" % name)
                stray = stray_memories(lp, store_mem)
                if stray:
                    problems.append("%s: %d memory file(s) were written outside the store (run: brain link)"
                                    % (name, len(stray)))
            root = git_root(lp)
            if root:
                for item in local_only_items(old_links):
                    rel = os.path.relpath(os.path.join(lp, item), root)
                    if os.path.lexists(os.path.join(lp, item)) and not is_ignored(root, rel):
                        problems.append("%s: '%s' could be committed to the code repo (run: brain link)"
                                        % (name, item))
    fm_drive = text_value(fm, "drive")
    if fm_drive and drive and not os.path.isdir(os.path.join(drive, fm_drive)):
        problems.append("%s: Drive folder is missing: %s" % (name, fm_drive))
    return problems


def scan_file(path, rel):
    problems = []
    try:
        size = os.path.getsize(path)
    except OSError:
        return problems
    ext = os.path.splitext(path)[1].lower()
    if ext in BAD_EXT:
        problems.append("%s: this file type does not belong in the store" % rel)
    if size > WARN_BYTES:
        problems.append("%s: %.1f MB is too large for the store; use Drive and a pointer note"
                        % (rel, size / 1048576.0))
    elif ext in TEXT_EXT:
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                found = find_secret(f.read())
            if found:
                problems.append("%s: contains something that looks like a secret or identity number"
                                % rel)
        except OSError:
            pass
    return problems


def check_store():
    problems = []
    for root, dirs, files in os.walk(STORE):
        dirs[:] = [d for d in dirs if d not in (".git", ".obsidian", ".trash")]
        for name in files:
            if name == ".DS_Store":
                continue
            path = os.path.join(root, name)
            problems += scan_file(path, os.path.relpath(path, STORE))
    if os.path.isdir(PROJECTS):
        for area in sorted(os.listdir(PROJECTS)):
            ap = os.path.join(PROJECTS, area)
            if os.path.isdir(ap):
                for name in os.listdir(ap):
                    if os.path.isfile(os.path.join(ap, name)) and not name.startswith("."):
                        problems.append("projects/%s/%s: file sits outside any project" % (area, name))
    gitdir = os.path.join(STORE, ".git")
    if any(os.path.exists(os.path.join(gitdir, p)) for p in ("rebase-merge", "rebase-apply", "MERGE_HEAD")):
        problems.append("store: a merge or rebase is unfinished; sync is paused until it is resolved")
    code, ahead = run(["git", "rev-list", "--count", "@{u}..HEAD"], cwd=STORE)
    if code == 0 and ahead.isdigit() and int(ahead) > 0:
        # A push may be in flight; only complain if the newest commit is over 10 minutes old.
        _, ts = run(["git", "log", "-1", "--format=%ct"], cwd=STORE)
        if ts.isdigit() and time.time() - int(ts) > 600:
            problems.append("store: %s commit(s) have not reached GitHub" % ahead)
    try:
        cutoff = time.time() - 7 * 86400
        with open(SYNC_LOG, encoding="utf-8", errors="ignore") as f:
            recent = []
            for line in f:
                try:
                    stamp = time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S"))
                except ValueError:
                    continue
                if stamp > cutoff:
                    recent.append(line.strip())
        if recent:
            problems.append("store: sync reported %d problem(s) this week; latest: %s"
                            % (len(recent), recent[-1][20:]))
    except OSError:
        pass
    return problems


def open_questions():
    """Questions agents left for the owner in questions.md that are not yet ticked."""
    try:
        with open(os.path.join(STORE, "questions.md"), encoding="utf-8") as f:
            return [line.strip()[5:].strip() for line in f if line.strip().startswith("- [ ]")]
    except OSError:
        return []


def cmd_check(quiet):
    if not os.path.isdir(STORE):
        return 0
    drive = drive_root()
    problems, names = [], []
    for area, project, sp in projects():
        names.append("%s/%s" % (area, project))
        problems += check_project(area, project, sp, drive)
    problems += check_store()
    problems += check_drive_setup()
    if drive:
        problems += check_drive(drive)
    commits, changes, _ = incoming()
    problems += incoming_problems(changes)
    if quiet:
        if problems:
            print("Shared store check found %d problem(s). First: %s. Tell the user, and run "
                  "`brain check` for the full list." % (len(problems), problems[0]))
        if commits or changes:
            print(incoming_line(commits, changes))
        asked = open_questions()
        if asked:
            print("The shared store has %d question(s) for the user that no agent could answer "
                  "(~/brain/questions.md). First: %s. Mention them once, briefly; when the user "
                  "answers, update the page that waits on it and tick the question."
                  % (len(asked), asked[0]))
        return 0
    print("Projects: %d (%s)" % (len(names), ", ".join(names)))
    if not drive:
        print("Note: the Google Drive account for artifacts is not mounted, so Drive folders were not checked.")
    if commits or changes:
        print("Not yet reviewed: %d commit(s) from other devices (run: brain incoming)" % len(commits))
    if open_questions():
        print("Questions waiting for the owner: %d (questions.md)" % len(open_questions()))
    if problems:
        print("\n%d problem(s):" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("No problems found.")
    return 0


# ---------------------------------------------------------------- changes from other devices

def remote_moves():
    """Every recorded move of the remote branch, oldest first: (old, new, when, reason).

    Git keeps this record itself. A move made by this machine's own push has the reason
    'update by push'. Any other move brought in commits that were made somewhere else.
    """
    path = os.path.join(STORE, ".git", "logs", *REMOTE_REF.split("/"))
    moves = []
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                head, _, reason = line.rstrip("\n").partition("\t")
                parts = head.split()
                if len(parts) >= 5 and parts[-2].isdigit():
                    moves.append((parts[0], parts[1], int(parts[-2]), reason))
    except OSError:
        pass
    return moves


def incoming_seen():
    """(when, commit) of the last arrival that was reviewed, or (0, "")."""
    try:
        with open(INCOMING_SEEN, encoding="utf-8") as f:
            parts = f.read().split()
        return int(parts[0]), (parts[1] if len(parts) > 1 else "")
    except (OSError, ValueError, IndexError):
        return 0, ""


def may_change_elsewhere(status, path, removed_lines):
    """None if a phone or cloud session may make this change; otherwise the reason it may not.

    This mirrors "Writing from a phone or cloud session" in the store's AGENTS.md. Keep the
    two in step.
    """
    if status.startswith("D"):
        return "a file was deleted"
    if status[:1] in ("R", "C"):
        return "a file was moved, renamed or copied"
    parts = path.split("/")
    if parts[0] == "inbox" and len(parts) == 2:
        return None
    if path == "log.md":
        return "lines were removed or rewritten" if removed_lines else None
    if path in ("index.md", "questions.md"):
        return None
    if parts[0] == "projects" and len(parts) >= 4:
        fm = frontmatter(os.path.join(PROJECTS, parts[1], parts[2], "README.md")) or {}
        if text_value(fm, "kind") == "confidential":
            return "the project is confidential"
        name = parts[3]
        if name == "status.md" and len(parts) == 4:
            return None
        if name == "decisions.md" and len(parts) == 4:
            return "lines were removed or rewritten" if removed_lines else None
        if name == "docs" and len(parts) > 4:
            return None
        if name == "notes" and len(parts) > 4:
            return None if status.startswith("A") else "an existing note was changed"
    return "not something another device may change"


def incoming():
    """What arrived from other devices since the last review.

    Returns (commits, changes, last). A commit is (hash, when, author, address, subject).
    A change is (status, path, reason), where reason is None if the change is allowed.
    last is (when, commit) of the newest arrival listed, or None.
    """
    seen_when, seen_new = incoming_seen()
    moves = remote_moves()
    after = 0
    for i, move in enumerate(moves):
        if move[2] == seen_when and move[1] == seen_new:
            after = i + 1
    # Normally: everything recorded after the reviewed arrival. If that record has been
    # pruned, fall back to everything newer than it.
    moves = moves[after:] if after else [m for m in moves if m[2] > seen_when]
    commits, changes, last = [], [], None
    for old, new, when, reason in moves:
        if reason.startswith("update by push") or old == new or not old.strip("0"):
            continue
        code, out = run(["git", "log", "--reverse", "--format=%h%x09%ct%x09%an%x09%ae%x09%s",
                         "%s..%s" % (old, new)], cwd=STORE)
        if code != 0:
            continue   # those commits are gone, for example after a history rewrite here
        last = (when, new)
        for line in out.splitlines():
            fields = line.split("\t", 4)
            if len(fields) == 5:
                commits.append(tuple(fields))
        if "forced" in reason:
            changes.append(("!", "(history)", "history was rewritten from another device"))
        removed = {}
        _, out = run(["git", "-c", "core.quotepath=false", "diff", "--no-renames", "--numstat",
                      old, new], cwd=STORE)
        for line in out.splitlines():
            fields = line.split("\t")
            if len(fields) == 3:
                removed[fields[2]] = fields[1] != "0"
        _, out = run(["git", "-c", "core.quotepath=false", "diff", "-M", "--name-status",
                      old, new], cwd=STORE)
        for line in out.splitlines():
            fields = line.split("\t")
            if len(fields) >= 2:
                status, path = fields[0], fields[-1]
                changes.append((status, path,
                                may_change_elsewhere(status, path, removed.get(path, False))))
    return commits, changes, last


def incoming_problems(changes):
    return ["change from another device outside the rules: %s (%s). See: brain incoming" % (path, why)
            for _, path, why in changes if why]


def incoming_line(commits, changes):
    files = sorted({path for _, path, _ in changes})
    shown = ", ".join(files[:4]) + (" and %d more" % (len(files) - 4) if len(files) > 4 else "")
    return ("Other devices changed %d file(s) in the shared store in %d commit(s) since the last "
            "review: %s. Tell the user what changed, read the changes with `brain incoming`, then "
            "mark them reviewed with `brain incoming --done`." % (len(files), len(commits), shown))


def cmd_incoming(done):
    if not os.path.isdir(STORE):
        return 0
    commits, changes, last = incoming()
    if not commits and not changes:
        print("Nothing from other devices since the last review.")
        return 0
    _, own = run(["git", "config", "user.email"], cwd=STORE)
    words = {"A": "added", "M": "changed", "D": "deleted", "R": "renamed", "C": "copied", "!": "rewritten"}
    print("From other devices since the last review: %d commit(s), %d file(s)\n"
          % (len(commits), len({path for _, path, _ in changes})))
    other_address = 0
    for sha, when, author, address, subject in commits:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(when))) if when.isdigit() else when
        note = ""
        if own and address != own:
            other_address += 1
            note = "   [committed as %s, not the store's commit address]" % address
        print("  %s  %s  %s  %s%s" % (sha, stamp, author, subject, note))
    print("")
    for status, path, why in changes:
        print("  %-9s %s%s" % (words.get(status[:1], status), path, "   <-- " + why if why else ""))
    bad = [c for c in changes if c[2]]
    print("\nOutside what other devices may change: %s" % (len(bad) if bad else "none"))
    if other_address:
        print("Commits under another address: %d" % other_address)
    print("To read one: git -C ~/brain show <commit>")
    if done:
        try:
            with open(INCOMING_SEEN, "w", encoding="utf-8") as f:
                f.write("%d %s\n" % last)
        except OSError as e:
            print("Could not record the review: %s" % e)
            return 1
        print("\nMarked as reviewed.")
    else:
        print("When the owner has seen these: brain incoming --done")
    return 1 if bad and not done else 0


# ---------------------------------------------------------------- link

def link_project(area, project, sp):
    name = "%s/%s" % (area, project)
    fm = frontmatter(os.path.join(sp, "README.md")) or {}
    done = []
    local = text_value(fm, "local")
    if local:
        lp = os.path.expanduser(local)
        if not os.path.isdir(lp):
            print("%s: local folder is missing, skipped: %s" % (name, local))
            return
        link = os.path.join(lp, "brain")
        if os.path.islink(link) and expand(link) != expand(sp):
            os.remove(link)
        if not os.path.lexists(link):
            os.symlink(sp, link)
            done.append("link")
        elif not os.path.islink(link):
            print("%s: %s/brain exists and is not a link; left alone" % (name, local))

        # Links at the paths documents had before they moved into the store. A real file
        # or folder at an old path is never replaced: `brain check` reports it instead.
        old_links = old_path_links(fm, lp, sp)
        made = 0
        for label, lpath, target, err in old_links:
            if err or not os.path.exists(target):
                continue
            if os.path.islink(lpath) and expand(lpath) != expand(target):
                os.remove(lpath)
            if not os.path.lexists(lpath):
                os.makedirs(os.path.dirname(lpath), exist_ok=True)
                os.symlink(target, lpath)
                made += 1
            elif not os.path.islink(lpath):
                print("%s: %s is a real file or folder, not a link; left alone" % (name, short(lpath)))
        if made:
            done.append("%d old-path link(s)" % made)

        confidential = fm.get("kind") == "confidential"
        store_mem = os.path.join(sp, "memory")
        if not confidential:
            os.makedirs(store_mem, exist_ok=True)
            stray = stray_memories(lp, store_mem)
            for s in stray:
                shutil.copy2(s, os.path.join(store_mem, os.path.basename(s)))
            if stray:
                done.append("brought in %d memory file(s)" % len(stray))

        cfg_dir = os.path.join(lp, ".claude")
        cfg = os.path.join(cfg_dir, "settings.local.json")
        data, ok = {}, True
        if os.path.exists(cfg):
            try:
                with open(cfg, encoding="utf-8") as f:
                    data = json.load(f)
            except ValueError:
                ok = False
                print("%s: %s is not valid JSON; left alone" % (name, short(cfg)))
        want = short(store_mem)
        current = data.get("autoMemoryDirectory") if ok else None
        if confidential:
            # Memories from confidential work stay on this machine: undo a redirect into the store.
            if isinstance(current, str) and inside(expand(current), expand(STORE)):
                del data["autoMemoryDirectory"]
                with open(cfg, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                    f.write("\n")
                done.append("memory kept on this machine")
        elif ok and current != want:
            os.makedirs(cfg_dir, exist_ok=True)
            data["autoMemoryDirectory"] = want
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            done.append("memory redirect")

        root = git_root(lp)
        if root:
            code, exclude = run(["git", "rev-parse", "--git-path", "info/exclude"], cwd=root)
            if code == 0 and exclude:
                exclude = exclude if os.path.isabs(exclude) else os.path.join(root, exclude)
                added = []
                for item in local_only_items(old_links):
                    rel = os.path.relpath(os.path.join(lp, item), root)
                    if not is_ignored(root, rel):
                        added.append("/" + rel)
                if added:
                    os.makedirs(os.path.dirname(exclude), exist_ok=True)
                    with open(exclude, "a", encoding="utf-8") as f:
                        f.write("\n# shared store links (local only)\n" + "\n".join(added) + "\n")
                    done.append("git excludes")
    drive = drive_root()
    if text_value(fm, "drive") and drive:
        dp = os.path.join(drive, fm["drive"])
        if not os.path.isdir(dp):
            os.makedirs(dp, exist_ok=True)
            done.append("Drive folder")
    print("%s: %s" % (name, ", ".join(done) if done else "already linked"))


def cmd_link():
    for area, project, sp in projects():
        link_project(area, project, sp)
    return 0


# ---------------------------------------------------------------- new

README_TEMPLATE = """---
area: {area}
project: {project}
kind: {kind}
{local_line}drive: brain-artifacts/{area}/{project}
---

# {project}

<One or two sentences: what this project is.>

## Where things are

- Store (synced): this folder
{local_bullet}- Large finished files: Google Drive, `brain-artifacts/{area}/{project}/`
"""


def cmd_new(argv):
    if len(argv) < 2:
        print("usage: brain new AREA PROJECT [--local PATH] [--kind code|documents|confidential]")
        return 2
    area, project = argv[0], argv[1]
    local, kind = None, "documents"
    rest = argv[2:]
    while rest:
        flag = rest.pop(0)
        if flag == "--local" and rest:
            local = rest.pop(0)
        elif flag == "--kind" and rest:
            kind = rest.pop(0)
    for part in (area, project):
        if not re.match(r"^[a-z0-9][a-z0-9-]*$", part):
            print("Names are lowercase letters, digits and hyphens: %s" % part)
            return 2
    if kind not in KINDS:
        print("kind must be one of: %s" % ", ".join(sorted(KINDS)))
        return 2
    sp = os.path.join(PROJECTS, area, project)
    if os.path.exists(sp):
        print("Already exists: %s" % short(sp))
        return 1
    os.makedirs(os.path.join(sp, "memory"))
    shown = short(os.path.abspath(os.path.expanduser(local))) if local else None
    with open(os.path.join(sp, "README.md"), "w", encoding="utf-8") as f:
        f.write(README_TEMPLATE.format(
            area=area, project=project, kind=kind,
            local_line=("local: %s\n" % shown) if shown else "",
            local_bullet=("- Local (not synced): `%s`\n" % shown) if shown else ""))
    print("Created %s" % short(sp))
    link_project(area, project, sp)
    print("Next: fill in the README, and add the project to ~/brain/index.md.")
    return 0


# ---------------------------------------------------------------- guard

def cmd_guard():
    code, out = run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"], cwd=STORE)
    reasons = []
    for rel in [r for r in out.split("\0") if r]:
        path = os.path.join(STORE, rel)
        if not os.path.isfile(path) or rel.startswith(".obsidian/"):
            continue
        size = os.path.getsize(path)
        ext = os.path.splitext(rel)[1].lower()
        if size > BLOCK_BYTES:
            reasons.append("%s is %.1f MB; large files go to Drive with a pointer note"
                           % (rel, size / 1048576.0))
        if ext in BAD_EXT:
            reasons.append("%s: this file type does not belong in the store" % rel)
        if ext in TEXT_EXT and size <= BLOCK_BYTES:
            with open(path, encoding="utf-8", errors="ignore") as f:
                if find_secret(f.read()):
                    reasons.append("%s contains something that looks like a secret or identity number" % rel)
    if reasons:
        sys.stderr.write("Commit refused by the store guard:\n")
        for r in reasons:
            sys.stderr.write("  - %s\n" % r)
        sys.stderr.write("Remove or move these files, then commit again.\n")
        return 1
    return 0


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "check":
        return cmd_check("--quiet" in args)
    if cmd == "link":
        return cmd_link()
    if cmd == "new":
        return cmd_new(args[1:])
    if cmd == "guard":
        return cmd_guard()
    if cmd == "incoming":
        return cmd_incoming("--done" in args)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
