# SPDX-License-Identifier: AGPL-3.0-only
"""Operating Nyx itself: set it up, add an application, copy its record away and bring it back, update it. See docs/DESIGN.md, section 15."""
import io
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tarfile
import tempfile

import ledger
import nyx
import state

UNIT = """[Unit]
Description=Nyx

[Service]
ExecStart={python} {nyx} run
Restart=on-failure
RestartSec=60

[Install]
WantedBy=default.target
"""


def init(home, owner):
    """Write this computer's settings. Never changes ones that are already there."""
    home.config.mkdir(parents=True, exist_ok=True)
    home.data.mkdir(parents=True, exist_ok=True)
    home.config.chmod(0o700)
    home.data.chmod(0o700)
    host, wrote = home.config / "host.toml", []
    if not host.exists():
        if nyx.host_problems({"owner": owner}):
            return [], ["name the owner's account: nyx init <account>"]
        host.write_text(f"owner = {json.dumps(owner)}\n\n# An engine a job may use. A model is anything that answers chat completions on this computer.\n"
                        '# [engines.local]\n# kind = "model"\n# runs = "local"\n# url = "http://127.0.0.1:11435"\n# model = "the model\'s name"\n', encoding="utf-8")
        wrote.append(host)
    for path, text in ((home.config / "apps", ""), (home.config / "nyx.service", UNIT.format(python=sys.executable, nyx=pathlib.Path(nyx.__file__).resolve()))):
        if not path.exists():
            path.write_text(text, encoding="utf-8")
            wrote.append(path)
    return wrote, []


def add(home, checkout):
    """List one more application, if its .nyx is usable. Returns (its settings or None, problems)."""
    checkout = pathlib.Path(checkout).expanduser().resolve()
    found = nyx.problems(checkout)
    if found:
        return None, found
    apps = home.config / "apps"
    listed = apps.read_text(encoding="utf-8").splitlines() if apps.is_file() else []
    if str(checkout) not in listed:
        home.config.mkdir(parents=True, exist_ok=True)
        apps.write_text("".join(line + "\n" for line in [*listed, str(checkout)]), encoding="utf-8")
    return nyx.load(nyx.read_folder(checkout))[0], []


def backup(home, copy):
    """Copy the record (state, ledger, this computer's settings) into one file. Keys are not copied: they are bound to this computer.
    Returns the ledger's head, to keep somewhere else: bringing the copy back checks against it."""
    copy = pathlib.Path(copy).expanduser()
    copy.unlink(missing_ok=True)
    opened = os.fdopen(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")   # never readable by another account, even while it is written
    with opened, state.lock(home.data), tempfile.TemporaryDirectory() as folder, tarfile.open(fileobj=opened, mode="w:gz") as tar:
        if (home.data / "state.db").exists():   # sqlite's own copy, so a half-written page is never copied
            source, target = sqlite3.connect(home.data / "state.db"), sqlite3.connect(pathlib.Path(folder) / "state.db")
            source.backup(target)
            source.close(); target.close()
            tar.add(pathlib.Path(folder) / "state.db", "data/state.db")
        for path, name in ((home.ledger, "data/ledger.jsonl"), (home.config / "host.toml", "config/host.toml"), (home.config / "apps", "config/apps")):
            if path.exists():
                tar.add(path, name)
    return ledger.head(home.ledger)


NAMES = {"data/state.db", "data/ledger.jsonl", "config/host.toml", "config/apps"}


def recover(home, copy, head=None):
    """Bring a copy back onto a computer that has no record yet. Returns the problems; nothing is written when there are any."""
    if home.ledger.exists() or (home.data / "state.db").exists():
        return [f"{home.data} already holds a record; a copy is brought back only onto an empty one"]
    try:
        with tarfile.open(pathlib.Path(copy).expanduser(), "r:gz") as tar:
            members = tar.getmembers()
            if any(member.name not in NAMES or not member.isfile() for member in members):
                return ["the copy holds something a Nyx copy never does"]
            held = {member.name: tar.extractfile(member).read() for member in members}
    except (OSError, tarfile.TarError) as error:
        return [f"the copy can't be read: {type(error).__name__}"]
    with tempfile.TemporaryDirectory() as folder:
        chain = pathlib.Path(folder) / "ledger.jsonl"
        chain.write_bytes(held.get("data/ledger.jsonl", b""))
        wrong = ledger.verify(chain, [head] if head else ())
    if wrong:
        return [f"the copy's ledger doesn't hold: {wrong[0]}"]
    for name, data in held.items():
        path = (home.data if name.startswith("data/") else home.config) / name.split("/", 1)[1]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o600)
    return []


def update(repo):
    """Move this copy of Nyx to its newest tagged version, only if that version's own tests pass. Returns (what happened, ok)."""
    def git(*args, **more):
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=300, **more)
    if git("status", "--porcelain").stdout.strip():
        return "this copy has changes of its own; nothing was updated", False
    git("fetch", "--tags", "--quiet")
    tags = git("tag", "--sort=-version:refname").stdout.split()
    if not tags:
        return "no tagged version exists; nothing was updated", False
    newest = tags[0]
    if git("rev-parse", "HEAD").stdout == git("rev-parse", f"{newest}^{{commit}}").stdout:
        return f"already at {newest}", True
    with tempfile.TemporaryDirectory() as folder:
        tree = pathlib.Path(folder) / "tree"
        if git("worktree", "add", "--detach", str(tree), newest).returncode:
            return f"{newest} can't be checked out; nothing was updated", False
        try:
            passed = subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"], cwd=tree, capture_output=True, timeout=900).returncode == 0
        except subprocess.TimeoutExpired:
            passed = False
        git("worktree", "remove", "--force", str(tree))
    if not passed:
        return f"{newest} fails its own tests; nothing was updated", False
    return (f"now at {newest}", True) if git("checkout", "--quiet", "--detach", newest).returncode == 0 else (f"{newest} passed, and switching to it failed", False)
