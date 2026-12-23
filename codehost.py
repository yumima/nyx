# SPDX-License-Identifier: AGPL-3.0-only
"""The code host: where a proposed pull request is opened for the authority. See docs/DESIGN.md, section 8.

An application names its code host in `[code_host]`, and the owner allows it on this computer with
`[applications.<name>] proposals = "open"`. Nyx pushes one branch of its own naming and opens one pull request.
It never merges, approves or closes another's work, and it pushes nothing where the main branch can be changed
without a review, unless the owner has said on this computer that they accept that. Two connectors: `github`, and
`git`, a plain remote with no code host at all, where the proposal is a branch the authority pulls. `github` signs
in with a token kept as a key when `secret` names one; without it, with this computer's own GitHub sign-in, through
`gh` and the checkout's remote.
"""
import base64
import json
import nyx
import pathlib
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import engines
import guard
import keys
import state

CONNECTORS = ("github", "git")
WEB, API = "https://github.com", "https://api.github.com"
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9_.][A-Za-z0-9_.-]*")
WAIT = 30


class NotReady(Exception):
    """Nothing was opened, for certain; the text says what is in the way."""


class Gone(NotReady):
    """What Nyx opened is no longer there."""


def problems(config):
    """What is wrong with an application's [code_host] table."""
    table = config.get("code_host")
    if table is None:
        return []
    found = [] if table.get("connector") in CONNECTORS else [f"code_host.connector must be one of {', '.join(CONNECTORS)}"]
    if table.get("connector") == "github":
        if "secret" in table and table["secret"] not in config.get("secrets", {}):
            found.append("code_host.secret must name a key listed in [secrets]: the one that holds the code host's token")
        if not REPO.fullmatch(config["repo"]):
            found.append("with code_host.connector github, repo is written owner/name")
    elif set(table) - {"connector"}:
        found.append("with code_host.connector git, no other setting applies: the branch is pushed to the checkout's own remote")
    return found


def addresses_problems(grant):
    """What is wrong with the addresses the owner gives for one application's code host, in host.toml."""
    return [f"{name} must be an https address" for name in ("web", "api")   # a sign-in is never sent in the clear, except to this computer itself
            if name in grant and not (isinstance(grant[name], str) and (grant[name].startswith(("https://", "file://")) or engines.is_local(grant[name])))]


def table_of(home, config):
    """An application's code host, with the addresses to use. The application says which kind; where it is, is the owner's
    to say, so that no application can point the question about the review rule, or the sign-in, somewhere else."""
    grant = (home.host() or {}).get("applications", {}).get(config["name"], {})
    return config["code_host"] | {name: grant[name] for name in ("web", "api") if name in grant}


def not_ready(home, application, host):
    """Why nothing can be opened for this application now; "" when it can."""
    config = application.config
    app, table = config["name"], config.get("code_host")
    if table is None:
        return "the application names no code host, so the proposal stays a branch of the checkout"
    if (host or {}).get("applications", {}).get(app, {}).get("proposals") != "open":
        return f"the owner hasn't let Nyx push this application's proposals from this computer: [applications.{app}] proposals = \"open\" in host.toml"
    if "secret" in table and keys.get(home, app, table["secret"]) is None:
        return f"the key {table['secret']!r} is not kept on this computer: nyx key set {app} {table['secret']}"
    if table["connector"] == "git" and "origin" not in run_git(application.path, "remote").stdout.split():
        return "the checkout has no remote to push to"
    if table["connector"] == "github" and "secret" not in table and shutil.which("gh") is None:
        return "gh, the code host's own program, is not installed, and no key is named to sign in with"
    return ""


def token_of(home, config):
    """The key the application names for its code host; None when it names none, and this computer's own sign-in is used."""
    table = config["code_host"]
    return keys.get(home, config["name"], table["secret"]) or "" if "secret" in table else None


def tip(application, branch):
    found = run_git(application.path, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    return found.stdout.strip() if found.returncode == 0 else ""


def run_git(path, *args, env=None):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, errors="replace", timeout=300, stdin=subprocess.DEVNULL,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})


def ask(table, token, method, path, body=None):
    """One request to the code host's API. Returns (status, answer); a status of 0 means no answer came."""
    if token is None:   # this computer's own sign-in, which `gh` keeps; nothing of it passes through Nyx
        try:
            done = subprocess.run(["gh", "api", "--include", "--method", method, path.lstrip("/"), *(["--input", "-"] if body is not None else [])],
                                  input=None if body is None else json.dumps(body), capture_output=True, text=True, errors="replace", timeout=WAIT * 2)
            head, _, rest = done.stdout.replace("\r\n", "\n").partition("\n\n")
            return int(head.split()[1]), json.loads(rest or "null")
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return 0, None
    request = urllib.request.Request(table.get("api", API).rstrip("/") + path, method=method, data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                              "User-Agent": "nyx", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=WAIT) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read() or b"null")
        except ValueError:
            return error.code, None
        finally:
            error.close()
    except (OSError, ValueError):
        return 0, None


