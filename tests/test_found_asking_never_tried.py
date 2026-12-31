# SPDX-License-Identifier: AGPL-3.0-only
"""Of two askings, one the engine never got, because it failed on the one before it, counts as tried at once and is not given to its job."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import engines, run, service
import test_again


class NeverTried(test_again.Base):
    def test_an_asking_behind_one_the_engine_failed_on_is_still_given_to_the_job(self):
        for words in ("a first thing", "a second thing"):
            self.assertEqual(service.ask(self.home, "example", "plan", words, "the-owner")["result"], "asked")
        given = []
        def fails_once(app, job, brief, inputs):
            given.append(inputs[0]["id"])
            if len(given) == 1:
                raise engines.Failed("the model answered 503")
            return [{"kind": "item", "content": {"title": "a plan"}}]
        for _ in range(2):   # two looks, a minute apart in the loop
            run.at_once(self.home, "example", {"plain": fails_once})
        self.assertEqual(len(given), 2, "the second asking was never given to the engine, and is taken for tried")
        self.assertEqual(sorted(one["state"] for one in service.asks(self.home)), ["done", "waiting"])   # the one that failed stays for the job's own schedule


if __name__ == "__main__":
    unittest.main()
