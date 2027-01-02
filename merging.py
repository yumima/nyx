# SPDX-License-Identifier: AGPL-3.0-only
"""A merge, carried out for the owner: one change they were shown goes into the main branch, here, or at the code host where its pull request is.

Nothing here decides anything. Two things lead here, which `tests/test_merging.py` holds: `service.merge`, for a person's press,
and `service.by_chief`, for the yes of the chief the owner named. The change goes in as one commit under the owner's
own git identity, made in a copy, so that no file of theirs is touched before all of it held; the project's own checks of a
commit are run on it; and a push is never forced. What can't be done so is refused with its reason, or left to the owner's terminal. At a code host the host itself merges it, and only the very
commit that was shown, once its own checks passed (`codehost.merge`).
"""
import os
import pathlib
import re
import shlex
import subprocess

import codehost
import connectors
import guard
import nyx
import run
import seal

CHECKS = ("pre-commit", "commit-msg")   # the hooks that are run here, as git runs them
OTHERS = ("pre-merge-commit", "prepare-commit-msg", "pre-push", "reference-transaction")   # hooks that would have a say in a merge or a push made by hand, and are not run here
LONGEST_CHECK = 300   # seconds one of them may take
BARE = ("-c", f"core.hooksPath={os.devnull}")   # git itself starts no hook: what runs is run below, where it can be kept in


class Refused(Exception):
    """Why nothing was merged, in a sentence for the owner."""


class Apart(Refused):
    """The main branch changed files of this change since it was last tested with it. That is found out, and no reason to ask anyone."""


class Untold(Exception):
    """It was pushed, and whether it arrived can't be told."""


def git(path, *args):
    try:
        return codehost.run_git(path, *BARE, *args)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, 124, "", f"git gave no answer ({type(error).__name__})")


def told(path, *args):
    """What git says, or "" where it fails."""
    found = git(path, *args)
    return found.stdout.strip() if found.returncode == 0 else ""


def why(found):
    """The line with which git says why it failed, without an address, which can carry a name and a password."""
    lines = [line.strip() for line in found.stderr.splitlines() if line.strip()]
    line = next((line for line in lines if re.match(r"(error|fatal|! \[)|.*\[(remote )?rejected\]", line)), lines[-1] if lines else "it gave no reason")
    return re.sub(r"\S+://\S+", "the remote", line)[:200]


def settings(home, application):
    """The checkout's own git settings that a merge goes by, each by its name in small letters: read in one go, and once for a page that is being drawn."""
    def read():
        listed = subprocess.run(["git", "-C", str(application.path), "config", "--null", "--get-regexp", r"^(core\.hookspath|commit\.gpgsign|user\.(name|email))$"], capture_output=True, text=True).stdout
        return {name: value for name, _, value in (one.partition("\n") for one in listed.split("\0") if one)}   # of one that is set twice the last holds, as git has it
    return nyx.once(home, ("merge settings", str(application.path)), read)


def hooks(home, application):
    """(the folder of the checkout's hooks, the names of those that are there and may run)."""
    named, own = settings(home, application).get("core.hookspath"), application.path / ".git"
    if named:
        folder = application.path / pathlib.Path(named).expanduser()
    else:   # a checkout whose `.git` is a file has its history elsewhere, and git says where
        folder = own / "hooks" if own.is_dir() else pathlib.Path(subprocess.run(["git", "-C", str(application.path), "rev-parse", "--path-format=absolute", "--git-path", "hooks"], capture_output=True, text=True).stdout.strip() or os.devnull)
    return folder, [name for name in (*CHECKS, *OTHERS) if os.access(folder / name, os.X_OK)]