def main_branch(application):
    """The main branch's own name at the code host."""
    if application.ref.endswith("/HEAD"):   # a clone's pointer to the main branch, not a branch itself
        named = run_git(application.path, "symbolic-ref", "--short", f"refs/remotes/{application.ref}")
        if named.returncode == 0 and named.stdout.strip():
            return named.stdout.strip().split("/", 1)[-1]
    return application.ref.split("/", 1)[-1] if application.ref.startswith("origin/") else application.ref


def reviewed(table, token, repo, branch):
    """Does the code host require a review before anything reaches the main branch, of this sign-in too? True, False,
    or None when it can't be read. A rule that the sign-in can step around is no rule for it."""
    where = urllib.parse.quote(branch, safe="")
    status, rules = ask(table, token, "GET", f"/repos/{repo}/rules/branches/{where}")
    asked = [rule for rule in rules if isinstance(rule, dict) and rule.get("type") == "pull_request"
             and (rule.get("parameters") or {}).get("required_approving_review_count", 0) >= 1] if status == 200 and isinstance(rules, list) else []
    for rule in asked:
        got, whole = ask(table, token, "GET", f"/repos/{repo}/rulesets/{int(rule.get('ruleset_id', 0))}")
        if got == 200 and isinstance(whole, dict) and whole.get("enforcement") == "active" and whole.get("current_user_can_bypass") == "never":
            return True
    second, protection = ask(table, token, "GET", f"/repos/{repo}/branches/{where}/protection")
    if second == 200 and isinstance(protection, dict):
        reviews = protection.get("required_pull_request_reviews") or {}
        if reviews.get("required_approving_review_count", 0) < 1 or not (protection.get("enforce_admins") or {}).get("enabled"):
            return False
        return True if not any((reviews.get("bypass_pull_request_allowances") or {}).values()) else None   # someone may step around it, and Nyx can't tell who signs it in
    unprotected = second == 404 and isinstance(protection, dict) and "not protected" in str(protection.get("message", "")).lower()
    return False if status == 200 and not asked and unprotected else None   # anything else was not a clear answer


def pulls(table, token, repo, branch):
    """The pull requests for one of Nyx's branches, or None when the code host can't be read."""
    owner = repo.split("/")[0]
    status, found = ask(table, token, "GET", f"/repos/{repo}/pulls?state=all&head={urllib.parse.quote(f'{owner}:{branch}', safe='')}")
    return found if status == 200 and isinstance(found, list) else None


def find(home, application, item):
    """Was this proposal opened before? Its result, state.ABSENT when it certainly was not, None when it can't be told."""
    config, branch = application.config, item["content"].get("branch", "")
    table = table_of(home, config)
    if table["connector"] == "git":
        there = run_git(application.path, "ls-remote", "--heads", "origin", branch)
        return None if there.returncode else {"ref": f"{branch} at the checkout's remote"} if there.stdout.strip() else state.ABSENT
    if item["kind"] == "issue":   # looked for by the mark Nyx leaves in everything it opens
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(item["made"] - 60))
        for page in range(1, 51):
            status, found = ask(table, token_of(home, config), "GET", f"/repos/{config['repo']}/issues?state=all&per_page=100&since={since}&page={page}")
            if status != 200 or not isinstance(found, list):
                return None
            mine = [one for one in found if isinstance(one, dict) and f"<!-- nyx:{item['id']} -->" in str(one.get("body"))]
            if mine:
                return {"ref": mine[0]["html_url"]}
            if len(found) < 100:
                return state.ABSENT
        return None
    found = pulls(table, token_of(home, config), config["repo"], branch)
    return None if found is None else {"ref": found[0]["html_url"]} if found else state.ABSENT


def words(content):
    """An item's content as the text of an issue: each field under its name."""
    return "\n\n".join(f"**{name}**\n\n{value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)}" for name, value in sorted(content.items()) if name != "title")


