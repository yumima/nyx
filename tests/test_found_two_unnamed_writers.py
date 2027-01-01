# SPDX-License-Identifier: AGPL-3.0-only
"""Two people whose names the network did not tell are taken for one: only the first of them hears that what they wrote of is mended."""
import pathlib, sys, unittest
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import hearing, run, service
import test_hearing, test_network


class Unnamed(test_hearing.Hearing):
    def account(self, name="shop"):
        """The same as the one it stands for, with an account at X."""
        application = run.applications(self.home)[name]; called, files, wrong = service.account_files(application.files, "x", "https://api.x.com/@shop"); self.assertEqual(wrong, "")
        commit, wrong = service.draft_branch(*application.settled, files, service.ACCOUNT_BRANCH + called, "an account", application.files); self.assertTrue(commit, wrong)
        return called
    def sensed(self, job="feedback"):
        """What Nyx's own connector for X reads, where the network names the writer of the last post alone."""
        net = test_network.Network("ask"); net.setUp(); self.addCleanup(net.doCleanups)
        net.answers |= {("GET", "/2/users/me"): {"data": {"id": "100", "username": "shop"}},
                        ("GET", "/2/users/100/mentions"): {"data": [{"id": "11", "author_id": "7", "text": "The export does nothing on my phone"}, {"id": "12", "author_id": "8", "text": "No export since Monday"}, {"id": "13", "author_id": "9", "text": "The export button does nothing"}],
                                                           "includes": {"users": [{"id": "9", "username": "ann"}]}}}
        items = net.ask("x", {"do": "read", "location": net.root + "/@shop"})["items"]; self.assertEqual([one["id"] for one in items], ["11", "12", "13"])
        return [{**one, "id": f"{self.called}-mentions/{one['id']}"} for one in items]
    def test_each_of_two_people_without_a_known_name_hears_that_it_is_mended(self):
        self.story(); self.live(); hearing.look(self.home, "shop")
        self.assertEqual({one["content"]["reply_to"] for one in self.words()}, {"11", "12", "13"})   # three writers, by the network's own numbers: a name that is unknown says nothing of who it is


for name in dir(test_hearing.Hearing):   # its stand-ins are wanted here, not its tests
    if name.startswith("test_"): setattr(Unnamed, name, None)


if __name__ == "__main__": unittest.main()