def by_terminal(home, application, item):
    """Why this change is merged in a terminal and by no button, or "" where the button can do it."""
    content, path = item["content"], application.path
    if "code_host" in application.config:
        return "it is merged at its code host"
    if not re.fullmatch(r"[0-9a-f]{40,64}", str(content.get("commit") or "")) or not isinstance(content.get("branch"), str) or not guard.BRANCH.fullmatch(content["branch"]):
        return "which commit was made for it is not known"
    folder, there = hooks(home, application)
    if others := [name for name in there if name in OTHERS]:
        return f"the project has a git hook that Nyx does not run: {others[0]}"
    if there and (home.host() or {}).get("applications", {}).get(application.config["name"], {}).get("tests") not in ("open", "sealed"):
        return "the project checks its commits with a program, and host.toml does not let its programs run"
    if there and folder.is_relative_to(path):   # what is run would be of the change's own making
        inside = str(folder.relative_to(path))
        if any(one == inside or one.startswith(inside + "/") for one in guard.changed_paths(path, application.ref, content["commit"])):
            return "it changes the project's own git hooks"
    of = settings(home, application)
    if of.get("commit.gpgsign", "false").lower() not in ("false", "no", "off", "0"):
        return "your commits are signed, and only you can sign"
    return "" if of.get("user.name") and of.get("user.email") else "git does not know your name and address here: set user.name and user.email"


def message(item, chief=False, makers=()):
    """The words of the commit: what the change is called, without the job's name before it, and which engines made it."""
    title = " ".join(str(item["content"].get("title") or "A change").split()).removeprefix(f"{item['job']}: ")[:200]
    return f"{title}\n\nMade by an agent of Nyx, reviewed and merged by {'the chief, a stronger agent, which its owner lets decide' if chief else 'a person'}.\n" + (f"\n{by}\n" if (by := run.signed(makers)) else "")


def makers_of(home, item):
    """The engines whose work is in this change, from Nyx's own record."""
    st = home.state()
    try:
        return st.makers_of(item["id"])
    finally:
        st.db.close()


def checked(home, application, folder, words):
    """Run the project's own checks of a commit on what is about to become one, in a room where its tests run in one."""
    _, there = hooks(home, application)
    who = {f"GIT_{one}_{part}": settings(home, application)[f"user.{part.lower()}"] for one in ("AUTHOR", "COMMITTER") for part in ("NAME", "EMAIL")}
    named = " ".join(f"{name}={shlex.quote(value)}" for name, value in who.items())
    room = run.roomed(home.host(), application)
    for name in (one for one in CHECKS if one in there):
        command = f"{named} git hook run {name}" + (f" -- {shlex.quote(str(words))}" if name == "commit-msg" else "")
        try:
            code, output = run.shell(command, folder, LONGEST_CHECK, run.kept(home, application), None if room is None else [*room, str(words)])
        except (seal.Missing, connectors.NotReady) as error:
            raise Refused(f"the project's check of a commit, {name}, can't run: {error}") from None
        if code != 0:
            raise Refused(f"the project's own check of a commit, {name}, " + ("did not finish" if code is None else f"refused it: {run.last_words(output)}"))


def folder_of(application, branch):
    """The working folder that has this branch checked out, or None."""
    for one in told(application.path, "worktree", "list", "--porcelain").split("\n\n"):
        lines = one.splitlines()
        if f"branch refs/heads/{branch}" in lines and not any(line.startswith("prunable") for line in lines):
            return lines[0].removeprefix("worktree ")
    return None


def brought(application, main, old, new):
    """Bring the computer's own main branch to the new commit, with the files of the folder it is checked out in. Returns
    why it could not be, or "". Git itself refuses where a file that was changed there and not committed is in the way."""
    folder = folder_of(application, main)
    found = git(folder, "merge", "--quiet", "--ff-only", new) if folder else git(application.path, "update-ref", f"refs/heads/{main}", new, old)
    return "" if found.returncode == 0 else why(found)


def at_host(home, application, item):
    """Is this a pull request that the code host merges on a yes given here?"""
    return bool(item["ref"]) and codehost.merges(application, home.host()) and not codehost.not_ready(home, application, home.host())


def meets(application, item, base, tested):
    """Did something reach the main branch since `tested`, the commit of it that this change was last tested with, that touches a file of this change? Where it can't be told, it did."""
    if tested == base:
        return False
    if not (isinstance(tested, str) and re.fullmatch(r"[0-9a-f]{40,64}", tested)):
        return True
    try:
        since = guard.changed_paths(application.path, tested, base)
        ours = guard.changed_paths(application.path, base, item["content"]["commit"])
    except subprocess.CalledProcessError:   # git can't compare them, as after the main branch's history was rewritten
        return True
    return bool(set(since) & set(ours))


