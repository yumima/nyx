# SPDX-License-Identifier: AGPL-3.0-only
"""Every application at a glance: one entry each, with how it stands."""
import json, os, pathlib, sys, time, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, service
from test_one_application import Two
from test_path import ENGINES


class Projects(Two):
    def test_each_listed_application_is_one_entry_with_exactly_one_state_and_those_that_need_the_owner_come_first(self):
        found = service.projects(self.home)
        self.assertEqual([(one["name"], one["state"], one["waiting"], one["usable"], one["doing"], one["stop"]) for one in found], [("example", "needs you", 1, True, None, ""), ("another", "needs you", 1, True, None, "")])
        self.assertTrue(all(one["ran"] and one["ran"] <= time.time() for one in found))
        for item in service.inbox(self.home, "example"): service.reject(self.home, item["id"], "the-owner")
        self.assertEqual([(one["name"], one["state"], one["waiting"]) for one in service.projects(self.home)], [("another", "needs you", 1), ("example", "idle", 0)])
        (self.home.data / "now").mkdir(exist_ok=True)
        (self.home.data / "now" / "example.json").write_text(json.dumps({"app": "example", "job": "notes", "since": 5.0, "pid": os.getpid(), "born": run.born(os.getpid())}))
        one = service.projects(self.home)[1]; self.assertEqual((one["name"], one["state"], one["doing"]), ("example", "working", {"job": "notes", "since": 5.0}))
        (self.home.data / "now" / "example.json").unlink()
        service.stop(self.home, "the-owner", "example")
        one = service.projects(self.home)[1]; self.assertEqual((one["name"], one["state"]), ("example", "halted")); self.assertIn("exists", one["stop"])
        service.resume(self.home, "the-owner", "example"); service.stop(self.home, "the-owner")
        self.assertEqual([(one["name"], one["state"], bool(one["stop"])) for one in service.projects(self.home)], [("another", "needs you", True), ("example", "halted", True)])
        service.resume(self.home, "the-owner")
        before = (self.home.data / "ledger.jsonl").read_bytes()
        (self.app / ".nyx/app.toml").write_text("not settings"); self.commit("broken")
        found = service.projects(self.home)
        self.assertEqual([(one["name"], one["state"], one["usable"], one["ran"]) for one in found], [("another", "needs you", True, found[0]["ran"]), ("example", "not usable", False, None)]); self.assertTrue(found[1]["problem"]); self.assertIsNone(found[1]["waiting"])   # its items carry the name its settings gave it, which can't be read now: not known, never 0
        self.assertEqual({one["state"] for one in found} - set(service.STATES), set())
        self.assertEqual((self.home.data / "ledger.jsonl").read_bytes(), before)   # a look leaves no line


class Status(Two):
    def test_status_with_no_name_groups_the_applications_by_how_they_stand_after_its_four_lines(self):
        for item in service.inbox(self.home, "example"): service.reject(self.home, item["id"], "the-owner")
        code, said = self.command("status"); lines = said.splitlines()
        self.assertEqual(code, 0); self.assertEqual([line.split()[0] for line in lines[:4]], ["stop", "ledger", "owner", "items"])
        self.assertEqual([line.split(" · ")[0].split()[0] if not line.endswith(":") else line for line in lines[4:]], ["needs you:", "another", "idle:", "example"])
        self.assertIn("notes draft (no engine: no model engine is set up) · post approve (no engine: no model engine is set up) · 1 waiting · last ran ", lines[5]); self.assertNotIn("waiting", lines[7]); self.assertIn("notes draft (no engine: no model engine is set up) · post approve (no engine: no model engine is set up) · last ran ", lines[7])
        service.stop(self.home, "the-owner", "example")
        lines = self.command("status")[1].splitlines(); self.assertEqual(lines[6], "halted:"); self.assertIn("STOPPED", lines[7]); self.assertIn("nyx resume example", lines[7])
        self.assertNotIn("needs you:", self.command("status", "another")[1])   # with a name, as it was: no groups


if __name__ == "__main__":
    unittest.main()
