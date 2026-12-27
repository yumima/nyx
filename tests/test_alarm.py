# SPDX-License-Identifier: AGPL-3.0-only
"""The alarm: one letter to the owner when an address is down and one when it is back, each decided on by the guard."""
import json, pathlib, sys, time, tomllib, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import connectors, guard, monitor, nyx, ready, run, service, state
import test_path
from test_path import APP, HOST
from test_monitor import serving

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})
patch = unittest.mock.patch.object
ME = "me@example.com"
OUTPUT = '''[outputs.alarms]
connector = "mail"
location = "smtps://smtp.example.com"
secret = "mail-key"
max_a_day = 20
'''
SECRET = '[secrets]\nmail-key = "the mailbox"\n'
UNDER = "\n\nNyx sent this by itself, from your computer."
decide = guard.decide


def settings(url="https://shop.example.com/", alarm='alarm = "alarms"', output=OUTPUT):
    return APP.replace("urls = []", f"urls = {json.dumps([url])}\n{alarm}") + SECRET + output


def lets(action, config, now):
    """The guard, had the owner let alarms out: this one kind for Nyx's monitor, and nothing else besides."""
    return guard.Decision(True, "an alarm of Nyx's own to the owner") if (action["job"], action["kind"]) == (nyx.MONITOR, "alarms") else decide(action, config, now)


def later(action, config, now): return guard.refuse("'alarms': 4 of 4 today", waits="later")