def apart(application, item, base, main, tested):
    """Refuse, for a chief, where something reached the main branch since the tests that touches a file of this change."""
    if meets(application, item, base, tested or item["content"].get("base")):
        raise Apart(f"{main} changed the same files since this was tested, and the two were not tested together")


def moved(application, item):
    """Does the branch in the project's folder hold another commit than the one that was shown? Someone's work is there then, that Nyx did not make."""
    return codehost.tip(application, str(item["content"].get("branch"))) not in ("", item["content"].get("commit"))


def newest(application):
    """The commit its main branch is at, as last fetched, or ""."""
    return told(application.path, "rev-parse", "--verify", "--quiet", application.ref)


def clash(application, item):
    """Why this change can't go into the main branch as both are now, or "". Only a conflict that git names is one."""
    found = git(application.path, "merge-tree", "--write-tree", newest(application) or application.ref, str(item["content"].get("commit")))
    return f"it conflicts with what is in {codehost.main_branch(application)} now" if found.returncode == 1 and re.fullmatch(r"[0-9a-f]{40,64}", found.stdout.split("\n")[0]) else ""


PASSED, BREAKS, UNTELLABLE = "passed", "breaks", "can't be told"


def measured(home, application, at):
    """The application's tests run on this commit, in a copy that is removed after."""
    path, folder = application.path, home.data / "work" / application.config["name"] / "together"
    run.cleared(path, folder)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        run.git(path, "worktree", "add", "--quiet", "--force", "--detach", str(folder), at)
        return run.tested(home, application, {"id": "together", "tests": "on_commit"}, folder)
    finally:
        run.cleared(path, folder)


def fine(ran):
    """Did every command of this run end, and pass?"""
    return ran["whole"] and not ran["failed"]


def alone(home, application, base):
    """Run the application's tests on the main branch at `base` by itself: (did all of them pass, what the run says of itself, did any of them fail)."""
    try:
        ran = measured(home, application, base)
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"no copy to test it in could be made ({type(error).__name__})", False
    return fine(ran), in_words(ran), any(how in ("failed", "didn't finish") for how in ran["each"])


def together(home, application, item, base):
    """Run the application's tests on this change and the main branch at `base` put together, in a copy: (how it came, why). It breaks something only where
    the tests fail twice with it and pass on the main branch alone, as with any change; a run that did not finish is no pass."""
    path, measure = application.path, lambda at: measured(home, application, at)
    tree = git(path, "merge-tree", "--write-tree", base, item["content"]["commit"])
    made = git(path, "-c", "user.name=Nyx", "-c", "user.email=nyx@localhost", "commit-tree", "--no-gpg-sign", tree.stdout.split("\n")[0], "-p", base, "-m", "nyx: tested together") if tree.returncode == 0 else tree
    if made.returncode:
        return UNTELLABLE, "the two can't be put together to test them"
    try:
        first = measure(made.stdout.strip())
        if fine(first):
            return PASSED, first["totals"]
        without = measure(base) if first["started"] else first
        if first["started"] and run.broken(without, first):   # twice, so one unlucky run throws no work away
            second = measure(made.stdout.strip())
            if fine(second):
                return PASSED, second["totals"]
            if run.broken(without, second):
                return BREAKS, f"together with what is in {codehost.main_branch(application)} now it breaks tests that pass without it"
            first = second
    except (OSError, subprocess.SubprocessError) as error:
        return UNTELLABLE, f"no copy to test them in could be made ({type(error).__name__})"
    return UNTELLABLE, in_words(first)


def in_words(ran):
    """What a run says of itself where it neither passed nor shows a fault of the change."""
    return ran["not_run"] or ("the application names no tests to run" if not ran["each"] else ran["totals"])


