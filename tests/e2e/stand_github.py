# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for GitHub's API, for one private repository: its open issues, what its CI ran, and its pull requests. It is one for the connectors github-issues and github-runs and for the
code host, which ask the same host. It knows two sign-ins, Nyx's and the chief's, and its main branch requires a review, which binds both. The branches are those of the test's bare repository."""
import re, subprocess, urllib.parse
from stands import Refused, now


class Stand:
    host, repo, key, chief = "api.github.com", "me/shop", "github-token-e2e", "github-chief-e2e"
    def __init__(self):
        self.asked, self.issues = [], [self.issue(7, "The export button does nothing", "Nothing happens on my phone.")]
        self.runs = [self.run(501, "failure")]
        self.jobs = [{"name": "ios", "conclusion": "failure", "steps": [{"name": "Build", "conclusion": "success"}, {"name": "Test the cart", "conclusion": "failure"}]}, {"name": "android", "conclusion": "success", "steps": []}]
        self.pulls, self.reviews, self.comments = [], {}, {}   # reviews and comments by the number of what they are of
        self.bare, self.env = None, None   # the repository behind it, and the environment git is run with: a test of pull requests names them
        self.lose = False   # the next pull request is opened, and the answer that says so is lost
    def issue(self, number, title, body, **more):
        return {"number": number, "title": title, "body": body, "updated_at": now(), "html_url": f"https://github.com/{self.repo}/issues/{number}", "user": {"login": "sam", "type": "User"}, "author_association": "NONE", "labels": [{"name": "bug"}], **more}
    def run(self, id, conclusion):
        return {"id": id, "workflow_id": 1, "name": "mobile", "run_number": 12, "head_branch": "main", "head_sha": "0123456789abcdef", "head_repository": {"full_name": self.repo}, "event": "push", "status": "completed",
                "conclusion": conclusion, "updated_at": now(), "html_url": f"https://github.com/{self.repo}/actions/runs/{id}", "jobs_url": f"https://{self.host}/repos/{self.repo}/actions/runs/{id}/jobs"}
    def answer(self, method, path, query, headers, body):
        who = {f"Bearer {self.key}": "nyx", f"Bearer {self.chief}": "chief"}.get(headers.get("Authorization"))
        if who is None: raise Refused(401, message="Bad credentials", status="401")
        top = f"/repos/{self.repo}"
        if method == "GET" and path == top: return {"full_name": self.repo, "private": True, "default_branch": "main", "permissions": {"admin": False, "push": True, "pull": True}}
        if method == "GET" and path == f"{top}/issues": return self.issues
        if method == "GET" and path == f"{top}/actions/runs": return {"total_count": len(self.runs), "workflow_runs": self.runs}
        if method == "GET" and path in [f"{top}/actions/runs/{one['id']}/jobs" for one in self.runs]: return {"total_count": len(self.jobs), "jobs": self.jobs}
        if method == "GET" and path == f"{top}/rules/branches/main": return [{"type": "pull_request", "ruleset_id": 1, "ruleset_source_type": "Repository", "ruleset_source": self.repo, "parameters": {"required_approving_review_count": 1}}]
        if method == "GET" and path == f"{top}/rulesets/1": return {"id": 1, "name": "main", "target": "branch", "enforcement": "active", "current_user_can_bypass": "never"}
        if method == "GET" and path == f"{top}/pulls": return self.listed(**{name: values[0] for name, values in query.items()})
        if method == "POST" and path == f"{top}/pulls": raise Refused(201, **self.opened(who, body))   # the server these stand-ins share answers 200 to all that is returned: any other status is raised
        if (found := re.fullmatch(rf"{top}/issues/(\d+)/comments", path)) and int(found[1]) in [one["number"] for one in (*self.issues, *self.pulls)]:
            said = self.comments.setdefault(int(found[1]), [])
            if method == "GET": return said
            if method == "POST":
                if not (body or {}).get("body"): raise Refused(422, message="Validation Failed", errors=[{"resource": "IssueComment", "code": "missing_field", "field": "body"}])
                said.append({"id": len(said) + 1, "body": body["body"], "user": {"login": who}, "created_at": now()}); raise Refused(201, **said[-1])
        if found := re.fullmatch(rf"{top}/pulls/(\d+)(/reviews|/merge)?", path):
            pull = next((one for one in self.pulls if one["number"] == int(found[1])), None)
            if pull and (method, found[2]) == ("GET", None): return {**self.shown(pull), "merged": bool(pull["merged_at"])}
            if pull and (method, found[2]) == ("PATCH", None): return self.changed(pull, body or {})
            if pull and (method, found[2]) == ("GET", "/reviews"): return self.reviews[pull["number"]]
            if pull and (method, found[2]) == ("POST", "/reviews"): return self.reviewed(pull, who, body or {})
            if pull and (method, found[2]) == ("PUT", "/merge"): return self.merged(self.shown(pull), who, body or {})
        if method == "DELETE" and path.startswith(f"{top}/git/refs/heads/"):
            branch = urllib.parse.unquote(path.removeprefix(f"{top}/git/refs/heads/"))
            if not self.tip(branch): raise Refused(422, message="Reference does not exist")
            self.git("update-ref", "-d", f"refs/heads/{branch}"); raise Refused(204)
        raise Refused(404, message="Not Found", status="404")

    def git(self, *words): return subprocess.run(["git", "-C", str(self.bare), *words], check=True, capture_output=True, text=True, env=self.env).stdout.strip()
    def tip(self, branch): return self.git("for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}")   # "" when it is not there
    def shown(self, pull):
        """A pull request as it is now: while it is open its head is what its branch holds, and afterwards what it held."""
        if pull["state"] == "open": pull["head"]["sha"] = self.tip(pull["head"]["ref"]) or pull["head"]["sha"]
        return pull
    def listed(self, state="open", head="", base="", **rest):
        return [self.shown(one) for one in reversed(self.pulls) if state in ("all", one["state"]) and head in ("", one["head"]["label"]) and base in ("", one["base"]["ref"])]
    def opened(self, who, body):
        invalid = lambda **error: Refused(422, message="Validation Failed", errors=[{"resource": "PullRequest", **error}])
        for name in ("title", "head", "base"):
            if not (body or {}).get(name): raise invalid(code="missing_field", field=name)
        owner = self.repo.partition("/")[0]; branch, base = body["head"].removeprefix(f"{owner}:"), body["base"]; label = f"{owner}:{branch}"
        for name, there in (("head", self.tip(branch)), ("base", self.tip(base))):
            if not there: raise invalid(code="invalid", field=name)
        if self.listed(head=label, base=base): raise invalid(code="custom", message=f"A pull request already exists for {label}.")
        if self.git("rev-list", "--count", f"refs/heads/{base}..refs/heads/{branch}") == "0": raise invalid(code="custom", message=f"No commits between {base} and {branch}")
        number = 1 + max(one["number"] for one in (*self.issues, *self.pulls))   # issues and pull requests are numbered together
        self.pulls.append({"number": number, "title": body["title"], "body": body.get("body"), "state": "open", "html_url": f"https://github.com/{self.repo}/pull/{number}", "user": {"login": who}, "created_at": now(), "closed_at": None,
                           "merged_at": None, "merge_commit_sha": None, "head": {"label": label, "ref": branch, "sha": self.tip(branch)}, "base": {"label": f"{owner}:{base}", "ref": base, "sha": self.tip(base)}})
        self.reviews[number] = []
        if self.lose: self.lose = False; raise SystemExit   # ends the thread that would have answered, without a word: whoever asked sees the connection close
        return self.pulls[-1]
    def changed(self, pull, body):
        if pull["merged_at"] and body.get("state") == "open": raise Refused(422, message="Validation Failed", errors=[{"resource": "PullRequest", "code": "invalid", "field": "state"}])
        if body.get("state") not in (None, pull["state"]): self.shown(pull).update(state=body["state"], closed_at=now() if body["state"] == "closed" else None)
        pull.update({name: body[name] for name in ("title", "body") if name in body}); return self.shown(pull)
    def reviewed(self, pull, who, body):
        event = body.get("event"); state = {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED", "COMMENT": "COMMENTED"}.get(event)
        if state is None or event != "APPROVE" and not body.get("body"): raise Refused(422, message="Unprocessable Entity", errors=["A review needs an event, and a body unless it approves"])
        if who == pull["user"]["login"] and event != "COMMENT": raise Refused(422, message="Unprocessable Entity", errors=[f"Can not {'approve' if event == 'APPROVE' else 'request changes on'} your own pull request"])
        said = self.reviews[pull["number"]]; said.append({"id": len(said) + 1, "user": {"login": who}, "state": state, "body": body.get("body", ""), "commit_id": self.shown(pull)["head"]["sha"], "submitted_at": now()}); return said[-1]
    def merged(self, pull, who, body):
        """The branch comes onto the main branch in the repository itself, as a merge commit."""
        base, head = pull["base"]["ref"], pull["head"]["sha"]; words = {one["user"]["login"]: one["state"] for one in self.reviews[pull["number"]] if one["state"] != "COMMENTED"}   # each reviewer's latest word counts
        if pull["state"] != "open": raise Refused(405, message="Pull Request is not mergeable")
        if body.get("sha", head) != head: raise Refused(409, message="Head branch was modified. Review and try the merge again.")
        if "CHANGES_REQUESTED" in words.values(): raise Refused(405, message="Changes were requested by a reviewer with write access.")
        if "APPROVED" not in words.values(): raise Refused(405, message="At least 1 approving review is required by reviewers with write access.")
        before = self.tip(base)
        try: tree = self.git("merge-tree", "--write-tree", before, head).splitlines()[0]
        except subprocess.CalledProcessError: raise Refused(405, message="Pull Request is not mergeable")   # they conflict
        sha = self.git("commit-tree", tree, "-p", before, "-p", head, "-m", f"Merge pull request #{pull['number']} from {pull['head']['label'].replace(':', '/')}"); self.git("update-ref", f"refs/heads/{base}", sha, before)
        pull.update(state="closed", closed_at=now(), merged_at=now(), merge_commit_sha=sha, merged_by={"login": who}); return {"sha": sha, "merged": True, "message": "Pull Request successfully merged"}
