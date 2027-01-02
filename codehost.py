# SPDX-License-Identifier: AGPL-3.0-only
"""The code host: where a proposed pull request is opened for the authority. See docs/DESIGN.md, section 8.

An application names its code host in `[code_host]`, and the owner allows it on this computer with
`[applications.<name>] proposals = "open"`. Nyx pushes one branch of its own naming and opens one pull request.
It never approves, and never merges or closes another's work; one of its own it merges only on a yes, by `merging`. It pushes nothing where the main branch can be changed
without a review, unless the owner has said on this computer that they accept that. Two connectors: `github`, and
`git`, a plain remote with no code host at all, where the proposal is a branch the authority pulls. `github` signs
in with a token kept as a key when `secret` names one, or with one a GitHub App makes for the repository when `app` names it; without it, with this computer's own GitHub sign-in, through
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
LONGEST_ASKED = 20_000   # characters of one review that are kept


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
        if "app" in table and (type(table["app"]) is not int or table["app"] <= 0 or "secret" not in table):
            found.append("code_host.app is the number of a GitHub App installed on the repository, and secret then names the key that holds the App's private key")
        if not REPO.fullmatch(config["repo"]):
            found.append("with code_host.connector github, repo is written owner/name")
    elif set(table) - {"connector"}:
        found.append("with code_host.connector git, no other setting applies: the branch is pushed to the checkout's own remote")
    return found


def addresses_problems(grant):
    """What is wrong with the addresses the owner gives for one application's code host, in host.toml."""
    return [f"{name} must be an https address, with no sign-in in it" for name in ("web", "api")   # a sign-in is never sent in the clear, except to this computer itself
            if name in grant and not (isinstance(grant[name], str) and (grant[name].startswith(("https://", "file://")) or engines.is_local(grant[name])) and not nyx.signs_in(grant[name]))]


def table_of(home, config):
    """An application's code host, with the addresses to use. The application says which kind; where it is, is the owner's
    to say, so that no application can point the question about the review rule, or the sign-in, somewhere else."""
    grant = (home.host() or {}).get("applications", {}).get(config["name"], {})
    return config["code_host"] | {name: grant[name] for name in ("web", "api") if name in grant}


def lacking(home, application, host):
    """What is missing before anything can be opened for this application now: (one word for it, why in words). The word
    is code_host, proposals, key, remote or program, and "" when nothing is missing."""
    return nyx.once(home, ("lacking", application.config["name"]), lambda: missing(home, application, host))


def missing(home, application, host):
    config = application.config
    app, table = config["name"], config.get("code_host")
    if table is None:
        return "code_host", "the application names no code host, so the proposal stays a branch of the checkout"
    if (host or {}).get("applications", {}).get(app, {}).get("proposals") != "open":
        return "proposals", f"the owner hasn't let Nyx push this application's proposals from this computer: [applications.{app}] proposals = \"open\" in host.toml"
    if "secret" in table and keys.get(home, app, table["secret"]) is None:
        lack = keys.withheld(home, app, table["secret"])
        return "key", f"the key {table['secret']!r} is not kept on this computer: nyx key set {app} {table['secret']}" if lack == "not kept" else keys.told(app, table["secret"], lack)
    if table["connector"] == "git" and "origin" not in run_git(application.path, "remote").stdout.split():
        return "remote", "the checkout has no remote to push to"
    if table["connector"] == "github" and "secret" not in table and shutil.which("gh") is None:
        return "program", "gh, the code host's own program, is not installed, and no key is named to sign in with"
    return "", ""


def not_ready(home, application, host):
    """Why nothing can be opened for this application now; "" when it can."""
    return lacking(home, application, host)[1]


def token_of(home, config):
    """The key the application names for its code host; None when it names none, and this computer's own sign-in is used.
    Where the table names a GitHub App, the key is the App's private key, and what is used is a token made with it:
    for this one repository, for an hour, to push branches and to write issues and pull requests, and nothing else."""
    table = config["code_host"]
    if "secret" not in table:
        return None
    key = keys.get(home, config["name"], table["secret"]) or ""
    return minted(table_of(home, config), config, key) if key and "app" in table else key


