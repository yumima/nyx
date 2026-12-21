#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""nyx: tests, watches and improves other applications. See docs/DESIGN.md.

  python3 nyx.py check ~/code/my-app    one application: reads its .nyx/app.toml
  python3 nyx.py check                  every application listed in ~/.config/nyx/apps
"""
import pathlib
import re
import sys
import tomllib

APPS = pathlib.Path("~/.config/nyx/apps").expanduser()   # one checkout per line, on this computer only

SECRETS = {
    "an email address": re.compile(r"[\w.+-]+@(?!example\.com)[\w-]+\.[a-z]{2,}", re.I),
    "a key": re.compile(r"AKIA[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|gsk_\w{20,}|AIza[\w-]{30,}|whsec_\w{20,}|[sr]k_live_\w{16,}|sk-[\w-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"),
}

# What a job may touch, and what each thing brings with it. This is the engine's knowledge, not the
# app's: an app can't declare its feedback "trusted".  U = written by strangers (or made from such
# text), P = private data or systems, C = changes something people outside Nyx see.
READS = {"code": "", "feedback": "U", "social": "U", "web": "U", "metrics": "P", "queue": "U"}
WRITES = {"queue": "", "report": "", "pull-request": "C", "reply": "C", "post": "C", "content-draft": "C"}
MODES = {"shadow", "draft", "approve", "auto"}   # record only · prepare · act after a yes · act alone
SOURCES = {"github-issues", "s3-json", "none"}
REQUIRED = {
    "": {"name": str, "repo": str, "visibility": str, "about": str},
    "feedback": {"source": str, "location": str, "has_personal_data": bool, "owner_topics": str},
    "build": {"prepare": list, "blocked_hosts": list},
    "tests": {"on_commit": list, "nightly": list, "weekly": list},
    "monitor": {"urls": list},
    "review": {"rules": list, "max_files": int, "owner_paths": list, "refused_paths": list},
    "release": {"command": str},
    "jobs": {},
}
OPTIONAL = {"build": {"serve", "ready_url"}}

# The engine's own rules. No app can set them, so an app's config can never loosen them.
FIXED = ("no job can merge or release", "no agent changes .nyx/, and Nyx reads it only from the main branch", "the rule of two", "the reader has no tools", "agent code runs only in the sealed container",
         "limits: 2 open PRs per application, 5 coding tasks a day, 45 minutes and 2 tries a task")


def risks(job, config):
    """Which of U, P and C a job holds (the rule of two). Unknown sources and actions count as all three."""
    if any(x not in READS for x in job["reads"]) or any(x not in WRITES for x in job["writes"]):
        return {"U", "P", "C"}
    traits = set("".join(READS[x] for x in job["reads"]) + "".join(WRITES[x] for x in job["writes"]))
    if ("code" in job["reads"] and config["visibility"] == "private") or ("feedback" in job["reads"] and config["feedback"]["has_personal_data"]):
        traits.add("P")
    return traits


def job_problems(job, config):
    """What is wrong with one job, including the rule of two (docs/RESEARCH.md)."""
    fields = {"enabled": bool, "reads": list, "writes": list, "mode": str, "purpose": str}
    if not isinstance(job, dict) or any(type(job.get(f)) is not kind for f, kind in fields.items()) or set(job) - set(fields):
        return [f"needs exactly {', '.join(fields)}"]
    found = [f"can't read {x!r}" for x in job["reads"] if x not in READS]
    found += [f"can't write {x!r}" for x in job["writes"] if x not in WRITES]   # merge and release are not on the list
    if job["mode"] not in MODES:
        found.append(f"mode must be one of {sorted(MODES)}")
    if found:
        return found
    traits = risks(job, config)
    if job["mode"] == "auto" and traits == {"U", "P", "C"}:
        found.append("reads strangers' text, touches private data and changes things: a person must approve it (mode can't be auto)")
    if job["mode"] == "shadow" and "C" in traits:
        found.append("mode is shadow, but it writes something people see")
    return found


def app_paths():
    """The applications this computer manages."""
    lines = APPS.read_text(encoding="utf-8").splitlines() if APPS.is_file() else []
    return [pathlib.Path(line.strip()).expanduser() for line in lines if line.strip() and not line.startswith("#")]


def problems(app, need_checkout=True):
    """What is wrong with the .nyx folder in one application; empty when it can be used."""
    folder = app / ".nyx"
    try:
        config = tomllib.loads((folder / "app.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        return [f"app.toml can't be read: {error}"]
    # Checked for a private repository too: it may be opened up, and its history stays.
    found = [f"{path.name} contains {what}" for path in sorted(folder.rglob("*")) if path.is_file()
             for what, pattern in SECRETS.items() if pattern.search(path.read_text(encoding="utf-8", errors="replace"))]
    jobs = config.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        return ["at least one [jobs.<name>] is needed"]
    for section, fields in REQUIRED.items():
        if section == "jobs":
            continue
        values = config if section == "" else config.get(section, {})
        for field, kind in fields.items():
            if type(values.get(field)) is not kind:
                found.append(f"{section + '.' if section else ''}{field} must be a {kind.__name__}")
        # An unknown setting is refused: a typo in a guard must not switch it off silently.
        known = set(fields) | OPTIONAL.get(section, set()) | (set(REQUIRED) if section == "" else set())
        found += [f"unknown setting: {section + '.' if section else ''}{key}" for key in values if key not in known]
    if found:
        return found
    if config["visibility"] not in ("private", "public"):
        found.append("visibility must be private or public")
    if config["feedback"]["source"] not in SOURCES:
        found.append(f"feedback.source must be one of {sorted(SOURCES)}")
    for name, job in jobs.items():
        found += [f"jobs.{name}: {line}" for line in job_problems(job, config)]
    if not config["review"]["owner_paths"] or not config["review"]["refused_paths"]:
        found.append("review.owner_paths and review.refused_paths can't be empty")
    if need_checkout:
        checkout = app
        if not (checkout / ".git").exists():
            found.append(f"{checkout} is not a git checkout")
        else:
            found += [f"review.rules: {rule} is not in the app" for rule in config["review"]["rules"] if not (checkout / rule).is_file()]
            # A refused path may name something that doesn't exist yet: an agent must not create it either.
            for pattern in config["review"]["owner_paths"]:
                if not any(checkout.glob(pattern)):
                    found.append(f"{pattern} matches nothing in the app, so it guards nothing")
    return found


def main(args):
    if not args or args[0] != "check" or len(args) > 2:
        print(__doc__)
        return 2
    apps = [pathlib.Path(args[1]).expanduser().resolve()] if len(args) == 2 else app_paths()
    if not apps:
        print(f"No applications listed in {APPS}. Copy examples/template/.nyx into your repository to start.")
        return 1
    failed = False
    for app in apps:
        found = problems(app)
        failed = failed or bool(found)
        print(f"{app.name}: {'ok' if not found else 'NOT USABLE'}")
        for line in found:
            print(f"  - {line}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