def carried_there(home, application, item, chief, without="", tested=""):
    """The same at the code host, which makes the merge itself."""
    main = codehost.main_branch(application)
    if (found := git(application.path, "fetch", "--quiet", "origin", f"+refs/heads/{main}:refs/remotes/origin/{main}")).returncode:
        raise Refused(f"the remote can't be asked for the newest {main}: {why(found)}")
    if chief:
        apart(application, item, told(application.path, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{main}"), main, tested)
    try:
        codehost.merge(home, application, item, without)
    except codehost.NotReady as error:
        raise Refused(str(error)) from None
    except Exception as error:
        raise Untold(f"whether it was merged can't be told: {error if isinstance(error, RuntimeError) else type(error).__name__}") from None
    git(application.path, "fetch", "--quiet", "origin", f"+refs/heads/{main}:refs/remotes/origin/{main}")   # what is built next starts from it; the next cycle asks again where this fails
    return "Merged at the code host."


def carried(home, application, item, chief=False, without="", tested=""):
    """Put the change into the main branch. Returns what is to be said beyond that, "" for nothing. Raises Refused where nothing was changed, and Untold.
    With `chief`, by the application's chief: then nothing may have reached the main branch since the tests that touches a file of this change; `tested` is the commit of the main branch it was tested with last, where that was done again."""
    if at_host(home, application, item):
        return carried_there(home, application, item, chief, without, tested)
    barred = by_terminal(home, application, item)
    if barred:
        raise Refused(f"{barred}; merge it in a terminal")
    path, commit, far, main = application.path, item["content"]["commit"], application.ref.startswith("origin/"), codehost.main_branch(application)
    if codehost.tip(application, item["content"]["branch"]) != commit:
        raise Refused("its branch is not at the commit you were shown")
    if far and (found := git(path, "fetch", "--quiet", "origin", f"+refs/heads/{main}:refs/remotes/origin/{main}")).returncode:
        raise Refused(f"the remote can't be asked for the newest {main}: {why(found)}")
    base, mine = told(path, "rev-parse", "--verify", "--quiet", f"refs/{'remotes/origin' if far else 'heads'}/{main}"), told(path, "rev-parse", "--verify", "--quiet", f"refs/heads/{main}")
    if not base:
        raise Refused(f"the branch {main} can't be read")
    if far and mine and git(path, "merge-base", "--is-ancestor", mine, base).returncode:
        raise Refused(f"your own {main} has commits that are not at the remote: push them first")
    if chief:
        apart(application, item, base, main, tested)
    folder, words = home.data / "work" / application.config["name"] / "merge", home.data / "work" / application.config["name"] / "merge-message"
    run.cleared(path, folder)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        words.write_text(message(item, chief, makers_of(home, item)))
        if (found := git(path, "worktree", "add", "--quiet", "--force", "--detach", str(folder), base)).returncode:
            raise Refused(f"no copy to merge it in could be made: {why(found)}")
        if git(folder, "merge", "--quiet", "--squash", commit).returncode:
            raise Refused(f"it no longer fits what is in {main} now: the two changed the same lines")
        tree = told(folder, "write-tree")
        if not tree or tree == told(path, "rev-parse", f"{base}^{{tree}}"):
            raise Refused("nothing of it is left to merge")
        checked(home, application, folder, words)
        if told(folder, "write-tree") != tree or git(folder, "diff", "--quiet").returncode:
            raise Refused("the project's own check of a commit changed its files, so it is no longer what you were shown")
        made = git(path, "commit-tree", tree, "-p", base, "-F", str(words))
        if made.returncode:
            raise Refused(f"git could not make the commit: {why(made)}")
        new = made.stdout.strip()
    finally:
        run.cleared(path, folder)
        words.unlink(missing_ok=True)
    said = [f"What reached {main} since it was built was not tested together with it."] if (tested or item["content"].get("base")) not in (None, "", base) else []
    if not far:
        if left := brought(application, main, base, new):
            raise Refused(f"git could not bring {main} to it: {left}")
        return " ".join(said)
    pushed = git(path, "push", "--quiet", "origin", f"{new}:refs/heads/{main}")   # never forced: where main went on meanwhile, the remote refuses it
    if pushed.returncode:
        there = git(path, "ls-remote", "--exit-code", "origin", f"refs/heads/{main}")
        if there.returncode:
            raise Untold(f"the push failed, and the remote can't be asked whether {main} has it: {why(pushed)}")
        if there.stdout.split()[:1] != [new]:
            raise Refused(f"the remote did not take it: {why(pushed)}")
    git(path, "update-ref", f"refs/remotes/origin/{main}", new)
    if mine and (left := brought(application, main, mine, new)):
        said.append(f"It is at the remote, and your folder is not at it yet: {left}")
    return " ".join(said)