MINTED = {}   # (repository, App) -> (token, when it was made): kept for this program's time only, and written nowhere
UNMADE = {}   # (repository, App) -> why the last try made none
LARGEST_KEY = 16_000   # bytes of a private key; one much longer is no key


def app_name(config): return config["name"]
TOKEN_FOR = 45 * 60   # seconds a made token is used for; the code host lets it stand for an hour


def signed(app, pem):
    """What an App says who it is with: a statement good for a few minutes, signed with its private key by openssl,
    which is handed the key through a pipe and never as a file or an argument. "" when it can't be signed."""
    part = lambda data: base64.urlsafe_b64encode(data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode()).rstrip(b"=")
    now = int(time.time())
    body = part({"alg": "RS256", "typ": "JWT"}) + b"." + part({"iat": now - 60, "exp": now + 540, "iss": str(app)})
    if not 0 < len(pem.encode()) <= LARGEST_KEY:   # and more than a pipe holds would wait for a reader that is not there yet
        return ""
    read, write = os.pipe()
    try:
        try:
            os.write(write, pem.encode())
        finally:
            os.close(write)
        done = subprocess.run(["openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{read}"], input=body, capture_output=True, pass_fds=(read,), timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    finally:
        os.close(read)
    return (body + b"." + part(done.stdout)).decode() if done.returncode == 0 and done.stdout else ""


def minted(table, config, pem):
    """A token for this application's one repository, made by its GitHub App; "" when the code host made none."""
    repo, known = config["repo"], MINTED.get((config["repo"], table["app"]))
    if known and time.time() - known[1] < TOKEN_FOR:
        return known[0]
    said = signed(table["app"], pem)
    status, where = ask(table, said, "GET", f"/repos/{repo}/installation") if said else (0, None)
    if status != 200 or not isinstance(where, dict) or type(where.get("id")) is not int:
        UNMADE[(repo, table["app"])] = ("the key kept for it is no private key openssl can sign with" if not said else f"the App is not installed on {repo}, or its number is another's" if status in (401, 404)
                                        else f"the code host answered {status or 'nothing'}")
        return ""
    status, made = ask(table, said, "POST", f"/app/installations/{where['id']}/access_tokens",
                       {"repositories": [repo.split("/", 1)[1]], "permissions": {"contents": "write", "pull_requests": "write", "issues": "write", "metadata": "read"}})
    if status != 201 or not isinstance(made, dict) or not isinstance(made.get("token"), str) or not made["token"]:
        UNMADE[(repo, table["app"])] = f"the code host answered {status or 'nothing'}: the App may lack the right to write contents, issues or pull requests there"
        return ""
    MINTED[(repo, table["app"])] = (made["token"], time.time())
    return made["token"]


def tip(application, branch):
    found = run_git(application.path, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    return found.stdout.strip() if found.returncode == 0 else ""


def run_git(path, *args, env=None):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, errors="replace", timeout=300, stdin=subprocess.DEVNULL,
                          env={**os.environ, **engines.near(), "GIT_TERMINAL_PROMPT": "0", **(env or {})})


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
        with engines.WITHIN.open(request, timeout=WAIT) as response:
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


def unsigned(home, config, token):
    """Why there is nothing to sign in to the code host with; "" when there is."""
    table = config["code_host"]
    if token != "":
        return ""
    lack = keys.lacking(home, app_name(config), table["secret"])
    if not lack and "app" in table and (config["repo"], table["app"]) in UNMADE:
        return f"the App's token could not be made: {UNMADE[config['repo'], table['app']]}"
    if lack == "not kept":
        return f"the key {table['secret']!r} is not kept on this computer"
    return keys.told(app_name(config), table["secret"], lack)   # one that can be read by now could not be when it was asked for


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


def pulls(table, token, repo, branch, into=""):
    """The pull requests for one of Nyx's branches, or None when the code host can't be read. With `into`, those alone that go into that branch."""
    owner = repo.split("/")[0]
    status, found = ask(table, token, "GET", f"/repos/{repo}/pulls?state=all&head={urllib.parse.quote(f'{owner}:{branch}', safe='')}" + (f"&base={urllib.parse.quote(into, safe='')}" if into else ""))
    return found if status == 200 and isinstance(found, list) else None


def its_own(found, item):
    """Those of the pull requests for a branch that can be this item's: a branch's name comes again when the same input does.
    One whose head is the item's own commit, or that holds the mark Nyx wrote into it, is the item's whatever its time: the
    code host's clock and this computer's may differ. Of any other, one made before the item is an earlier change's."""
    made = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(item["made"] - 60))
    commit, mark = item["content"].get("commit"), f"<!-- nyx:{item['id']} -->"
    head = lambda one: one["head"].get("sha") if isinstance(one.get("head"), dict) else None
    return [one for one in found if commit and head(one) == commit or mark in str(one.get("body")) or str(one.get("created_at") or "9") >= made]


