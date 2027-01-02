# SPDX-License-Identifier: AGPL-3.0-only
"""Python 3.11 reads an f-string more strictly than 3.12 does: what stands in its braces holds neither the quote it is written with, nor a backslash or a comment. Told here, so that it isn't found out only where 3.11 runs."""
import io, pathlib, sys, tokenize, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
STRICT = (r"""f'{a['b']}'""", r"""f'{f'x'}'""", r'''f"{f'\n'}"''', "f'''{\na # b\n}'''", r"""f'{x["a"]}{y['b']}'""", r'''f"{'a' if x else f"b"}"''', r"""f'{"\n".join(x)}'""", r"""f'{f"{'a'}"}'""")
READ = (r"""f'{a["b"]}\n'""", r"""f'''{f'{b}'}'''""", r"""'\n' + f'{a}'""", r"""f'{x["a"]}' 'b'""", r"""f'''{x['a']}'''""", r"""f'{x:>{y}}' + f'{z}'""")


def strict(text):
    """The lines that Python 3.11 can't read for that."""
    found, within = [], []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        name = tokenize.tok_name[token.type]
        around = within[:-1] if name in ("FSTRING_MIDDLE", "FSTRING_END") else within
        if around and (any(quote in token.string for quote in around) or "\\" in token.string or name == "COMMENT"): found.append(token.start[0])
        if name == "FSTRING_START": within.append(token.string.lstrip("rRfF"))
        elif name == "FSTRING_END": within.pop()
    return found


@unittest.skipIf(sys.version_info < (3, 12), "3.11 tells it by itself")
class Oldest(unittest.TestCase):
    def test_every_file_can_be_read_by_the_oldest_python_nyx_runs_on(self):
        for path in sorted({*ROOT.glob("*.py"), *ROOT.glob("network/*.py"), *ROOT.glob("tests/**/*.py")}): self.assertEqual(strict(path.read_text(encoding="utf-8")), [], path.name)
    def test_what_it_looks_for_is_found(self):
        for text in STRICT: self.assertTrue(strict(text + "\n"), text)
        for text in READ: self.assertEqual(strict(text + "\n"), [], text)


if __name__ == "__main__": unittest.main()
