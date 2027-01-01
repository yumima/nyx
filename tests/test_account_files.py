# SPDX-License-Identifier: AGPL-3.0-only
"""An account's settings: fixed text added to a .nyx that is there, and committed on one branch of its own."""
import pathlib, subprocess, sys, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path
from test_path import APP

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests

SKY = "https://bsky.social/@name.example.com"
TOOT = "https://social.example.com/@name"


def files_of(text):
    """The files of a .nyx with this app.toml."""
    return {"app.toml": text.encode(), "jobs/notes.md": b"what to do\n", "jobs/post.md": b"what to do\n", "cases/notes.toml": b"", "cases/post.toml": b""}


class Files(unittest.TestCase):
    def test_an_account_is_added_and_the_rest_stands(self):
        for network, address in (("bluesky", SKY), ("mastodon", TOOT), ("facebook", "https://graph.facebook.com/1000")):
            with self.subTest(network):
                name, made, why = service.account_files(files_of(APP), network, address)
                self.assertEqual((name, why), (network, ""))
                self.assertEqual(set(made), {"app.toml", f"jobs/{name}-posts.md", f"jobs/{name}-replies.md", f"cases/{name}-posts.toml", f"cases/{name}-replies.toml"})
                self.assertTrue(made["app.toml"].startswith(APP.encode()))
                config, old = nyx.load({**files_of(APP), **made})[0], tomllib.loads(APP)
                self.assertEqual(config["sources"][f"{name}-mentions"], {"connector": network, "location": address, "secret": f"{name}-key", "personal_data": True})
                self.assertEqual(config["sources"][f"{name}-figures"]["location"], address + "/figures")
                output = config["outputs"][name]
                self.assertEqual((output["location"], output["max_a_day"], output["secret"]), (address, 12, f"{name}-key")); self.assertTrue(output["disclosure"])
                for job, reads, schedule in ((f"{name}-posts", ["code"], "weekly"), (f"{name}-replies", [f"{name}-mentions"], "hourly")):
                    values = config["jobs"][job]
                    self.assertEqual((values["reads"], values["makes"], values["mode"], values["schedule"]), (reads, [name], "shadow", schedule))
                self.assertEqual({job: config["jobs"][job] for job in old["jobs"]}, old["jobs"]); self.assertEqual(config["outputs"]["outbox"], old["outputs"]["outbox"])
                (_,), (reply,) = (tomllib.loads(made[f"cases/{name}-{job}.toml"].decode())["case"] for job in ("posts", "replies"))
                self.assertIn(reply["expect"]["reply_to"], reply["input"].splitlines()[0])
    def test_the_key_goes_under_the_secrets_that_are_there_and_every_other_byte_is_kept(self):
        for end in ("\n", "\r\n"):
            with self.subTest(repr(end)):
                text = ("# mine\n" + APP + '[secrets]   # names only\nother = "x"   # kept\n[notes.a]\nwhen = ["b"]  # last').replace("\n", end)
                name, made, why = service.account_files({**files_of(text), "notes/a.md": b"a"}, "bluesky", SKY)
                self.assertEqual((name, why), ("bluesky", ""))
                line = "[secrets]   # names only" + end
                before, after = text.split(line)
                new = made["app.toml"].decode()
                self.assertTrue(new.startswith(before + line + 'bluesky-key = "'))
                self.assertTrue(new[len(before + line):].split("\n", 1)[1].startswith(after + "\n"))
    def test_a_second_account_takes_the_next_name(self):
        files = files_of(APP)
        files |= service.account_files(files, "bluesky", SKY)[1]
        name, made, why = service.account_files(files, "bluesky", "https://bsky.social/@second.example.com")
        self.assertEqual((name, why), ("bluesky-2", "")); self.assertEqual(set(nyx.load({**files, **made})[0]["outputs"]), {"outbox", "bluesky", "bluesky-2"})
        self.assertEqual(service.account_files(files, "mastodon", TOOT)[0], "mastodon")
    def test_an_account_that_is_there_is_refused_and_a_key_left_behind_is_never_used_again(self):
        files = files_of(APP); files |= service.account_files(files, "bluesky", SKY)[1]
        for address in (SKY, SKY.upper().replace("HTTPS", "https")):
            name, made, why = service.account_files(files, "bluesky", address); self.assertIsNone(made); self.assertIn("is there already, as sources.bluesky-mentions", why)
        self.assertEqual(service.account_files(files_of(APP), "mastodon", TOOT, kept=("mastodon-key",))[0], "mastodon-2")
    def test_settings_it_cant_be_added_to_are_refused(self):
        inline = 'secrets = { other = "x" }\n' + APP
        self.assertIsNotNone(nyx.load(files_of(inline))[0])   # usable as it is
        quoted = APP.replace('about = "an example"\n', 'about = """an example\n[secrets]\n"""\n')
        self.assertIsNotNone(nyx.load(files_of(quoted))[0])
        for text, reason in (("name = 1\n", ""), (inline, "would not be usable"), (quoted, "")):
            with self.subTest(text[:30]):
                name, made, why = service.account_files(files_of(text), "bluesky", SKY)
                self.assertIsNone(name); self.assertIsNone(made); self.assertTrue(why); self.assertIn(reason, why)


class Branch(Fixture):
    def setUp(self):
        Fixture.setUp(self)
        self.application = run.applications(self.home)["example"]
        self.files = service.account_files(self.application.files, "bluesky", SKY)[1]
    def said(self, *args):
        return subprocess.run(["git", "-C", str(self.app), *args], check=True, capture_output=True, text=True).stdout.strip()
    def recorded(self):
        return service.recorded_branch(self.home, self.application, self.files, {"app": "example", "stage": "account"}, "nyx/account-bluesky", message="nyx: an account", base=self.application.files)

    def test_one_recorded_commit_over_the_nyx_that_is_there(self):
        main = self.said("rev-parse", "main")
        commit, why = self.recorded()
        self.assertEqual(why, ""); self.assertEqual(commit, self.said("rev-parse", "nyx/account-bluesky"))
        self.assertEqual(self.said("rev-parse", "main"), main); self.assertEqual(self.said("status", "--porcelain"), "")
        self.assertEqual(self.said("log", "--format=%s", "main..nyx/account-bluesky").splitlines(), ["nyx: an account"])
        self.assertEqual(sorted(self.said("diff", "--name-only", "main", commit).splitlines()), sorted(f".nyx/{name}" for name in self.files))
        self.assertIn("bluesky", nyx.load(nyx.read_main(self.app, "nyx/account-bluesky"))[0]["outputs"])
        self.assertEqual([line["ref"] for line in service.log(self.home, limit=None) if line.get("stage") == "account"], [commit])
        again, why = self.recorded()
        self.assertIsNone(again); self.assertIn("is there already", why)
    def test_what_cant_be_recorded_or_was_made_from_another_nyx_leaves_no_branch(self):
        with unittest.mock.patch.object(service.ledger, "append", side_effect=ValueError("the ledger's last line is not whole")):
            commit, why = self.recorded()
        self.assertIsNone(commit); self.assertIn("the record could not be written", why)
        (self.app / ".nyx/jobs/post.md").write_text("something else to do\n"); self.commit("changed")
        for how, reason in (({"base": self.application.files}, "no longer the one"), ({}, "has a .nyx")):
            commit, why = service.draft_branch(self.app, "main", self.files, "nyx/account-bluesky", **how)
            self.assertIsNone(commit); self.assertIn(reason, why)
        self.assertEqual(self.said("branch", "--list", "nyx/*"), "")


if __name__ == "__main__":
    unittest.main()
