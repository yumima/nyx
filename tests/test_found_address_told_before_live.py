# SPDX-License-Identifier: AGPL-3.0-only
"""A job that posts is told that people use the application at its address though nothing is live there: deploy.told reads the address the owner named and never what came of putting it live."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import deploy, run
import test_deploy


class ToldBeforeLive(test_deploy.Deploy):
    def told(self):
        config = run.applications(self.home)["example"].config
        return deploy.told(self.home, {**config, "outputs": {**config.get("outputs", {}), "posts": {}}}, {"makes": ["posts"]})

    def test_an_address_where_nothing_went_live_is_not_told_as_one_people_use(self):
        self.assertEqual(self.up("echo no such host; exit 3")["result"], run.DONE)
        self.assertEqual(self.go()["result"], deploy.FAILED)   # the only time it was tried, and it failed
        self.assertIsNone(self.stands()["live"])
        self.assertNotIn(test_deploy.URL, self.told(), "nothing is live, and a post may link there all the same")
        self.up(); self.assertEqual(self.go()["result"], deploy.LIVE)
        self.assertIn(test_deploy.URL, self.told())   # once it is live, it is told


for name in [name for name in dir(ToldBeforeLive) if name.startswith("test") and name not in vars(ToldBeforeLive)]: setattr(ToldBeforeLive, name, None)   # those of the class it stands on run there
if __name__ == "__main__": unittest.main()
