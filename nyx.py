#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""nyx: a control framework for agents that run an application and its business operations. See docs/DESIGN.md.

  python3 nyx.py check ~/code/my-app    one application: reads its .nyx/app.toml
  python3 nyx.py check                  every application listed in ~/.config/nyx/apps
"""
import pathlib
import re
import sys
import tomllib

APPS = pathlib.Path("~/.config/nyx/apps").expanduser()   # one checkout per line, on this computer only
HOST = pathlib.Path("~/.config/nyx/host.toml").expanduser()   # the owner's own settings: which engines this computer has

SECRETS = {
    "an email address": re.compile(r"(?<![\w.+-])[\w.+-]+@(?!example\.com(?![\w.-]))[\w-]+\.[^\W\d_]{2,}", re.I),   # starts only at a word's start, so a long word costs one pass
    "a key": re.compile(r"AKIA[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}|gsk_\w{20,}|AIza[\w-]{30,}|whsec_\w{20,}|[sr]k_live_\w{16,}|sk-[\w-]{20,}|xox[abprs]-[\w-]{10,}|eyJ[\w-]{10,}\.[\w-]{10,}\.|-----BEGIN [A-Z ]*PRIVATE KEY"),
}

# Nyx has no list of jobs. A job reads sources and makes things, and an application declares both.
# What Nyx fixes is what each of them carries, because an application can't declare its own input "trusted".
#
# A source carries U (text written by strangers) and P (private data). Nyx's own connectors are listed
# here; a connector an application brings (./connectors/...) counts as both.
SOURCE_CONNECTORS = {"github-issues": "U", "s3-json": "U", "web": "U"}
OUTPUT_CONNECTORS = {}                       # Nyx's own connectors for effects; none yet
OWN = "./connectors/"                        # an application's own connector, inside its .nyx folder
# What a job makes is one of three kinds, and the guard treats each kind the same whatever the job is:
INSIDE = ("item", "report", "draft")         # stays with Nyx and the people it answers to
PROPOSALS = ("issue", "pull-request")        # waits for the authority, outside Nyx
# ... and an effect: any [outputs.<name>] the application declares. It takes effect when done, so each one needs a person's yes.
NEVER = ("merge", "approve", "release")      # no job may do these, so no output may be called this
MODES = ("shadow", "draft", "approve")       # keep the result here · propose · carry out effects, each after a yes
SCHEDULES = ("every_5_minutes", "hourly", "nightly", "weekly", "on_commit", "on_new")   # on_new: when a source the job reads has something new
EFFECTS_A_DAY = 20                          # the most any one output may be used in a day; an application can only lower it
ENGINE_KINDS = ("model", "coding")
LIMITS = {"open_pull_requests": 2, "coding_tasks_a_day": 5, "issues_a_day": 10}   # per repository; on this computer; per application

REQUIRED = {
    "": {"name": str, "repo": str, "visibility": str, "about": str},   # repo: the repository that holds this .nyx folder
    "authority": {"people": list},
    "build": {"prepare": list, "blocked_hosts": list},
    "tests": {"on_commit": list, "nightly": list, "weekly": list},
    "monitor": {"urls": list},
    "paths": {"refused": list, "to_authority": list},
}
OPTIONAL = {
    "": {"repos": list},                                                  # the application's other repositories
    "limits": {name: int for name in ("open_pull_requests", "coding_tasks_a_day", "issues_a_day")},   # lower than Nyx's, never higher
    "authority": {"reviewers": list},
    "build": {"serve": str, "ready_url": str},
    "data": {"code_may_leave": bool, "business_data_may_leave": bool},   # absent means no: nothing leaves this computer
    "engines": {"model": list, "coding": list},                           # narrows the owner's choice, never widens it
}
TABLES = {   # sections that hold one table per name
    "sources": ({"connector": str, "location": str}, {"secret": str, "personal_data": bool, "owner_topics": str}),
    "outputs": ({"connector": str, "location": str, "max_a_day": int}, {"secret": str, "approvals": int, "disclosure": str}),
    "jobs": ({"enabled": bool, "purpose": str, "reads": list, "makes": list, "mode": str, "schedule": str}, {}),
}
SECTIONS = set(REQUIRED) | set(OPTIONAL) | set(TABLES) | {"secrets"}


def risks(job, config):
    """What a job's reading brings: U for strangers' text, P for private data. Anything unknown counts as both."""
    found = set()
    reads = job.get("reads") if isinstance(job, dict) else None
    if not isinstance(reads, list):
        return {"U", "P"}
    for name in reads:
        if name == "code":
            if config.get("visibility") != "public":
                found.add("P")
            continue
        sources = config.get("sources")
        source = sources.get(name) if isinstance(sources, dict) and isinstance(name, str) else None
        if not isinstance(source, dict):
            return {"U", "P"}
        found |= set(SOURCE_CONNECTORS.get(source.get("connector"), "UP"))
        if source.get("personal_data", True) is not False:   # when unsure, private
            found.add("P")
    return found


def fields_problems(where, values, required, optional):
    """Wrong or unknown settings in one table. An unknown setting is refused: a typo in a guard must not switch it off silently."""
    if not isinstance(values, dict):
        return [f"{where.rstrip('.')} must be a table"]
    found = [f"{where}{field} must be a {kind.__name__}" for field, kind in required.items() if type(values.get(field)) is not kind]
    found += [f"{where}{field} must be a {kind.__name__}" for field, kind in optional.items() if field in values and type(values[field]) is not kind]
    found += [f"{where}{field} must be a list of text" for field, value in values.items()
              if type(value) is list and not all(type(one) is str and one for one in value)]
    return found + [f"unknown setting: {where}{key}" for key in values if key not in required and key not in optional]


def connector_problems(where, table, known, secrets, folder):
    found = []
    connector = table["connector"]
    if connector.startswith(OWN):
        path = (folder / connector).resolve()
        if folder.resolve() / "connectors" not in path.parents or not path.is_file():
            found.append(f"{where}connector: {connector} is not a file in .nyx/connectors")
    elif connector not in known:
        found.append(f"{where}connector: Nyx has no connector {connector!r}; put your own in .nyx/connectors/ and name it {OWN}<file>")
    if "secret" in table and table["secret"] not in secrets:
        found.append(f"{where}secret: {table['secret']!r} is not named in [secrets]")
    return found


def job_problems(name, job, config, folder):
    """What is wrong with one job, beyond its fields."""
    where, found = f"jobs.{name}: ", []
    # A job is its instructions and the cases that grade it. Without cases nothing shows it works, so it stays in shadow.
    if not (folder / "jobs" / f"{name}.md").is_file():
        found.append(f"{where}its instructions, .nyx/jobs/{name}.md, are missing")
    if job["mode"] != "shadow" and not (folder / "cases" / f"{name}.toml").is_file():
        found.append(f"{where}it has no cases, .nyx/cases/{name}.toml, so it can't leave shadow")
    for source in job["reads"]:
        if source != "code" and source not in config.get("sources", {}):
            found.append(f"{where}reads {source!r}, which is neither code nor a [sources.{source}]")
    effects = [made for made in job["makes"] if made in config.get("outputs", {})]
    for made in job["makes"]:
        if made not in INSIDE and made not in PROPOSALS and made not in effects:
            found.append(f"{where}makes {made!r}, which is neither one of {', '.join(INSIDE + PROPOSALS)} nor an [outputs.{made}]")
    if not job["makes"]:
        found.append(f"{where}makes nothing")
    if job["mode"] not in MODES:
        found.append(f"{where}mode must be one of {', '.join(MODES)}")
    elif job["mode"] == "approve" and not effects:
        found.append(f"{where}mode is approve, but the job only proposes: draft is as far as it goes")
    if job["schedule"] not in SCHEDULES:
        found.append(f"{where}schedule must be one of {', '.join(SCHEDULES)}")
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

    top = {key: value for key, value in config.items() if key not in SECTIONS - {""}}
    found += fields_problems("", top, REQUIRED[""], OPTIONAL[""])
    for section in sorted(SECTIONS - {""}):
        if section not in config and section not in REQUIRED:
            continue
        values = config.get(section, {})
        if section == "secrets":   # name = "what it is"; the value itself is never here
            if not isinstance(values, dict) or not all(isinstance(note, str) for note in values.values()):
                found.append("secrets must be a table of name = \"what it is\"")
        elif section in TABLES:
            required, optional = TABLES[section]
            for name, table in (values.items() if isinstance(values, dict) else [("", values)]):
                found += fields_problems(f"{section}.{name}.", table, required, optional)
        else:
            found += fields_problems(f"{section}.", values, REQUIRED.get(section, {}), OPTIONAL.get(section, {}))
    if not isinstance(config.get("jobs"), dict) or not config.get("jobs"):
        found.append("at least one [jobs.<name>] is needed")
    if found:
        return found

    if config["visibility"] not in ("private", "public"):
        found.append("visibility must be private or public")
    if not config["authority"]["people"] or not all(isinstance(who, str) and who for who in config["authority"]["people"]):
        found.append("authority.people must name at least one person, who can say yes to what Nyx waits for")
    secrets = config.get("secrets", {})
    for name, table in config.get("sources", {}).items():
        if name == "code":
            found.append("sources.code: code is the application's own repository, and needs no source")
        found += connector_problems(f"sources.{name}.", table, SOURCE_CONNECTORS, secrets, folder)
    for name, table in config.get("outputs", {}).items():
        if name in NEVER:
            found.append(f"outputs.{name}: no job may {name}")
        elif name in INSIDE or name in PROPOSALS:
            found.append(f"outputs.{name}: this name is Nyx's own")
        if not 1 <= table["max_a_day"] <= EFFECTS_A_DAY:
            found.append(f"outputs.{name}.max_a_day must be from 1 to {EFFECTS_A_DAY}")
        if table.get("approvals", 1) not in (1, 2):
            found.append(f"outputs.{name}.approvals must be 1 or 2")
        elif table.get("approvals") == 2 and len(set(config["authority"]["people"])) < 2:
            found.append(f"outputs.{name}.approvals is 2, but the authority names fewer than two people")
        found += connector_problems(f"outputs.{name}.", table, OUTPUT_CONNECTORS, secrets, folder)
    for name, most in config.get("limits", {}).items():
        if not 0 <= most <= LIMITS[name]:
            found.append(f"limits.{name} must be from 0 to {LIMITS[name]}: an application can lower a limit, never raise it")
    for which in ("refused", "to_authority"):   # a pattern that leaves the repository guards nothing in it
        found += [f"paths.{which}: {pattern!r} must be a path inside the repository"
                  for pattern in config["paths"][which] if pattern.startswith("/") or ".." in pattern.split("/")]
    for name, job in config["jobs"].items():
        found += job_problems(name, job, config, folder)
    if found:
        return found
    if need_checkout:
        if not (app / ".git").exists():
            found.append(f"{app} is not a git checkout")
        else:
            # A refused path may name something that doesn't exist yet: an agent must not create it either.
            found += [f"paths.to_authority: {pattern} matches nothing in the app, so it guards nothing"
                      for pattern in config["paths"]["to_authority"] if not any(app.glob(pattern))]
    return found


def host_problems(host):
    """What is wrong with the owner's settings on this computer. An engine that isn't listed here can't be used."""
    if not isinstance(host, dict) or set(host) - {"owner", "engines"} or not isinstance(host.get("engines", {}), dict):
        return ["host.toml may hold only owner and [engines.<name>] tables"]
    # The owner's account. Their yes counts for an application only when its authority.people lists this account.
    found = [] if isinstance(host.get("owner"), str) and host["owner"] else ["owner must name the owner's account"]
    for name, engine in host.get("engines", {}).items():
        found += fields_problems(f"engines.{name}.", engine, {"kind": str, "runs": str}, {"monthly_cap": int})
        if isinstance(engine, dict) and engine.get("kind") not in ENGINE_KINDS:
            found.append(f"engines.{name}.kind must be one of {', '.join(ENGINE_KINDS)}")
        if isinstance(engine, dict) and engine.get("runs") not in ("local", "outside"):
            found.append(f"engines.{name}.runs must be local or outside")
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