class Alarm(Fixture):
    def setUp(self):
        super().setUp()
        self.site, self.answers, _ = serving(self); self.url, self.now, self.handed = f"{self.site}/a", int(time.time()), []
        self.host(f'alarm_to = "{ME}"'); self.settle()
        def act(where, output, id, content): self.handed.append(content); return {"ref": "mail:1", "undo": None}
        for one in (patch(connectors, "not_ready", lambda *given: ""), patch(connectors, "act", act)): one.start(); self.addCleanup(one.stop)
    def host(self, line): (self.home.config / "host.toml").write_text(f"{HOST}[applications.example]\n{line}\n")
    def settle(self, **more): (self.app / ".nyx/app.toml").write_text(settings(self.url, **more)); self.commit("settings"); self.assertIsNotNone(run.applications(self.home)["example"].config)
    def round(self, after, down):
        self.answers.clear(); self.answers.update({"/a": (503, None)} if down else {})
        ((_, _, stands, _),) = monitor.watch(self.home, now=self.now + after, sleep=lambda seconds: None); self.assertEqual(stands, "down" if down else "up")
    def record(self, do):
        st = self.home.state()
        try: return do(st)
        finally: st.db.close()
    def letters(self): return self.record(lambda st: [item for item in st.items() if item["kind"] == "alarms"])
    def outage(self, after): self.round(after, True); self.round(after + 300, True); self.round(after + 600, False)
    def words(self, after):
        since = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.now + after))
        return [{"to": ME, "subject": f"{self.url} is down", "text": f"{self.url} does not answer since {since}.{UNDER}"},
                {"to": ME, "subject": f"{self.url} answers again", "text": f"{self.url} answers again. It was down since {since}.{UNDER}"}]

    def test_the_guard_as_it_is_refuses_the_letter_and_nothing_is_sent(self):
        self.round(0, True); self.round(300, True)
        (outage,) = service.inbox(self.home); self.assertEqual((outage["kind"], outage["content"]["what"]), ("item", "down"))
        self.round(600, False); self.assertEqual(service.inbox(self.home), []); self.assertEqual(self.handed, [])
        (letter,) = self.letters(); self.assertEqual((letter["status"], letter["reason"]), (run.REFUSED, "job 'nyx monitor' is not enabled")); self.assertEqual(letter["content"], self.words(0)[0])
        self.assertEqual(len([line for line in service.log(self.home, limit=None) if line.get("item") == letter["id"]]), 1)   # the refusal is in the ledger, once
    def test_let_out_an_outage_is_one_letter_down_and_one_back_in_fixed_words(self):
        with patch(guard, "decide", lets):
            self.outage(0); self.assertEqual(self.handed, self.words(0))
            self.outage(1200); self.assertEqual(self.handed, self.words(0) + self.words(1200))
        self.assertNotIn(ME, self.home.ledger.read_text()); self.assertNotIn("503", json.dumps(self.handed))
    def test_a_letter_that_is_held_is_closed_unsent_once_the_address_answers(self):
        with patch(guard, "decide", later):
            self.round(0, True); (letter,) = self.letters(); self.assertEqual(letter["status"], run.HELD)
            need = next(one["need"] for one in service.needs(self.home) if one["id"] == letter["id"]); self.assertEqual((need["yours"], need["ask"], need["options"]), (False, "A letter to you, not sent yet: 'alarms': 4 of 4 today", []))
            self.round(300, False)
        (letter,) = self.letters(); self.assertEqual((letter["status"], letter["reason"]), (run.REFUSED, "the address answers again, and this was never sent")); self.assertEqual(self.handed, [])
        self.assertNotIn(ME, self.home.ledger.read_text())
    def test_a_letter_of_which_it_cant_be_told_counts_as_told_and_nobody_is_asked(self):
        with patch(guard, "decide", lets):
            with patch(connectors, "act", side_effect=OSError), patch(connectors, "find", lambda *given: None): self.round(0, True)
            (letter,) = self.letters(); self.assertEqual(letter["status"], run.UNKNOWN); self.assertFalse(service.doubtful(letter)); self.assertEqual([one["kind"] for one in service.inbox(self.home)], ["item"])
            self.round(300, False)
        self.assertEqual(self.handed, self.words(0)[1:])
    def test_nyx_that_ended_in_between_makes_each_letter_all_the_same_and_once(self):
        with patch(guard, "decide", lets):
            with patch(run, "carry", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.round(0, True)   # before the guard was asked
            self.round(300, True); self.assertEqual(self.handed, self.words(0)[:1])
            with patch(run, "settled", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.round(600, False)   # before the outage was closed
            self.round(900, False); self.assertEqual(self.handed, self.words(0)); self.assertEqual(service.inbox(self.home), [])
            with patch(run, "carry", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt): self.round(1200, True)
            self.round(1500, False); self.assertEqual(len(self.handed), 2)   # it answers before anything was sent: neither letter is
    def test_without_either_setting_and_for_an_unknown_address_no_letter_is_made(self):
        with patch(guard, "decide", lets):
            self.host('plans = "ask"'); self.outage(0); self.assertEqual(self.letters(), [])
            self.host(f'alarm_to = "{ME}"'); self.settle(alarm=""); self.outage(1200); self.assertEqual(self.letters(), [])
            self.settle()
            with patch(monitor, "ask", lambda address: (monitor.SILENT, None)): self.assertEqual(monitor.watch(self.home, now=self.now + 2400, sleep=lambda seconds: None)[0][2], "unknown")
        self.assertEqual((self.letters(), self.handed), ([], []))
    def test_only_an_output_kept_for_alarms_and_one_address_are_taken(self):
        wrong = lambda **more: " ".join(nyx.shape(tomllib.loads(settings(**more)))); self.assertEqual(wrong(), "")
        for more in ({"alarm": 'alarm = "nobody"'}, {"output": OUTPUT.replace('"mail"', '"mastodon"').replace("smtps", "https")}): self.assertIn("monitor.alarm must name an [outputs.<name>] with connector mail", wrong(**more))
        self.assertIn("outputs.alarms.disclosure", wrong(output=OUTPUT + 'disclosure = "Approved by a person."\n'))
        self.assertIn("jobs.post: makes 'alarms', which is kept for alarms", " ".join(nyx.shape(tomllib.loads(settings().replace('makes = ["outbox"]', 'makes = ["outbox", "alarms"]')))))
        host = lambda to: nyx.host_problems({"owner": "me", "applications": {"example": {"alarm_to": to}}}); self.assertEqual(host(ME), [])
        for to in ("a@example.com, b@example.com", [ME], "", f"{ME}\n", f"Me <{ME}>"):
            (said,) = host(to); self.assertIn("applications.example.alarm_to must be the one mail address", said); self.assertNotIn("@", said)
    def test_ready_says_what_the_alarm_lacks_until_one_was_sent(self):
        def operate(): return next(kind for kind in ready.found(self.home)[0]["kinds"] if kind["kind"] == "operate")
        def lack(words): return next((one for one in operate()["missing"] if words in one["what"]), None)
        self.host('plans = "ask"'); self.assertIn('alarm_to = "<your address>" under [applications.example]', lack("no address for its alarm: an outage is said in the inbox alone")["next"])
        self.host(f'alarm_to = "{ME}"'); self.assertEqual(lack("the alarm through alarms: never tried for real"), {"what": "the alarm through alarms: never tried for real", "next": "nyx connect app example"})
        self.outage(0); (letter,) = self.letters()
        self.assertEqual(lack("the alarm through"), {"what": "the alarm through alarms: never tried for real; the last one was refused: job 'nyx monitor' is not enabled", "next": f"nyx show {letter['id'][:8]}"})
        with patch(guard, "decide", lets): self.outage(1200)
        self.assertIsNone(lack("alarm")); self.assertIn("an alarm was sent on 2", operate()["proof"])


if __name__ == "__main__":
    unittest.main()
