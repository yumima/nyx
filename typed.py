# SPDX-License-Identifier: AGPL-3.0-only
"""The commands typed in the field of the page, on a line that begins with /. See docs/DESIGN.md, section 6.

They are of the application whose home the field stands on, and no chief is asked for them. Those of SHOWN only read, each
as the terminal's session tells it. No answer to an item is among them: a yes is given where its exact content stands. Nor
is resume: that is the terminal's.
"""
import re

import service

# Every command, in the order of the list: (its name, what follows it, what it does).
COMMANDS = (
    ("new", "", "Begin a piece of work"),
    ("needs", "", "What needs you"),
    ("plan", "<words>", "Ask for a plan: tasks spelled out, no file changed"),
    ("ask", "<job> <words>", "Give one job a task, in your words"),
    ("run", "<job>", "Run one job now"),
    ("status", "", "Its jobs and how they stand"),
    ("ready", "", "Ready to build, market and operate? What is missing"),
    ("report", "", "What was done, held back and skipped"),
    ("log", "", "The ledger's latest lines"),
    ("stop", "", "Halt everything on this computer; resuming is done in a terminal: nyx resume"),
    ("help", "", "This list"),
)
SHOWN = ("status", "ready", "report", "log", "help")


def read(text):
    """(the command's name, the words after it) for a line that is a command, whether there is one of that name or not; None for words to the chief, a path like /etc/hosts among them."""
    found = re.fullmatch(r"/([A-Za-z]*)(?:\s+(.*))?", text.strip(), re.S)
    return (found[1].lower() or "help", (found[2] or "").strip()) if found else None


def wrong(name, rest):
    """Why this command can't be carried out as it is typed, or ""."""
    one = next((one for one in COMMANDS if one[0] == name), None)
    if one is None:
        return f"there is no command /{name[:40]}. / alone lists them; to send these words to the chief, begin with another sign"
    if len(rest.split(None, max(0, one[1].count("<") - 1))) != one[1].count("<"):
        return f"it is written /{name} {one[1]}".rstrip()
    return ""


def shown(home, app, name):
    """The lines one of SHOWN answers with. It changes nothing."""
    if name == "help":
        return [f"{('/' + one + ' ' + follows).rstrip():<22} {does}" for one, follows, does in COMMANDS]
    if name == "report":
        return service.report_lines(home, app=app)
    import session   # here, not at the top: only these need it
    lines = []
    session.Session(home, None, lines.append, None, app=app).command(name, [])
    return [line.removeprefix("  ") for line in lines] or ["Nothing yet."]


def planner(home, app):
    """The job a plan is asked of: the first that takes the owner's words and changes no file, or None."""
    return next((one["job"] for one in service.askable(home, app=app) if "pull-request" not in one["makes"]), None)