def one_of(found):
    """Which of several pull requests for one branch tells how its proposal stands, and how: a merged one first, then an open one, then the newest."""
    one = next((one for one in found if one.get("merged_at")), None) or next((one for one in found if one.get("state") == "open"), found[0])
    return one, "merged" if one.get("merged_at") else "open" if one.get("state") == "open" else "closed"


def find(home, application, item):
    """Was this proposal opened before, by Nyx or by a person? Its result, state.ABSENT when it certainly was not, None
    when it can't be told. A pull request's result also says how it `stands`: "merged", "open" or "closed". Of several
    for one branch a merged one counts first, then an open one, then the newest."""
    config, branch = application.config, item["content"].get("branch", "")
    table = table_of(home, config)
    if table["connector"] == "git":
        try:
            there = run_git(application.path, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
        except (OSError, subprocess.TimeoutExpired):
            return None
        return None if there.returncode else {"ref": f"{branch} at the checkout's remote", "stands": "open"} if there.stdout.strip() else state.ABSENT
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
    found = pulls(table, token_of(home, config), config["repo"], branch, main_branch(application))   # merged into another branch, it is not in the main one
    if found is None:
        return None
    found = its_own(found, item)
    if not found:
        return state.ABSENT
    one, stands = one_of(found)
    return {"ref": one["html_url"], "stands": stands}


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
    title, body = (placeless(home, application, text) for text in (title, body))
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
    body = placeless(home, application, f"{text}\n\n<!-- nyx:{id} -->")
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


def unruled(home, application, host, table, token):
    """Why nothing may be pushed for want of a review rule at the code host; "" when something may.
    What signs Nyx in can push, so the line against merging unreviewed is the code host's own rule. Without it nothing
    is pushed, unless the owner has written on this computer that they accept a main branch with no such rule. A plain
    remote can't be asked, so it always needs the owner's word."""
    app = application.config["name"]
    if (host or {}).get("applications", {}).get(app, {}).get("review_rule") == "waived":
        return ""
    required = None if table["connector"] == "git" else reviewed(table, token, application.config["repo"], main_branch(application))
    return "" if required else (f"the code host {'does not require' if required is False else 'did not say whether it requires'} a review, binding this sign-in too, before a change reaches "
                                f"{main_branch(application)}; the owner can accept that with [applications.{app}] review_rule = \"waived\" in host.toml")


def open(home, application, item, host=None, beside=()):
    """Push the proposal's branch and open its pull request; each line of `beside` is a paragraph of its own in its text.
    Returns {"ref": where it is}. Raises NotReady when it is certain that nothing is left opened; any other error means it can't be told."""
    config, content = application.config, item["content"]
    table, branch = table_of(home, config), content["branch"]
    if not guard.BRANCH.fullmatch(branch):
        raise NotReady("the branch is not one of Nyx's own")
    token, repo = token_of(home, config), config["repo"]
    if token == "":
        raise NotReady(unsigned(home, config, token))
    why = unruled(home, application, host, table, token)
    if why:
        raise NotReady(why)
    commit = content.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit) or tip(application, branch) != commit:
        raise NotReady("the branch no longer holds the change this item describes")   # what is pushed is what was shown, or nothing
    pushed = push(application, table, token, f"{commit}:refs/heads/{branch}")
    if pushed.returncode:
        raise NotReady(f"the branch could not be pushed: {pushed.stderr.replace(token or 'no key in use', '…').strip()[-200:]}")
    if table["connector"] == "git":
        return {"ref": f"{branch} at the checkout's remote"}
    others = "".join(f"\n\n{line}" for line in beside)
    who = "It is merged once its owner, or the chief they named, says yes to exactly this." if merges(application, home.host()) else "Nyx does not merge: review and merge are the authority's."
    body = (f"{told_outside(home, application, content)}\n\nThe application's tests on this change: {content.get('tests', 'not run')}{built_on(content)}{others}\n\n"
            f"Proposed by Nyx (job `{item['job']}`); the change was written by a coding engine. {who}\n\n<!-- nyx:{item['id']} -->")
    status, made = ask(table, token, "POST", f"/repos/{repo}/pulls", {"title": placeless(home, application, content.get("title", branch))[:200], "head": branch, "base": main_branch(application), "body": body})
    if status == 201 and isinstance(made, dict) and isinstance(made.get("html_url"), str):
        return {"ref": made["html_url"]}
    if 400 <= status < 500:
        there = pulls(table, token, repo, branch)
        own = [one for one in there or [] if one.get("state") == "open"] or its_own(there or [], item)   # an open one holds what was just pushed; an earlier change's closed one is never recorded as this item's
        if own:   # it is there already: the one Nyx opened before
            return {"ref": own[0]["html_url"]}
        if there is not None and push(application, table, token, "--delete", f"refs/heads/{branch}").returncode == 0:   # refused, and the branch is taken back
            raise NotReady(f"the code host refused the pull request ({status}): {str((made or {}).get('message', ''))[:200]}")
    raise RuntimeError("the code host gave no clear answer")


