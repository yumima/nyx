# SPDX-License-Identifier: AGPL-3.0-only
"""A source: what an application's CI at GitHub found, for tests that run there and not on this computer, such as a
mobile application's. Location: https://api.github.com/repos/<owner>/<name>/actions for every workflow, or
.../actions/workflows/<file> for one; ?branch=<name> after either keeps to one branch.
Of each workflow on each branch only the newest finished run is looked at, and it is an item only when it did not
succeed: its text names the run, the jobs that failed and the steps they failed at. A cancelled run is
passed over, since it says neither that anything failed nor that it works: that is said, and the run before it still counts.
Three in a row are an item: one that hangs until its time is up is cancelled too, each time. The same failed run is the same
item, and new once more when its jobs, unread the first time, can be read; a run that succeeded is nothing new. A fork's
branch is a branch of its own, and named as the fork's. What a step wrote is not read: GitHub keeps it at another address.
A public repository needs no key; a private one a token that can read its actions. Without a key GitHub answers
this computer's address 60 times an hour in all: Nyx refuses a job that reads this source more often than hourly without one."""
import time
import urllib.parse

import common

SEEN, DETAILED = 30, 5   # runs looked at, and failed runs whose jobs are asked after
ROW = 3   # cancelled runs of one workflow and branch in a row that are more than a newer push taking an older one's place
ENOUGH = 40   # seconds after which no further run's jobs are asked for: the seal gives a whole call 120
FINE = ("success", "skipped", "neutral")
HEADERS = {"Accept": "application/vnd.github+json"}
JOBS = 100   # jobs of one run asked for at once, the most the code host gives


def failed(run):
    """The jobs of a run that did not succeed, each with the steps it failed at; said as unknown where they can't be read."""
    try:
        answer = common.told(f"{run['jobs_url']}?per_page={JOBS}", headers={**HEADERS, **common.bearer()})
        jobs, count = answer.get("jobs", []), answer.get("total_count")
    except Exception:
        return "its jobs could not be read"
    if not isinstance(jobs, list) or not all(isinstance(job, dict) for job in jobs):   # an answer of another shape says nothing of its jobs
        return "its jobs could not be read"
    unread = count - len(jobs) if type(count) is int and count > len(jobs) else 0   # a run with more jobs than one answer holds: the rest are not known
    lines = []
    for job in jobs:
        if job.get("conclusion") not in FINE:
            listed = job.get("steps") if isinstance(job.get("steps"), list) else []   # a job with no list of steps is named without them
            steps = ", ".join(str(step.get("name", "")) for step in listed if isinstance(step, dict) and step.get("conclusion") not in FINE and step.get("conclusion"))
            lines.append(f"job {job.get('name', '')}: {job.get('conclusion') or 'not finished'}" + (f", at the step(s): {steps}" if steps else ""))
    if unread:
        return "\n".join([*lines, f"{unread} more job(s) of it were not read"]) if lines else "its jobs could not be read"
    return "\n".join(lines) or "no job of it is said to have failed"


def read(request):
    location, _, query = request["location"].partition("?")
    branch = urllib.parse.parse_qs(query).get("branch", [""])[0]
    ours = lambda run: str(run.get("jobs_url", "")).startswith(location.split("/repos/")[0] + "/repos/")
    asked = f"{location.rstrip('/')}/runs?status=completed&per_page={SEEN}" + (f"&branch={urllib.parse.quote(branch, safe='')}" if branch else "")
    newest, found, stopped, began = {}, [], {}, time.monotonic()
    for run in common.told(asked, headers={**HEADERS, **common.bearer()}).get("workflow_runs", []):   # the newest first
        which = run.get("workflow_id"), run.get("head_branch"), (run.get("head_repository") or {}).get("full_name")   # a fork's branch of the same name is another branch
        if which not in newest and run.get("conclusion") == "cancelled":
            stopped.setdefault(which, []).append(run)
            if len(stopped[which]) < ROW:
                continue
            run = stopped[which][0]
        newest.setdefault(which, run)
    for run in newest.values():
        if run.get("conclusion") in FINE:
            continue
        said = failed(run) if len(found) < DETAILED and time.monotonic() - began < ENOUGH and ours(run) else "its jobs were not asked after"
        unread = said in ("its jobs were not asked after", "its jobs could not be read")
        fork = (run.get("head_repository") or {}).get("full_name")
        fork = f" of {fork}" if fork and f"/repos/{fork}/" not in location + "/" else ""
        text = (f"CI: workflow {run.get('name', '')}, run {run.get('run_number', '')} on {run.get('head_branch', '')}{fork} at {str(run.get('head_sha', ''))[:7]}, by {run.get('event', '')}: {run.get('conclusion')}\n"
                f"{run.get('html_url', '')}\n\n{said}")
        found.append({"id": f"{run['id']}@{run.get('conclusion')}" + ("@jobs-unread" if unread else ""), "text": text[:20_000], "at": run.get("updated_at", "")})
    return {"items": found, **({"more": "the newest run of a workflow was cancelled, so what it would have found is not known"} if any(newest.get(which) is not runs[0] for which, runs in stopped.items()) else {})}


common.serve(read=read)
