# SPDX-License-Identifier: AGPL-3.0-only
"""A stand-in for GitHub's API, for one private repository: its open issues, and what its CI ran. It is one for the connectors github-issues and github-runs, which ask the same host."""
from stands import Refused, now


class Stand:
    host, repo, key = "api.github.com", "me/shop", "github-token-e2e"
    def __init__(self):
        self.asked, self.issues = [], [self.issue(7, "The export button does nothing", "Nothing happens on my phone.")]
        self.runs = [self.run(501, "failure")]
        self.jobs = [{"name": "ios", "conclusion": "failure", "steps": [{"name": "Build", "conclusion": "success"}, {"name": "Test the cart", "conclusion": "failure"}]}, {"name": "android", "conclusion": "success", "steps": []}]
    def issue(self, number, title, body, **more):
        return {"number": number, "title": title, "body": body, "updated_at": now(), "html_url": f"https://github.com/{self.repo}/issues/{number}", "user": {"login": "sam", "type": "User"}, "author_association": "NONE", "labels": [{"name": "bug"}], **more}
    def run(self, id, conclusion):
        return {"id": id, "workflow_id": 1, "name": "mobile", "run_number": 12, "head_branch": "main", "head_sha": "0123456789abcdef", "head_repository": {"full_name": self.repo}, "event": "push", "status": "completed",
                "conclusion": conclusion, "updated_at": now(), "html_url": f"https://github.com/{self.repo}/actions/runs/{id}", "jobs_url": f"https://{self.host}/repos/{self.repo}/actions/runs/{id}/jobs"}
    def answer(self, method, path, query, headers, body):
        if headers.get("Authorization") != f"Bearer {self.key}": raise Refused(401, message="Bad credentials", status="401")
        top = f"/repos/{self.repo}"
        if method == "GET" and path == f"{top}/issues": return self.issues
        if method == "GET" and path == f"{top}/actions/runs": return {"total_count": len(self.runs), "workflow_runs": self.runs}
        if method == "GET" and path in [f"{top}/actions/runs/{one['id']}/jobs" for one in self.runs]: return {"total_count": len(self.jobs), "jobs": self.jobs}
        raise Refused(404, message="Not Found", status="404")
