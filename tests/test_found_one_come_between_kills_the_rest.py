# SPDX-License-Identifier: AGPL-3.0-only
"""A program that is being started while Nyx is ended has every other one killed at once, though engines.over promises that
each is asked to end and made to only a little later: what was ending in good order never gets to."""
import pathlib, signal, subprocess, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines

ORDERLY = "trap 'sleep 1; exit 7' TERM; echo; while :; do sleep 0.1; done"   # asked to end, it needs a second for it, and says 7


class OneComeBetween(unittest.TestCase):
    def test_what_was_asked_to_end_keeps_its_time_when_another_comes_between(self):
        self.addCleanup(engines.OVER.clear)
        orderly = engines.started(["bash", "-c", ORDERLY], stdout=subprocess.PIPE)
        self.addCleanup(orderly.stdout.close); self.addCleanup(orderly.wait); self.addCleanup(orderly.kill)
        orderly.stdout.readline()   # its trap is set
        real, made = subprocess.Popen, []

        def between(*words, **how):
            """Nyx is ended just as this program was made, before it is noted as started."""
            if made:   # what is started to end the others, such as `ps` where there is no /proc
                return real(*words, **how)
            made.append(real(*words, **how))
            self.addCleanup(made[0].wait); self.addCleanup(made[0].kill)
            self.addCleanup(engines.over().cancel)
            return made[0]

        with unittest.mock.patch.object(engines.subprocess, "Popen", between):
            engines.started(["sleep", "60"])
        self.assertEqual(made[0].wait(5), -signal.SIGKILL)   # the one that came between is ended where it is started
        self.assertEqual(orderly.wait(5), 7, "it was killed at once, while it was ending as it was asked to")


if __name__ == "__main__":
    unittest.main()
