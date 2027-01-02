# SPDX-License-Identifier: AGPL-3.0-only
"""A module gives each of its names once: the second would take the place of the first without a word, as when two changes are joined that each brought one."""
import ast, collections, pathlib, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def twice(text):
    """The names that the module `text` binds more than once at its top, where neither stands below an `if` or a `try`."""
    found = collections.Counter()
    for one in ast.parse(text).body:
        if isinstance(one, (ast.FunctionDef, ast.ClassDef)): found[one.name] += 1
        elif isinstance(one, (ast.Assign, ast.AnnAssign)):
            found.update(name.id for target in (one.targets if isinstance(one, ast.Assign) else [one.target]) for name in ast.walk(target) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store))
    return sorted(name for name, count in found.items() if count > 1)


class NamesOnce(unittest.TestCase):
    def test_no_module_gives_a_name_twice(self):
        files = [*ROOT.glob("*.py"), *ROOT.glob("network/*.py")]; self.assertGreater(len(files), 30)
        self.assertEqual({path.name: twice(path.read_text(encoding="utf-8")) for path in files if twice(path.read_text(encoding="utf-8"))}, {})
    def test_a_name_given_twice_is_found(self):
        self.assertEqual(twice("A = 1\nB, C = 2, 3\ndef C(): pass\nif A: D = 1\nelse: D = 2\nA = 4\n"), ["A", "C"])


if __name__ == "__main__": unittest.main()
