# SPDX-License-Identifier: AGPL-3.0-only
"""The settings of an s3 source: what is refused, what reaches its connector, and how it is connected."""
import json, pathlib, sys, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connect, connectors, nyx
import test_connect
from test_path import APP

AMAZON = "https://bucket.s3.eu-west-1.amazonaws.com/feedback/"


class Settings(unittest.TestCase):
    def found(self, location=AMAZON, more="", secret='secret = "files"\n', connector="s3"):
        return " ".join(nyx.shape(tomllib.loads(APP + f'[secrets]\nfiles = "reads the feedback"\n[sources.kept]\nconnector = "{connector}"\nlocation = "{location}"\n{secret}{more}')))
    def test_a_folder_at_amazon_or_at_another_store_is_a_source(self):
        self.assertEqual(self.found(), ""); self.assertEqual(self.found("https://bucket.s3.eu-west-1.amazonaws.com/"), "")
        self.assertEqual(self.found("https://store.example.com/bucket/feedback/", 'region = "auto"\nfields = ["text"]\nwhere = { status = "open", n = 1, seen = false }\n'), "")
    def test_a_location_that_is_no_folder_is_refused(self):
        for wrong in (AMAZON.rstrip("/"), AMAZON + "?x=1/", "https://store.example.com/"): self.assertIn("must be a folder that ends in /", self.found(wrong), wrong)
    def test_an_address_of_amazon_in_another_spelling_is_refused_with_a_region_too(self):
        for host in ("bucket.s3.amazonaws.com", "bucket.s3-eu-west-1.amazonaws.com", "bucket.s3.dualstack.eu-west-1.amazonaws.com", "bucket.s3.cn-north-1.amazonaws.com.cn", "bucket.S3.amazonaws.com"):
            for more in ("", 'region = "eu-west-1"\n'): self.assertIn("must be a folder that ends in /", self.found(f"https://{host}/feedback/", more), host)
        self.assertEqual(self.found("https://s3.eu-west-1.amazonaws.com/bucket/feedback/", 'region = "eu-west-1"\n'), "")   # the bucket in the path
    def test_a_sign_in_never_stands_in_the_location(self):
        for host in ("store.example.com/bucket/feedback/", "bucket.s3.eu-west-1.amazonaws.com/feedback/"):
            wrong = "https://id:word" + "@" + host
            for more in ("", 'region = "auto"\n'): self.assertIn("must be a folder that ends in /", self.found(wrong, more), wrong)
    def test_another_host_needs_a_region(self): self.assertIn("region goes with a host other than", self.found("https://store.example.com/bucket/feedback/"))
    def test_amazons_own_address_takes_no_region(self): self.assertIn("region goes with a host other than", self.found(more='region = "eu-west-1"\n'))
    def test_it_needs_a_key(self): self.assertIn("sources.kept.secret is needed", self.found(secret=""))
    def test_a_list_of_no_fields_is_refused(self): self.assertIn("fields names no field", self.found(more="fields = []\n"))
    def test_where_holds_plain_values(self): self.assertIn("where must be plain values", self.found(more='where = { status = ["open"] }\n'))
    def test_its_settings_go_with_no_other_connector(self):
        for more in ('region = "auto"\n', 'fields = ["text"]\n', "where = { n = 1 }\n"): self.assertIn("go with connector s3", self.found("https://example.com/feed", more, connector="feed"), more)
    def test_its_settings_reach_the_connector(self):
        table = {"connector": "s3", "location": AMAZON, "region": "auto", "fields": ["text"], "where": {"n": 1}}
        with unittest.mock.patch.object(connectors, "not_ready", lambda *args: ""), unittest.mock.patch.object(connectors.seal, "run", return_value=b"{}") as run:
            connectors.call(type("Where", (), {"home": None, "app": "example", "files": {}})(), table, {"do": "read"})
        self.assertEqual(json.loads(run.call_args[0][1]), {"do": "read", "location": AMAZON, "region": "auto", "fields": ["text"], "where": {"n": 1}})
    def test_a_file_that_changes_back_is_known_as_the_same_thing(self):
        self.assertEqual([thing for thing, _ in connectors.things({"connector": "s3"}, [{"id": "a.json@1", "text": ""}])], ["a.json"])


class Connected(test_connect.Fixture):
    setUp = test_connect.Connect.setUp
    def test_the_form_of_its_key_is_said_before_it_is_asked_for_and_the_folder_is_tried(self):
        (self.app / ".nyx/app.toml").write_text(APP + f'[secrets]\nfiles = "reads the feedback"\n[sources.kept]\nconnector = "s3"\nlocation = "{AMAZON}"\nsecret = "files"\n'); self.commit("a source")
        said = []
        with unittest.mock.patch.object(connectors, "call", lambda where, table, request: {"as": "a key that lists bucket/feedback/"} if request == {"do": "check"} else self.fail("only check is asked")):
            self.assertEqual(connect.application(self.home, "example", said.append, secret=lambda question: said.append("asked") or "an-id:a-secret"), 0)
        self.assertEqual(said[:2], [f"  key files: {connect.KEY_FORMS['s3']}", "asked"]); self.assertIn("  source kept: signs in as a key that lists bucket/feedback/", said)


if __name__ == "__main__":
    unittest.main()