def open_issue(home, application, item):
    """Open one issue for the authority. Returns {"ref": where it is}; raises NotReady when it is certain that nothing was opened."""
    config, content = application.config, item["content"]
    table = table_of(home, config)
    if table["connector"] != "github":
        raise NotReady("a plain git remote has no issues")
    title = next((content[name] for name in ("title", "summary", "text") if isinstance(content.get(name), str) and content[name].strip()), "an item from Nyx").splitlines()[0]
    body = f"{words(content)}\n\nOpened by Nyx (job `{item['job']}`).\n\n<!-- nyx:{item['id']} -->"
    title, body = (text.replace(str(pathlib.Path.home()), "~") for text in (title, body))   # where things are on this computer is no one else's business
    held = [what for what, pattern in nyx.SECRETS.items() if pattern.search(title + "\n" + body)]
    if held:   # an issue is read by everyone the repository is open to
        raise NotReady(f"its text holds what looks like {held[0]}; nothing was opened")
    status, made = ask(table, token_of(home, config), "POST", f"/repos/{config['repo']}/issues", {"title": title[:200], "body": body})
    if status == 201 and isinstance(made, dict) and isinstance(made.get("html_url"), str):
        return {"ref": made["html_url"]}
    if 400 <= status < 500:
        raise NotReady(f"the code host refused the issue ({status}): {str((made or {}).get('message', ''))[:200]}")
    raise RuntimeError("the code host gave no clear answer")


def summary(home, application, id, text, ref=None):
    """Open the one issue that carries an application's summary, or with `ref` put the text into the one that is there.
    Only its text is written: whether it is open, pinned or labelled is the authority's, and nothing written there is
    read back. Returns {"ref": where it is}; raises NotReady when it is certain that nothing was written, Gone when
    the issue is no longer there."""
    config = application.config
    table, number = table_of(home, config), str(ref or "").rstrip("/").rsplit("/", 1)[-1]
    if table["connector"] != "github" or ref and not number.isdigit():
        raise NotReady("a plain git remote has no issues")
    body = f"{text}\n\n<!-- nyx:{id} -->".replace(str(pathlib.Path.home()), "~")
    held = [what for what, pattern in nyx.SECRETS.items() if pattern.search(body)]
    if held:   # an issue is read by everyone the repository is open to
        raise NotReady(f"its text holds what looks like {held[0]}; nothing was written")
    path, sent = (f"/repos/{config['repo']}/issues/{number}", {"body": body}) if ref else (f"/repos/{config['repo']}/issues", {"title": f"Nyx: what it is doing for {config['name']}"[:200], "body": body})
    status, made = ask(table, token_of(home, config), "PATCH" if ref else "POST", path, sent)
    if status in (200, 201) and isinstance(made, dict) and isinstance(made.get("html_url"), str):
        return {"ref": made["html_url"]}
    if ref and status in (404, 410):
        raise Gone("its summary issue is no longer at the code host")
    if 400 <= status < 500:
        raise NotReady(f"the code host refused the summary ({status}): {str((made or {}).get('message', ''))[:200]}")
    raise RuntimeError("the code host gave no clear answer")