def revise(home, application, item, host):
    """Push one further commit, the item's, to the branch of its open pull request; never forced, so a branch that holds
    anything else is left as it is. Raises NotReady when it is certain that nothing was pushed; any other error means it can't be told."""
    why = not_ready(home, application, host)
    if why:
        raise NotReady(why)
    config, content = application.config, item["content"]
    table, branch, commit, repo = table_of(home, config), content.get("branch"), content.get("commit"), config["repo"]
    number = str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1]
    if table["connector"] != "github" or not number.isdigit():
        raise NotReady("only a pull request at a code host is revised")
    if not isinstance(branch, str) or not guard.BRANCH.fullmatch(branch):
        raise NotReady("the branch is not one of Nyx's own")
    token = token_of(home, config)
    why = unsigned(home, config, token) or unruled(home, application, host, table, token)
    if why:
        raise NotReady(why)
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit) or tip(application, branch) != commit:
        raise NotReady("the branch no longer holds the change this item describes")
    pushed = push(application, table, token, f"{commit}:refs/heads/{branch}")
    if pushed.returncode == 0:
        return
    status, pull = ask(table, token, "GET", f"/repos/{repo}/pulls/{number}")   # it may have arrived though git says otherwise
    head = pull["head"].get("sha") if status == 200 and isinstance(pull, dict) and isinstance(pull.get("head"), dict) else None
    if not isinstance(head, str):
        raise RuntimeError("the code host gave no clear answer")
    if head != commit:
        raise NotReady(f"the branch could not be pushed: {pushed.stderr.replace(token or 'no key in use', '…').strip()[-200:]}")


