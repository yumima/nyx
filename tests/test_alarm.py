# SPDX-License-Identifier: AGPL-3.0-only
"""The alarm: one letter to the owner when an address is down and one when it is back, let out by the guard as it is."""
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
LAST = "\n\nThis is the last such letter today; the inbox tells the rest."
decide = guard.decide


def settings(url="https://shop.example.com/", alarm='alarm = "alarms"', output=OUTPUT):
    return APP.replace("urls = []", f"urls = {json.dumps([url])}\n{alarm}") + SECRET + output


lets = decide   # the guard as it is, after one that held a letter back
def later(action, config, now): return guard.refuse("'alarms': 4 of 4 today", waits="later")


class Alarm(Fixture):
    def setUp(self):
        super().setUp(); between = patch(monitor, "BETWEEN", 0); between.start(); self.addCleanup(between.stop)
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
        said, since = self.url, time.strftime("%Y-%m-%d %H:%M", time.localtime(self.now + after))
        return [{"to": ME, "subject": f"{said} is down", "text": f"{said} does not answer since {since}.{UNDER}"},
                {"to": ME, "subject": f"{said} answers again", "text": f"{said} answers again. It was down since {since}.{UNDER}"}]

    def test_under_a_stop_nothing_is_sent_and_what_waited_goes_out_after_it(self):
        with patch(guard, "decide", later): self.round(0, True)
        with patch(run, "stopped", lambda *given: "the owner said so"):
            self.cycle(); self.assertEqual(monitor.watch(self.home, now=self.now + 300, sleep=lambda seconds: None), []); self.assertEqual(self.handed, [])
            application = run.applications(self.home)["example"]; self.assertEqual(self.record(lambda st: run.carry(self.home, st, application, self.letters()[0])), (run.HELD, "stopped: the owner said so")); self.assertEqual(self.handed, [])
        self.cycle(); self.assertEqual(self.handed, [])   # a cycle sends none: whether the address is still down is asked first
        self.round(600, True); self.assertEqual(self.handed, self.words(0)[:1])
    def test_an_outage_is_one_letter_down_and_one_back_in_fixed_words(self):
        with patch(guard, "decide", lets):
            self.outage(0); self.assertEqual(self.handed, self.words(0))
            self.outage(1200); more = self.words(1200); more[1]["text"] = more[1]["text"].replace(UNDER, LAST + UNDER); self.assertEqual(self.handed, self.words(0) + more)   # the fourth of the day says that it is the last
            self.outage(2400); self.assertEqual(len(self.handed), 4)   # and it is
        self.assertNotIn(ME, self.home.ledger.read_text()); self.assertNotIn("503", json.dumps(self.handed).replace(self.site, ""))   # the status is not told; the port in the address may hold those digits
    def test_a_letter_that_is_held_is_closed_unsent_once_the_address_answers(self):
        with patch(guard, "decide", later):
            self.round(0, True); (letter,) = self.letters(); self.assertEqual(letter["status"], run.HELD)
            need = next(one["need"] for one in service.needs(self.home) if one["id"] == letter["id"]); self.assertEqual((need["yours"], need["ask"], need["options"]), (False, "A letter to you, not sent yet: 'alarms': 4 of 4 today", []))
            self.round(300, False)
        (letter,) = self.letters(); self.assertEqual((letter["status"], letter["reason"]), (run.REFUSED, "the address answers again, and this was never sent")); self.assertEqual(self.handed, [])
        self.assertNotIn(ME, self.home.ledger.read_text())
    def test_a_held_letter_is_closed_once_its_address_is_taken_out_or_its_application_is_not_listed(self):
        apps, url = self.home.config / "apps", self.url; listed = apps.read_text()
        def elsewhere(): self.url = f"{self.site}/b"; self.settle(); self.url = url   # another address in place of this one
        def look(after): monitor.watch(self.home, now=self.now + after, sleep=lambda seconds: None)
        def last(): return max(self.letters(), key=lambda item: item["made"])
        gone, unlisted = "its address is no longer in [monitor] urls", "its application is no longer listed"
        for turn, (take_out, then, why) in enumerate(((elsewhere, look, gone), (lambda: apps.write_text(""), look, unlisted), (elsewhere, lambda after: None, gone))):   # in the last, a cycle comes before any round of the monitor
            with self.subTest(turn):
                with patch(guard, "decide", later): self.round(turn * 3000, True); self.assertEqual(last()["status"], run.HELD)
                take_out(); then(turn * 3000 + 300)
                with patch(guard, "decide", lets): run.cycle(self.home, {}); look(turn * 3000 + 600)   # what held it back is gone
                self.assertEqual((last()["status"], last()["reason"]), (run.REFUSED, f"{why}, and this was never sent")); self.assertEqual(self.handed, [])
                self.assertEqual([one for one in service.inbox(self.home) if one["job"] == nyx.MONITOR], [])
                apps.write_text(listed); self.settle()
        with patch(guard, "decide", lets): self.round(9000, True)
        with patch(guard, "decide", later): self.round(9300, False)
        elsewhere(); look(9600); self.assertEqual((last()["content"], last()["status"]), (self.words(9000)[1], run.REFUSED)); self.assertEqual(len(self.handed), 1)   # nor one that it is back
    def cycle(self): run.cycle(self.home, {})
    def test_a_letter_that_waited_goes_to_the_address_that_is_named_when_it_goes(self):
        (self.home.config / "host.toml").write_text("this is no settings file"); self.round(0, True)
        (letter,) = self.letters(); self.assertEqual(letter["status"], run.HELD); self.assertIn("is unknown", letter["reason"]); self.assertEqual(self.handed, [])
        self.host(f'alarm_to = "{ME}"'); self.round(300, True); self.round(600, True); self.assertEqual(self.handed, self.words(0)[:1])
        self.round(900, False); self.assertEqual(self.handed, self.words(0))
    def test_a_letter_that_was_refused_is_tried_again_once_what_it_was_refused_for_is_another(self):
        self.host('alarm_to = "slip@example.com"')
        with patch(connectors, "act", side_effect=connectors.NotSent("550 no such user")): self.round(0, True); self.round(300, True)
        self.assertEqual([item["status"] for item in self.letters()], [run.REFUSED]); self.round(600, True); self.assertEqual(self.handed, [])   # as it is, it is not tried again
        self.host(f'alarm_to = "{ME}"'); self.round(900, True); self.round(1200, True); self.assertEqual(self.handed, self.words(0)[:1])
        self.round(1500, False); self.assertEqual(self.handed, self.words(0))
    def test_a_letter_that_is_no_longer_so_never_goes_out(self):
        self.round(0, True)
        with patch(guard, "decide", later): self.round(300, False); self.round(600, True)   # back, and down again before either was told
        self.assertEqual(sorted(item["reason"] for item in self.letters() if item["status"] != run.DONE), ["'alarms': 4 of 4 today", "the address is down again, and this was never sent"])
        self.round(900, False); self.assertEqual(self.handed, self.words(0)[:1])   # nor that it is back, of an outage nobody was told of
        self.round(1200, False); self.assertEqual(len(self.handed), 1)
    def test_another_name_for_the_output_makes_no_second_letter(self):
        self.round(0, True); self.settle(output=OUTPUT.replace("alarms", "letters"), alarm='alarm = "letters"'); self.round(300, True); self.assertEqual(self.handed, self.words(0)[:1])
        self.round(600, False); self.assertEqual(self.handed, self.words(0))
        with patch(guard, "decide", later): self.round(900, True)
        with patch(guard, "decide", lambda action, config, now: guard.refuse("not now", waits="later")): self.settle(); self.round(1200, True)
        self.round(1500, True); self.assertEqual(self.handed[2:], [{**self.words(900)[0]}])   # one that waited goes through the output that is named now
        self.settle(alarm=""); self.round(1800, False); self.assertEqual(len(self.handed), 3)
    def test_the_last_of_several_that_waited_says_so_and_a_slow_server_is_not_asked_for_each(self):
        urls = [f"{self.site}/{n}" for n in range(6)]
        (self.app / ".nyx/app.toml").write_text(settings().replace(json.dumps(["https://shop.example.com/"]), json.dumps([*urls, f"{self.site}/up"]))); self.commit("six")
        self.answers.update({f"/{n}": (503, None) for n in range(6)}); look = lambda after: monitor.watch(self.home, now=self.now + after, sleep=lambda seconds: None)
        tried = []
        def slow(*given): tried.append(given); raise error
        for error in (connectors.NotNow("no answer"), OSError("cut")):   # held, or it can't be told: the server is asked once
            tried.clear(); self.record(lambda st: st.db.execute("delete from said where about like 'later/%'"))
            with patch(connectors, "act", slow), patch(monitor, "SLOW", -1): look(0)
            self.assertEqual(len(tried), 1)
        self.record(lambda st: st.db.execute("delete from said where about like 'later/%'"))
        look(300); self.assertEqual([LAST in letter["text"] for letter in self.handed], [False, False, True]); look(600); self.assertEqual(len(self.handed), 3)   # the one of which it can't be told counts
    def test_an_address_is_named_without_what_its_query_carries(self):
        self.url = f"{self.site}/a?token=abc"; self.settle(); self.answers.update({"/a?token=abc": (503, None), "/a": (503, None)})
        monitor.watch(self.home, now=self.now, sleep=lambda seconds: None); self.assertEqual(len(self.handed), 1); self.assertNotIn("token", json.dumps(self.handed)); self.assertNotIn("abc", json.dumps(self.handed))
        two = ["https://shop.example.com/", "https://shop.example.com:8443/", "https://a.example.com/h?token=x", "https://a.example.com/h?token=y"]
        self.assertEqual([monitor.called(one, two) for one in two], [*two[:2], "https://a.example.com/h (number 3 in [monitor] urls)", "https://a.example.com/h (number 4 in [monitor] urls)"])
    def test_a_slow_server_holds_up_no_letter_that_goes_through_another(self):
        def add(id, name): st.say(f"alarm/{id}", json.dumps({"outage": "x", "address": self.url, "since": "now", "word": "down"})); st.add_item(id, name, nyx.MONITOR, "alarms", {"to": "", "subject": "", "text": ""}, ())
        one = run.applications(self.home)["example"]; config = lambda name, host: one.config | {"name": name, "outputs": {"alarms": one.config["outputs"]["alarms"] | {"location": f"smtps://{host}"}}}
        three = {name: type("Application", (), {"config": config(name, host)}) for name, host in (("a", "slow.example.com"), ("b", "slow.example.com"), ("c", "well.example.com"))}; asked = []
        st = self.home.state(); self.addCleanup(st.db.close)
        for name in three: add(f"{name}1", name); add(f"{name}2", name)
        def carry(home, st, application, item): asked.append(item["id"]); return (run.DONE if item["app"] == "c" else run.HELD), ""
        with patch(run, "carry", carry), patch(monitor, "SLOW", -1): monitor.deliver(self.home, st, three, [(name, self.url, "down", "") for name in three])
        self.assertEqual(asked, ["a1", "c1", "c2"])
    def test_an_output_taken_away_while_the_settings_cant_be_read_brings_the_letter_back_too(self):
        with patch(guard, "decide", later): self.round(0, True)
        (self.home.config / "host.toml").write_text("this is no settings file"); self.settle(alarm=""); self.round(300, True); self.assertEqual(self.letters()[0]["status"], run.REFUSED)
        self.host(f'alarm_to = "{ME}"'); self.settle(); self.round(600, True); self.assertEqual(self.handed, self.words(0)[:1])
    def test_an_address_that_was_taken_away_and_put_back_brings_the_letter_back(self):
        with patch(guard, "decide", later): self.round(0, True)
        self.host('plans = "ask"'); self.round(300, True); self.assertEqual(self.letters()[0]["status"], run.REFUSED)
        self.host(f'alarm_to = "{ME}"'); self.settle(alarm=""); self.round(600, True); self.settle(); self.round(900, True); self.assertEqual(self.handed, self.words(0)[:1])
        with patch(guard, "decide", later): self.round(1200, False)
        self.settle(alarm=""); self.round(1500, False); self.assertEqual(len(self.handed), 1)
    def test_no_answer_is_taken_for_a_letter_of_nyxs_own(self):
        with patch(connectors, "act", side_effect=OSError), patch(connectors, "find", lambda *given: None): self.round(0, True)
        (letter,) = self.letters(); self.assertEqual(letter["status"], run.UNKNOWN); self.assertIn("can't be told whether it went out", service.need(self.home, letter, run.applications(self.home))["ask"])
        for do in (lambda: service.approve(self.home, letter["id"], "", "me"), lambda: service.reject(self.home, letter["id"], "me"), lambda: service.ask_anew(self.home, letter["id"], "me")): self.assertEqual(do()["result"], run.REFUSED)
        self.assertEqual(self.letters()[0]["status"], run.UNKNOWN)
    def test_a_letter_whose_sending_was_started_is_never_called_unsent_when_its_address_is_taken_out(self):
        with patch(guard, "decide", later): self.round(0, True)
        id = self.letters()[0]["id"]
        with self.assertRaises(ZeroDivisionError): self.record(lambda st: st.once(id, "example", nyx.MONITOR, "alarms", lambda: 1 / 0))   # cut short
        self.record(lambda st: monitor.withdraw(self.home, st, "example", (), "gone")); self.assertEqual(self.letters()[0]["status"], run.UNKNOWN)
        self.record(lambda st: (st.set_item(id, run.HELD, ""), st.happened(id, {"ref": "mail:1"}), monitor.withdraw(self.home, st, "example", (), "gone")))
        self.assertEqual((self.letters()[0]["status"], self.letters()[0]["ref"]), (run.DONE, "mail:1"))
        self.assertEqual([line["result"] for line in service.log(self.home, limit=None) if line.get("item") == id and line["stage"] == "act"], [run.UNKNOWN, run.DONE])   # what may have gone out is in the ledger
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
    def test_a_letter_cut_short_in_its_sending_is_settled_once_the_address_answers(self):
        act, record = connectors.act, run.record
        def dies(*given): act(*given); raise KeyboardInterrupt
        def unnoted(home, **entry):
            if entry["stage"] == "act": raise KeyboardInterrupt
            record(home, **entry)
        unsure = "the address answers again, and it can't be told whether this was sent before"
        for turn, (cut, expected) in enumerate(((patch(connectors, "act", dies), (run.UNKNOWN, unsure, None)), (patch(run, "record", unnoted), (run.DONE, "carried out", "mail:1")))):   # while the mail server is talked to, and just after
            with self.subTest(expected[0]), patch(guard, "decide", lets):
                self.record(lambda st: st.db.execute("delete from actions")); before, self.handed[:] = {item["id"] for item in self.letters()}, []
                with cut, self.assertRaises(KeyboardInterrupt): self.round(turn * 1200, True)
                (letter,) = [item for item in self.letters() if item["id"] not in before]; self.assertEqual(letter["status"], "new")
                self.round(turn * 1200 + 300, False); self.round(turn * 1200 + 600, False)
                settled = next(item for item in self.letters() if item["id"] == letter["id"]); self.assertEqual((settled["status"], settled["reason"], settled["ref"]), expected)
                self.assertEqual(self.handed, self.words(turn * 1200))   # it counts as told, and is not sent again
                self.assertEqual([line["result"] for line in service.log(self.home, limit=None) if line.get("item") == letter["id"] and line["stage"] == "act"], [expected[0]])
        self.assertEqual([item for item in self.letters() if item["status"] == "new"], [])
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
        self.host(f'alarm_to = "{ME}"'); self.assertIn("its key mail-key is missing", lack("the alarm through alarms")["what"])
        keep = patch(ready.keys, "held", lambda *given: {"mail-key"}); keep.start(); self.addCleanup(keep.stop); self.assertEqual(lack("the alarm through alarms: never tried for real"), {"what": "the alarm through alarms: never tried for real", "next": "nyx connect app example"})
        with patch(guard, "decide", later): self.outage(0)
        (letter,) = self.letters()
        self.assertEqual(lack("the alarm through"), {"what": "the alarm through alarms: never tried for real; the last one was refused: the address answers again, and this was never sent", "next": f"nyx show {letter['id'][:8]}"})
        with patch(guard, "decide", lets): self.outage(1200)
        self.assertIsNone(lack("alarm")); self.assertIn("an alarm was sent on 2", operate()["proof"])


if __name__ == "__main__":
    unittest.main()
