# SPDX-License-Identifier: AGPL-3.0-only
"""A task whose words name guard.py or .nyx/ in a language written without spaces gets no note that it touches the guard: the letters around the path are taken as part of it."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import run, suggest
import test_needs

GUARDED = "It touches the guard, the limits or .nyx, or what else guards the application."


class GuardNamedWithoutSpaces(test_needs.Kept):
    def beside(self, id, spec):
        item = self.keep(id, "item", {"title": f"plan {id}", "files": ["a.py"], "spec": spec}, run.WAITING, job="notes")
        application = run.applications(self.home)["example"]
        return self.record(lambda st: suggest.careful(self.home, st, application, item))

    def test_a_guarded_path_is_noted_whatever_letters_stand_around_it(self):
        self.assertEqual(self.beside("p1", "Then change guard.py too."), [GUARDED])   # with spaces around it, it is noted
        self.assertEqual(self.beside("p2", "Then change a.py too."), [])
        for id, spec in (("p3", "然后修改guard.py的规则。"), ("p4", "然后修改.nyx/app.toml的设置。")):
            with self.subTest(spec=spec):
                self.assertEqual(self.beside(id, spec), [GUARDED])


if __name__ == "__main__":
    unittest.main()