def built_on(content):
    """The commit the tests were run on and the main branch's commit the change was built on, as a paragraph that follows
    what the tests said; "" where neither is known."""
    tested, base = content.get("tested"), content.get("base")
    said = [*([f"The tests were run on commit {tested[:12]}."] if tested else []), *([f"The change was built on commit {base[:12]} of the main branch."] if base else [])]
    return "\n\n" + " ".join(said) if said else ""


def placeless(home, application, text):
    """A text without where things are on this computer, which is no one else's business: the application's folder by its
    name alone, the one its settings are kept in as <settings>, Nyx's own two as <nyx>, the home folder as ~. Each as it is written, and as it is where it is reached through a link."""
    named = {application.path: pathlib.Path(application.path).name, home.data: "<nyx>", home.config: "<nyx>", pathlib.Path.home(): "~", **({application.kept: "<settings>"} if application.kept else {})}
    places = {str(place): name for path, name in named.items() for place in (pathlib.Path(path), pathlib.Path(path).resolve()) if len(place.parts) > 1}
    for place in sorted(places, key=len, reverse=True):   # the innermost first: one can lie in another
        short = place.count("/") == 1   # such as /app: it can be a part of any path, so only where it stands by itself; any other wherever it stands
        text = re.sub(rf"(?<![\w.~-]){re.escape(place)}(?![\w-])" if short else re.escape(place), lambda found: places[place], text)
    return text


def told_outside(home, application, content):
    """What is said of a change, as it may stand at a code host, where others read it: without where things are on this
    computer, and only up to the paragraph that holds what looks like a key: what stands before it, Nyx's own words first, stays."""
    text = placeless(home, application, str(content.get("summary", "")).strip())
    held = min(((found.start(), what) for what, pattern in nyx.SECRETS.items() if (found := pattern.search(text))), default=None)
    if held is None:
        return text
    return f"{text[:text.rfind(chr(10) * 2, 0, held[0]) + 1].strip()}\n\nThe rest of what the engine said is left out: it holds what looks like {held[1]}.".strip()


def comment(home, application, item):
    """Say under an open pull request what its newest commit, a revision, changed and what its tests said: the words above it are of the first one, and may hold a person's own. Once: where one is there already, its answer was lost. Returns whether it is said."""
    config, content, number = application.config, item["content"], str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1]
    table, token, path, mark = table_of(home, config), token_of(home, config), f"/repos/{config['repo']}/issues/{number}/comments", f"<!-- nyx:{item['id']}:{content['commit']} -->"
    status, there = pages(table, token, path)
    if status != 200:
        return False
    text = f"Revised as asked, in {content['commit'][:12]}.\n\n{told_outside(home, application, content)}\n\nThe application's tests on the whole change as it is now: {content.get('tests', 'not run')}{built_on(content)}\n\n{mark}"
    return any(isinstance(one, dict) and mark in str(one.get("body")) for one in there) or ask(table, token, "POST", path, {"body": text})[0] == 201


def moved(application, branch, old, new):
    """Bring a local branch of Nyx's from one commit to another, or make it anew where it is gone. "" when it holds the new
    one, now or already; None when it holds anything else and is left as it is; otherwise why it can't be told or moved now."""
    if not isinstance(branch, str) or not guard.BRANCH.fullmatch(branch):
        return None
    ref = f"refs/heads/{branch}"
    try:
        found, trees = run_git(application.path, "rev-parse", "--verify", "--quiet", ref), run_git(application.path, "worktree", "list", "--porcelain")
        if found.returncode not in (0, 1) or trees.returncode:
            return "git could not read its branch"
        at = found.stdout.strip()
        if at == new:
            return ""
        if at not in ("", old):
            return None
        if any(f"branch {ref}" in (tree := one.splitlines()) and not any(line.startswith("prunable") for line in tree) for one in trees.stdout.split("\n\n")):   # moved under a person's working folder, their files would show its work undone
            return "its branch is checked out in a working folder: go to another branch there"
        return "" if run_git(application.path, "update-ref", ref, new, at or "0" * len(new)).returncode == 0 else "git could not move its branch"
    except (OSError, subprocess.TimeoutExpired):
        return "git gave no answer"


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
    found = pulls(table, token_of(home, config), config["repo"], item["content"]["branch"], main_branch(application))
    if found is None:
        return None
    found = its_own(found, item)
    if not found:   # opened, and since then turned to another branch by a person: what became of it there tells
        found = its_own(pulls(table, token_of(home, config), config["repo"], item["content"]["branch"]) or [], item)
    return one_of(found)[1] if found else None


