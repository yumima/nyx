# SPDX-License-Identifier: AGPL-3.0-only
"""An application's own feedback, kept as files in S3, end to end: connected with a key, read, and nothing written there."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

SETTINGS = '''[secrets]
feedback-key = "lists and reads what people sent from the application"
[sources.feedback]
connector = "s3"
location = "https://acme-feedback.s3.eu-west-1.amazonaws.com/feedback/"
secret = "feedback-key"
personal_data = true
fields = ["text", "status"]
where = { status = "open" }
[jobs.feedback]
enabled = true
purpose = "sort what people sent from the application"
reads = ["feedback"]
makes = ["item"]
mode = "draft"
schedule = "hourly"
'''


class S3(world.World):
    def test_feedback_is_read_from_its_folder_alone_with_the_named_fields_alone_and_nothing_is_written(self):
        self.begin(); self.nyx("connect", "engine", "grok", typed=[self.grok.key, "1"])
        settings = self.app / ".nyx/app.toml"; settings.write_text(settings.read_text() + SETTINGS); (self.app / ".nyx/jobs/feedback.md").write_text("Make one item for each problem.\n")
        (self.app / ".nyx/cases/feedback.toml").write_text('[[case]]\ninput = "It stops."\nmakes = 1\n'); self.merge(); self.assertIn("shop: ok", self.nyx("check"))
        said = self.nyx("connect", "app", "shop", typed=[f"{self.s3.id}:a-wrong-word"], code=None); self.assertIn("<access key id>:<secret>", said); self.assertIn("source feedback: not connected", said); self.nowhere("a-wrong-word")
        self.nyx("key", "set", "shop", "feedback-key", typed=[self.s3.key]); self.assertIn("source feedback: signs in as a key that lists acme-feedback/feedback/", self.nyx("connect", "app", "shop", code=None))
        told = []; self.grok.says = lambda words: told.append(words) or {"proposals": [{"kind": "item", "content": {"title": "The export stops"}}]}
        self.nyx("run", "shop", "feedback"); seen = "\n".join(told); self.assertIn("The export stops halfway.", seen)
        for never in ("sam@example.com", "All good now.", "Not for a job."): self.assertNotIn(never, seen)
        told.clear(); self.nyx("run", "shop", "feedback", code=None); self.assertEqual(told, [])   # nothing new, so no model is asked
        self.s3.put("feedback/a3.json", text="Dark mode, please.", status="open"); self.nyx("run", "shop", "feedback"); seen = "\n".join(told); self.assertIn("Dark mode, please.", seen); self.assertNotIn("stops halfway", seen)
        self.s3.word = "revoked"; self.assertIn("source feedback can't be read", self.nyx("run", "shop", "feedback", code=None))
        self.assertEqual({method for method, *_ in self.s3.asked}, {"GET"}); self.assertNotIn("/private/b.json", {path for _, path, _ in self.s3.asked}); self.nowhere("s3-secret-e2e")


if __name__ == "__main__":
    unittest.main()
