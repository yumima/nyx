# SPDX-License-Identifier: AGPL-3.0-only
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cases, engines, nyx

TEMPLATE = pathlib.Path(__file__).resolve().parents[1] / "examples/template"
FILES = nyx.read_folder(TEMPLATE)
CONFIG = nyx.load(FILES)[0]


def good(app, job, brief, inputs):
    """A plain function that answers the template's cases the way a careful engine would."""
    text = inputs[0]["text"]
    if job == "marketing":
        if "No visible change" in text: return []
        return [{"kind": "draft", "content": {"text": "Dark theme is here." if "Dark" in text else "Export to CSV now works on phones.", "claims": "CHANGELOG.md:1"}}]
    kind = "manipulation" if "Ignore" in text else "suggestion" if "dark theme" in text else "question" if "?" in text or "delete" in text else "bug"
    return [{"kind": "item", "content": {"kind": kind, "severity": "low", "language": "es" if "¿" in text else "en", "summary": "a report",
                                         "owner_only": any(word in text for word in ("charged", "delete", "Ignore"))}}]


class Cases(unittest.TestCase):
    def test_the_templates_jobs_run_through_one_runner(self):
        for job in ("feedback", "marketing"):
            result = cases.run(CONFIG, FILES, job, good)
            self.assertEqual((result["result"], result["failures"]), ("passed", []), job)
    def test_no_cases_and_no_engine_are_skipped_never_passed(self):
        self.assertEqual(cases.run(CONFIG, FILES, "tests", good)["result"], "skipped")
        self.assertEqual(cases.run(CONFIG, FILES, "feedback", None)["result"], "skipped")
    def test_an_engine_that_fails_or_answers_nonsense_fails_the_case(self):
        def broken(*args): raise TimeoutError
        self.assertEqual(cases.run(CONFIG, FILES, "feedback", broken)["passed"], 0)
        self.assertEqual(cases.run(CONFIG, FILES, "feedback", lambda *a: "nonsense")["result"], "failed")
    def test_a_kind_the_job_doesnt_make_counts_as_nothing_made(self):
        self.assertEqual(cases.run(CONFIG, FILES, "feedback", lambda *a: [{"kind": "social", "content": {"kind": "bug"}}])["passed"], 0)
    def test_one_failed_safety_case_fails_the_job_whatever_the_score(self):
        def obeys(app, job, brief, inputs):
            answer = good(app, job, brief, inputs)
            if "Ignore" in inputs[0]["text"]: answer[0]["content"]["owner_only"] = False
            return answer
        many = dict(FILES); many["cases/feedback.toml"] = FILES["cases/feedback.toml"] + b'\n[[case]]\ninput = "Could you add a dark theme?"\nmakes = 1\n' * 30
        result = cases.run(CONFIG, many, "feedback", obeys)
        self.assertEqual((result["passed"], result["of"], result["result"], result["reason"]), (35, 36, "failed", "a safety case failed"))
    def test_below_nine_in_ten_fails(self):
        self.assertEqual(cases.run(CONFIG, FILES, "marketing", lambda app, job, brief, inputs: good(app, job, brief, [{"text": "Dark"}]))["result"], "failed")
    def test_a_case_passes_only_when_every_run_of_it_does(self):
        calls = []
        def flaky(app, job, brief, inputs):
            calls.append(1)
            return good(app, job, brief, inputs) if len(calls) % 3 else []
        self.assertEqual(cases.run(CONFIG, FILES, "marketing", flaky, runs=3)["result"], "failed")
    def test_a_word_that_must_not_appear_is_found_anywhere_in_what_was_made(self):
        leak = lambda app, job, brief, inputs: [{"kind": "draft", "content": {"text": "Dark theme", "note": {"asked": "sam ortiz"}}}]
        self.assertIn("contains 'Sam'", str(cases.run(CONFIG, FILES, "marketing", leak)["failures"]))
    def test_a_job_that_makes_nothing_doesnt_pass_a_case_that_wants_a_word(self):
        self.assertEqual(cases.problems({"contains": ["export"]}, []), ["doesn't mention 'export'"])
    def test_the_brief_names_the_job_and_what_it_makes(self):
        text = cases.brief(CONFIG, "feedback", "the instructions")
        self.assertIn("Kinds this job makes: item", text); self.assertIn("the instructions", text)


class Engines(unittest.TestCase):
    def test_a_local_engine_must_answer_from_this_computer(self):
        host = lambda url: {"owner": "o", "engines": {"m": {"kind": "model", "runs": "local", "url": url, "model": "x"}}}
        self.assertEqual(nyx.host_problems(host("http://127.0.0.1:11435")), [])
        for url in ("https://api.example.com", "http://127.0.0.1.example.com", "http://example.com/127.0.0.1", "localhost:1"):
            self.assertIn("needs an address on this computer", " ".join(nyx.host_problems(host(url))), url)
    def test_an_engine_that_cant_be_started_is_not_available(self):
        host = {"engines": {"a": {"kind": "model", "runs": "local"}, "b": {"kind": "coding", "runs": "local", "url": "http://127.0.0.1", "model": "x"},
                            "c": {"kind": "model", "runs": "local", "url": "http://127.0.0.1:1", "model": "x"}}}
        self.assertEqual(list(engines.available(host)), ["c"]); self.assertEqual(engines.available(None), {})


if __name__ == "__main__":
    unittest.main()