def merge_commit(home, application, item):
    """Under which commit the code host says this pull request reached its branch: that commit, "" when it names none, or
    None when it can't be told now. It is only a pointer to a commit: every number is read with git."""
    config = application.config
    table = table_of(home, config) if "code_host" in config else None
    number = str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1]
    if not table or table["connector"] != "github" or not number.isdigit():
        return ""
    token = token_of(home, config)
    if token == "":
        return None
    status, pull = ask(table, token, "GET", f"/repos/{config['repo']}/pulls/{number}")
    if status != 200 or not isinstance(pull, dict):
        return None
    commit = pull.get("merge_commit_sha")
    return commit if pull.get("merged") is True and isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40,64}", commit) else ""


GOOD, BROKEN = ("success", "neutral", "skipped"), ("failure",)   # how a check at the code host ends: every other way says nothing of the change
FRESH = 300   # seconds in which a pull request with no check yet may still be given one


def merges(application, host):
    """Can one of Nyx's own pull requests be merged from here, on a yes? Only where the owner lets Nyx push and accepts a main branch that requires no review."""
    config, grant = application.config, (host or {}).get("applications", {}).get(application.config["name"], {})
    return config.get("code_host", {}).get("connector") == "github" and grant.get("proposals") == "open" and grant.get("review_rule") == "waived"


def checks(table, token, repo, commit):
    """How the code host's own checks of one commit stand: a list of (its whole name, "good", "broken", "running" or how else it ended), one for each check, since two can have the same name, or None when it can't be told."""
    status, runs = ask(table, token, "GET", f"/repos/{repo}/commits/{commit}/check-runs?per_page=100")
    second, told = ask(table, token, "GET", f"/repos/{repo}/commits/{commit}/status?per_page=100")
    if status != 200 or second != 200 or not isinstance(runs, dict) or not isinstance(told, dict):
        return None
    ran, said = runs.get("check_runs"), told.get("statuses")
    if not isinstance(ran, list) or not isinstance(said, list) or runs.get("total_count") != len(ran) or told.get("total_count", len(said)) != len(said) or not all(isinstance(one, dict) for one in (*ran, *said)):
        return None
    ended = lambda how: "good" if how in GOOD else "broken" if how in BROKEN else str(how)
    return [*((str(one.get("name")), ended(one.get("conclusion")) if one.get("status") == "completed" else "running") for one in ran),
            *((str(one.get("context")), "running" if one.get("state") == "pending" else ended(one.get("state"))) for one in said)]


MOVED = "its branch at the code host holds another commit than the one that was shown"   # someone's work is there that Nyx did not make: nothing removes it