def push(application, table, token, *what):
    """One push of Nyx's own, with no hook of the checkout run: a hook is the application's code, and would see the sign-in."""
    if table["connector"] == "git":
        return run_git(application.path, "push", "--quiet", "--no-verify", "origin", *what)
    there = f"{table.get('web', WEB).rstrip('/')}/{application.config['repo']}.git"   # the repository that was asked about, whatever the checkout's remote is
    if token is None:   # this computer's own sign-in, handed to git by the code host's own program
        return run_git(application.path, "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential", "push", "--quiet", "--no-verify", there, *what)
    header = "Authorization: Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()   # in the environment, never an argument
    return run_git(application.path, "-c", "credential.helper=", "push", "--quiet", "--no-verify", there, *what,
                   env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraheader", "GIT_CONFIG_VALUE_0": header})


def open(home, application, item, host=None):
    """Push the proposal's branch and open its pull request. Returns {"ref": where it is}. Raises NotReady when it is
    certain that nothing is left opened; any other error means it can't be told."""
    config, content = application.config, item["content"]
    app, table, branch = config["name"], table_of(home, config), content["branch"]
    if not guard.BRANCH.fullmatch(branch):
        raise NotReady("the branch is not one of Nyx's own")
    token, repo = token_of(home, config), config["repo"]
    if token == "":
        raise NotReady(f"the key {table['secret']!r} is not kept on this computer")
    # What signs Nyx in can push, so the line against merging unreviewed is the code host's own rule. Without it nothing
    # is pushed, unless the owner has written on this computer that they accept a main branch with no such rule. A plain
    # remote can't be asked, so it always needs the owner's word.
    if (host or {}).get("applications", {}).get(app, {}).get("review_rule") != "waived":
        required = None if table["connector"] == "git" else reviewed(table, token, repo, main_branch(application))
        if not required:
            raise NotReady(f"the code host {'does not require' if required is False else 'did not say whether it requires'} a review, binding this sign-in too, before a change reaches "
                           f"{main_branch(application)}; the owner can accept that with [applications.{app}] review_rule = \"waived\" in host.toml")
    commit = content.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit) or tip(application, branch) != commit:
        raise NotReady("the branch no longer holds the change this item describes")   # what is pushed is what was shown, or nothing
    pushed = push(application, table, token, f"{commit}:refs/heads/{branch}")
    if pushed.returncode:
        raise NotReady(f"the branch could not be pushed: {pushed.stderr.replace(token or 'no key in use', '…').strip()[-200:]}")
    if table["connector"] == "git":
        return {"ref": f"{branch} at the checkout's remote"}
    body = (f"{content.get('summary', '').strip()}\n\nThe application's tests on this change: {content.get('tests', 'not run')}\n\n"
            f"Proposed by Nyx (job `{item['job']}`); the change was written by a coding engine. Nyx does not merge: review and merge are the authority's.\n\n<!-- nyx:{item['id']} -->")
    status, made = ask(table, token, "POST", f"/repos/{repo}/pulls", {"title": content.get("title", branch)[:200], "head": branch, "base": main_branch(application), "body": body})
    if status == 201 and isinstance(made, dict) and isinstance(made.get("html_url"), str):
        return {"ref": made["html_url"]}
    if 400 <= status < 500:
        there = pulls(table, token, repo, branch)
        if there:   # it is there already: the one Nyx opened before
            return {"ref": there[0]["html_url"]}
        if there == [] and push(application, table, token, "--delete", f"refs/heads/{branch}").returncode == 0:   # refused, and the branch is taken back
            raise NotReady(f"the code host refused the pull request ({status}): {str((made or {}).get('message', ''))[:200]}")
    raise RuntimeError("the code host gave no clear answer")


def standing(home, application, item):
    """Where an opened proposal stands at the code host: "open", "merged", "closed", or None when it can't be told."""
    config = application.config
    table = table_of(home, config) if "code_host" in config else None
    if not table:
        return None
    if table["connector"] == "git":   # no code host to ask: a branch the authority removed from the remote, unmerged, is their no
        try:
            there = run_git(application.path, "ls-remote", "--heads", "origin", f"refs/heads/{item['content']['branch']}")
        except (OSError, subprocess.TimeoutExpired):
            return None
        return None if there.returncode else "open" if there.stdout.strip() else "closed"   # a remote that didn't answer says nothing
    found = pulls(table, token_of(home, config), config["repo"], item["content"]["branch"])
    if not found:
        return None
    return "merged" if found[0].get("merged_at") else "open" if found[0].get("state") == "open" else "closed"


def issue_open(home, application, item):
    """Whether an issue Nyx opened is still open at the code host: True, False, or None when it can't be told."""
    config = application.config
    table = table_of(home, config) if "code_host" in config else None
    number = str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1]
    if not table or table["connector"] != "github" or not number.isdigit():
        return None
    status, found = ask(table, token_of(home, config), "GET", f"/repos/{config['repo']}/issues/{number}")
    return found.get("state") == "open" if status == 200 and isinstance(found, dict) else None


def withdraw(home, application, item):
    """Close a proposal Nyx opened, after a person rejected it, and remove its branch there. Returns what could not be done, or ""."""
    config, branch = application.config, item["content"].get("branch", "")
    table = table_of(home, config) if "code_host" in config else None
    if not table or not guard.BRANCH.fullmatch(branch):
        return ""
    if table["connector"] == "git":
        there = run_git(application.path, "ls-remote", "--heads", "origin", branch)
        if there.returncode:
            return "the remote could not be reached, so its branch is still there"
        gone = push(application, table, None, "--delete", f"refs/heads/{branch}") if there.stdout.strip() else None   # already gone is gone
        return "" if gone is None or gone.returncode == 0 else "its branch could not be removed from the remote"
    token, repo = token_of(home, config), config["repo"]
    found = pulls(table, token, repo, branch) if token != "" else None
    if found is None:
        return "the code host could not be reached, so its pull request is still open there"
    for one in found:
        if one.get("state") == "open" and ask(table, token, "PATCH", f"/repos/{repo}/pulls/{int(one['number'])}", {"state": "closed"})[0] != 200:
            return "its pull request could not be closed at the code host"
    status = ask(table, token, "DELETE", f"/repos/{repo}/git/refs/heads/{urllib.parse.quote(branch)}")[0]
    return "" if status in (204, 404, 422) else "its branch could not be removed at the code host"
