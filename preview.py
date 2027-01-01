# SPDX-License-Identifier: AGPL-3.0-only
"""Seeing an application run before its change is merged: one commit, started in a copy, on its owner's press. See docs/DESIGN.md, section 5.

    preview.start(home, "shop", commit, who)      # returns once it answers, with its address
    preview.stop(home, "shop")

It is started as its tests start it, by `serve` and `prepare` in its `[build]`, and only where the owner lets its programs run
(`tests = "open"` in host.toml). A project of plain pages with an index.html needs neither: its files are served to this computer alone. One
of an application runs at a time, for LASTS seconds at most, and it is ended when Nyx is closed. Nothing is kept of what it does.
"""
import functools
import http.server
import pathlib
import re
import threading
import time
import urllib.parse
import uuid

import run
import service

LASTS = 1800     # seconds one runs before it is ended by itself
PAGES = "pages"  # what a project of plain pages is shown by
RUNNING, LOCK = {}, threading.RLock()   # (the home's data, application) -> what is shown of it


class Quiet(http.server.SimpleHTTPRequestHandler):
    """The files of the copy, to this computer alone, and to a page that asks by this computer's own name: another site's name for this address is refused."""
    def log_message(self, *said): pass
    def list_directory(self, path): self.send_error(404)
    def send_head(self):
        top, asked = pathlib.Path(self.directory).resolve(), pathlib.Path(self.translate_path(self.path)).resolve()   # where it really is: a name can be written in more than one way, and a link can lead out of the copy
        if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("127.0.0.1", "localhost") or not asked.is_relative_to(top) or any(part.startswith(".") for part in asked.relative_to(top).parts):
            self.send_error(404)
            return None
        return super().send_head()
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def way(home, application, commit="HEAD"):
    """How this application can be shown: "serve", PAGES, or "" where it can't; then `why` says what is missing."""
    build = application.config["build"]
    if "serve" in build:
        open_ = (home.host() or {}).get("applications", {}).get(application.config["name"], {}).get("tests") == "open"
        return ("serve", "") if open_ else ("", 'its programs may not run here: tests = "open" in host.toml lets them')
    try:
        return (PAGES, "") if run.git(application.path, "ls-tree", "--name-only", commit, "index.html") else ("", "its settings name no way to start it: serve and ready_url under [build]")
    except run.subprocess.SubprocessError:
        return "", "that commit is not there"


def now(home, app):
    """What is shown of this application, or None: {"commit", "stands": "starting", "running" or "failed", "url", "why", "since"}."""
    with LOCK:
        found = RUNNING.get((str(home.data), app))
        if found and found["stands"] == "running" and found["over"]():
            found.update(stands="failed", why="it ended by itself")
        return {name: found[name] for name in ("commit", "stands", "url", "why", "since")} if found else None


def start(home, app, commit, who):
    """Start this commit and wait until it answers. Returns the answer, its reason being the address where it runs."""
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer starts an application")
    held = run.stopped(home, app)
    if held is not None:
        return service.answer(run.REFUSED, f"stopped: {held}")
    application = run.applications(home).get(app)
    if application is None or application.config is None:
        return service.answer(run.REFUSED, f"{app} is not open here, or its settings can't be used")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        return service.answer(run.REFUSED, "no commit was named")
    how, why = way(home, application, commit)
    if not how:
        return service.answer(run.REFUSED, why)
    key, mine = (str(home.data), app), {"commit": commit, "stands": "starting", "url": "", "why": "", "since": time.time(), "end": lambda: None, "over": lambda: False, "ended": False}
    with LOCK:
        there = now(home, app)
        if there and there["stands"] == "starting":
            return service.answer(run.REFUSED, "another version is being started: end it first")
        if there and there["stands"] == "running" and there["commit"] == commit:
            return service.answer(run.DONE, there["url"])
        stop(home, app)
        RUNNING[key] = mine
    folder = home.data / "work" / app / f"preview-{uuid.uuid4().hex[:8]}"   # its own: the one before may still be ending
    def failed(reason):
        run.cleared(application.path, folder)
        with LOCK:
            mine.update(stands="failed", why=reason)
        return service.answer(run.REFUSED, reason)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        run.git(application.path, "worktree", "add", "--quiet", "--force", "--detach", str(folder), commit)
        if how == PAGES:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
            url, over, end = f"http://127.0.0.1:{server.server_address[1]}/", lambda: False, lambda: (server.shutdown(), server.server_close())
        else:
            with run.place(home, app, run.PRESSED, lambda: mine["ended"]):   # what makes it ready is a build like any other
                if (why := way(home, application, commit)[1]):   # the owner may have taken it back while it waited
                    return failed(why)
                started, broke = run.serve(application.config["build"], folder, reuse=False, keeps=run.kept(home, application))
            if started is None:
                return failed(broke or "it did not start")
            url, over, end = urllib.parse.urljoin(application.config["build"]["ready_url"], "/"), lambda: started.poll() is not None, lambda: run.end(started)
    except run.Halted as error:
        return failed(str(error))
    except Exception as error:   # said where the owner looks
        return failed(f"it could not be started ({type(error).__name__})")
    timer = threading.Timer(LASTS, stop, (home, app, commit))
    timer.daemon = True
    def ends():
        timer.cancel()
        try:
            end()
        finally:
            run.cleared(application.path, folder)
    with LOCK:
        if not mine["ended"]:
            at = urllib.parse.urlsplit(url)   # under the other name of this computer: a browser sends the cookie that opens Nyx's page to every port of 127.0.0.1, and an agent wrote what answers here
            url = at._replace(netloc=f"localhost:{at.port}").geturl() if at.hostname == "127.0.0.1" and at.port else url
            mine.update(stands="running", url=url, end=ends, over=over)
            timer.start()
            return service.answer(run.DONE, url)
    ends()   # it was ended while it started
    return service.answer(run.REFUSED, "it was ended")


def stop(home, app, commit=None):
    """End what is shown of this application; with `commit`, only where it is that one. Its copy goes with it."""
    with LOCK:
        found = RUNNING.get((str(home.data), app))
        if not found or commit not in (None, found["commit"]):
            return
        del RUNNING[str(home.data), app]
        found["ended"] = True
    found["end"]()


def over(home):
    """End all that was started for this home: Nyx is closing."""
    for data, app in list(RUNNING):
        if home is not None and data == str(home.data):
            stop(home, app)