def mergeable(home, application, item, without=""):
    """Can this pull request be merged now, exactly as it was shown? Asked of the code host: ("yes", which one it is), ("wait", why) where that can still
    change by itself, ("back", why) where the change itself is at fault, ("unrun", why) where checks never ran to an end, ("no", why) where a person has to look.
    `without` is such a why that the owner was shown and merges in spite of: those very checks count for nothing then, and no other."""
    config, commit = application.config, item["content"].get("commit")
    if not merges(application, home.host()):
        return "no", "Nyx may not merge at this code host"
    table, number, token = table_of(home, config), str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1], token_of(home, config)
    if token == "":
        return "wait", unsigned(home, config, token)
    if not number.isdigit() or not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        return "no", "which pull request it is can't be told"
    status, pull = ask(table, token, "GET", f"/repos/{config['repo']}/pulls/{number}")
    if status != 200 or not isinstance(pull, dict) or not isinstance(pull.get("head"), dict) or not isinstance(pull.get("base"), dict):
        return "wait", "the code host can't be asked now"
    if pull.get("state") != "open":
        return "wait", "it is no longer open at the code host"   # what became of it is read by `run.carry`
    if f"<!-- nyx:{item['id']} -->" not in str(pull.get("body")):
        return "no", "a person opened this pull request, so it is theirs to merge"
    if pull["head"].get("sha") != commit:
        return "no", MOVED
    if pull["base"].get("ref") != main_branch(application):
        return "no", f"it goes into another branch than {main_branch(application)}"
    if pull.get("draft"):
        return "no", "it is marked as a draft at the code host"
    if pull.get("mergeable") is False:
        return "back", f"it conflicts with what is in {main_branch(application)} now"
    if pull.get("mergeable") is not True:   # before its checks: one that conflicts is built again, however they end
        return "wait", "the code host has not said yet whether it can be merged"
    found = checks(table, token, config["repo"], commit)
    if found is None:
        return "wait", "how its checks at the code host stand can't be read now"
    whole = lambda name: json.dumps(name, ensure_ascii=False) if "," in name or '"' in name else name   # one name with a comma never reads as two: a yes without the one would cover the others
    of = lambda *how: ", ".join(sorted(map(whole, (name for name, stands in found if stands in how))))
    if of("broken"):
        return "back", f"its checks at the code host failed: {of('broken')}"
    if of("running"):
        return "wait", f"its checks at the code host still run: {of('running')}"
    if any(stands != "good" for _, stands in found):
        unrun = f"some of its checks at the code host did not run to an end: {of(*({stands for _, stands in found} - {'good'}))}"
        if pull.get("mergeable_state") == "blocked":   # not the owner's to pass over: the code host itself would refuse
            return "no", f"the code host does not let it be merged now, and {unrun}"
        if unrun != without:
            return "unrun", unrun
    if not found and time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - FRESH)) < str(pull.get("created_at") or ""):
        return "wait", "its checks at the code host may not have begun yet"
    return ("no", "the code host asks for more than Nyx can give before it is merged, such as a review") if pull.get("mergeable_state") == "blocked" else ("yes", number)


def merge(home, application, item, without=""):
    """Merge one of Nyx's own pull requests, exactly the commit that was shown: the code host itself refuses any other. Returns "" once it is merged. Raises
    NotReady when it is certain that nothing was merged; any other error means it can't be told. Whoever calls it has a yes; `merging.carried` alone does."""
    word, said = mergeable(home, application, item, without)
    if word != "yes":
        raise NotReady(said)
    config = application.config
    table, token, path = table_of(home, config), token_of(home, config), f"/repos/{config['repo']}/pulls/{said}"
    status, repo = ask(table, token, "GET", f"/repos/{config['repo']}")
    ways = [way for way, name in (("merge", "allow_merge_commit"), ("squash", "allow_squash_merge"), ("rebase", "allow_rebase_merge")) if status == 200 and isinstance(repo, dict) and repo.get(name, way == "merge")]
    if not ways:
        raise NotReady("which way of merging the repository allows can't be read")
    status, done = ask(table, token, "PUT", f"{path}/merge", {"sha": item["content"]["commit"], "merge_method": ways[0]})
    if status == 200 and isinstance(done, dict) and done.get("merged") is True:
        return ""
    second, pull = ask(table, token, "GET", path)   # its answer may have been lost
    if second == 200 and isinstance(pull, dict) and pull.get("merged") is True:
        return ""
    if 400 <= status < 500:
        raise NotReady(f"the code host refused to merge it ({status}): {str((done or {}).get('message', '') if isinstance(done, dict) else '')[:200]}")
    raise RuntimeError("the code host gave no clear answer")


