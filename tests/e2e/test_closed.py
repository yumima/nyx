# SPDX-License-Identifier: AGPL-3.0-only
"""The closed world is closed: what no stand-in answers for is refused and written down, also from a sealed program."""
import pathlib, subprocess, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import world

ASK = "import urllib.request, sys; urllib.request.urlopen(sys.argv[1], timeout=5)"


class Closed(world.World):
    def test_an_address_with_no_stand_in_is_refused_and_written_down(self):
        for address in ("https://example.org/", "http://192.0.2.1/"):
            with self.subTest(address=address):
                self.assertNotEqual(subprocess.run([sys.executable, "-c", ASK, address], env=self.env, capture_output=True).returncode, 0); self.assertIn(address.split("/")[2], self.strays.read_text())
        self.strays.write_text("")   # these were the test's own
    def test_a_sealed_program_reaches_its_stand_in_and_no_other_address(self):
        code = ("import seal, sys; ask = lambda host, there: seal.run(['python3', '-c', sys.argv[1], f'https://{there}/api/v1/instance'], b'', '/', host=(host, 443))\n"
                "ask('social.example', 'social.example'); print('reached')\n"
                "try: ask('social.example', 'bsky.social')\nexcept Exception: print('refused')")
        done = subprocess.run([sys.executable, "-c", code, ASK], env={**self.env, "PYTHONPATH": f"{self.env['PYTHONPATH']}:{world.ROOT}"}, capture_output=True, text=True); self.assertEqual(done.stdout, "reached\nrefused\n", done.stderr)
        self.assertIn("a sealed program asked", self.strays.read_text()); self.strays.write_text("")
    def test_git_and_the_code_hosts_program_reach_nothing_outside(self):
        for words in (["git", "ls-remote", "https://social.example/me/shop"], ["git", "ls-remote", "ssh://example.org/me/shop"], ["gh", "api", "user"]):
            self.assertNotEqual(subprocess.run(words, env=self.env, capture_output=True).returncode, 0, words)
        self.assertIn("gh api user", self.strays.read_text()); self.strays.write_text("")


if __name__ == "__main__":
    unittest.main()
