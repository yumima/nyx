# SPDX-License-Identifier: AGPL-3.0-only
"""Every file can be read by Python 3.11, whichever Python runs the tests: a later one takes f-strings that 3.11 refuses."""
import io, pathlib, subprocess, sys, tokenize, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]


def refused(text):
    """The lines of f-strings that Python 3.11 can't read: inside braces their own quote again, a backslash or a comment."""
    found, open_ = [], []   # of each f-string that is open: [its quote, how many braces are open in it]
    for one in tokenize.generate_tokens(io.StringIO(text).readline):
        name = tokenize.tok_name[one.type]
        inside = [quote for quote, braces in open_ if braces]
        if name in ("STRING", "FSTRING_START") and any(quote in one.string for quote in inside) or inside and (name == "COMMENT" or name in ("STRING", "FSTRING_MIDDLE") and "\\" in one.string):
            found.append(one.start[0])
        if name == "FSTRING_START":
            open_.append([one.string.lstrip("rRfF"), 0])
        elif name == "FSTRING_END":
            open_.pop()
        elif open_ and name == "OP" and one.string in "{}":
            open_[-1][1] += 1 if one.string == "{" else -1
    return found


@unittest.skipIf(sys.version_info < (3, 12), "this Python refuses them itself")
class Python311(unittest.TestCase):
    def test_what_python_311_refuses_is_found(self):
        for text in ("""f'{f'a'}'""", """f'{x["a"]}{y['b']}'""", """f"{'a' if x else f"b"}\"""", """f'{"\\n".join(x)}'""", """f'{f"{'a'}"}'"""): self.assertEqual(refused(text + "\n"), [1], text)
        for text in ("""f'{f"a"}\\n'""", """f'{x["a"]}' 'b'""", """f'''{x['a']}'''""", """f'{x:>{y}}' + f'{z}'"""): self.assertEqual(refused(text + "\n"), [], text)
    def test_every_file_can_be_read_by_python_311(self):
        files = [one for one in subprocess.run(["git", "-C", str(ROOT), "ls-files", "*.py"], check=True, capture_output=True, text=True).stdout.split()]; self.assertGreater(len(files), 50)
        self.assertEqual({one: lines for one in files if (lines := refused((ROOT / one).read_text()))}, {})


if __name__ == "__main__":
    unittest.main()