def pages(table, token, path):
    """All there are of these at the code host, (200, a list), or the status of the answer that was none; more than is read is told as 0."""
    there = []
    for page in range(1, 11):
        status, found = ask(table, token, "GET", f"{path}?per_page=100&page={page}")
        if status != 200 or not isinstance(found, list):
            return status if status != 200 else 0, None
        there += found
        if len(found) < 100:
            return 200, there
    return 0, None


def review(home, application, item, host):
    """What the authority asks for on the newest commit of an open pull request, read at the code host: {"head": that
    commit, "asked": [{"by": login, "text": words, "ids": those of their reviews, with a ? where its remarks could not be read}]}, with nothing in `asked` when nobody asks for changes. None when
    nothing is read or it can't be told. Only a review by someone the application names counts, never one by the account
    the pull request was opened with; comments beside the reviews are never read."""
    config = application.config
    table = table_of(home, config) if "code_host" in config else None
    if not table or table["connector"] != "github" or (host or {}).get("applications", {}).get(config["name"], {}).get("review_rule") == "waived":
        return None
    number = str(item.get("ref") or "").rstrip("/").rsplit("/", 1)[-1]
    token = token_of(home, config) if number.isdigit() else ""
    if token == "":
        return None
    path = f"/repos/{config['repo']}/pulls/{number}"
    status, pull = ask(table, token, "GET", path)
    if status != 200 or not isinstance(pull, dict) or pull.get("state") != "open" or f"<!-- nyx:{item['id']} -->" not in str(pull.get("body")):   # one a person opened is theirs
        return None
    head = pull["head"].get("sha") if isinstance(pull.get("head"), dict) else None
    if not isinstance(head, str):
        return None
    status, reviews = pages(table, token, f"{path}/reviews")
    if status != 200:
        return None
    login = lambda one: one["user"]["login"] if isinstance(one, dict) and isinstance(one.get("user"), dict) and isinstance(one["user"].get("login"), str) else ""
    named = {name.casefold() for name in config["authority"]["people"] + config["authority"].get("reviewers", [])} - {login(pull).casefold(), ""}
    stand = {}   # by who asked: every request of theirs that they have not answered with an approval; one that was dismissed is none any more
    for one in reviews:
        who = login(one).casefold()
        if who in named and one.get("state") == "APPROVED":
            stand.pop(who, None)
        elif who in named and one.get("state") == "CHANGES_REQUESTED" and one.get("commit_id") == head:
            stand.setdefault(who, []).append(one)
    if not stand:
        return {"head": head, "asked": []}
    status, remarks = pages(table, token, f"{path}/comments")   # the remarks on lines of all the reviews: only asked for so does the code host tell the line of each
    if status not in (200, 404):
        return None
    def line(each):
        at = each.get("line") if each.get("line") is not None else each.get("original_line")
        return f"{each.get('path')}{'' if at is None else f', line {at}'}: {each.get('body') or ''}"
    asked = []
    for mine in stand.values():
        texts = []
        for one in mine:
            parts = [str(one["body"])] if one.get("body") else []
            parts += ["(its remarks on single lines could not be read)"] if remarks is None else [line(each) for each in remarks if isinstance(each, dict) and each.get("pull_request_review_id") == one.get("id")]
            text = "\n".join(parts)
            texts.append(text if len(text) <= LONGEST_ASKED else text[:LONGEST_ASKED] + "\n(cut here: the review is longer)")   # each by itself, so none pushes out another
        asked.append({"by": login(mine[-1]), "text": "\n".join(texts), "ids": [one.get("id") if remarks is not None else f"{one.get('id')}?" for one in mine]})
    return {"head": head, "asked": asked}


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
