# SPDX-License-Identifier: AGPL-3.0-only
"""What the documents name is there: each file, each command and option of nyx, and each heading a link leads to."""
import collections, pathlib, posixpath, re, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import nyx

EXAMPLES = {"one.py"}               # a file of an application in an example of the design
OTHERS = {"docs/RESEARCH.md"}       # it names files that others have


def pieces(text):
    """A document's lines as (number, its pieces of code, its prose, whether it stands in a block of code)."""
    inside = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            inside = not inside
        elif inside:
            yield number, [re.split(r"\s#", line, maxsplit=1)[0].strip()], "", True
        else:
            yield number, re.findall(r"`([^`]+)`", line), re.sub(r"`[^`]*`", "`", line), False


def headings(text):
    """The names a code host gives a document's headings."""
    found, seen, inside = set(), collections.Counter(), False
    for line in text.splitlines():
        inside ^= line.lstrip().startswith("```")
        if inside or not (head := re.match(r"#{1,6}\s+(.*?)\s*#*$", line)):
            continue
        words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", head[1]).lower()
        name = "".join(one for one in words if one.isalnum() or one in " -_").replace(" ", "-")
        found.add(name + (f"-{seen[name]}" if seen[name] else ""))
        seen[name] += 1
    return found


def commands(help):
    """{command: the text of its lines} as `nyx help` lists them."""
    found, last = {}, []
    for line in help.splitlines():
        if line.startswith("  nyx "):
            forms = [one.strip().removeprefix("nyx ").split() for one in re.split(r"\s{3,}", line.strip(), maxsplit=1)[0].split(" | ")]
            last = [one[0] for one in forms if one and re.fullmatch(r"[a-z]+", one[0])] or last
        elif not line.startswith("   "):
            last = []
        for name in last:
            found[name] = found.get(name, "") + line + "\n"
    return found


def wrong(documents, files, help):
    """What these documents, {path: text}, name that is not there: ["<file>:<line>: <what>"]."""
    known, found = commands(help), []
    places = set(files) | {"/".join(one.split("/")[:deep]) for one in files for deep in range(1, one.count("/") + 1)} | {"."}
    tops, bare = {one.split("/")[0] for one in files if "/" in one}, {posixpath.basename(one) for one in files}
    for path, text in documents.items():
        def say(what):
            found.append(f"{path}:{number}: {what}")
        for number, code, prose, block in pieces(text):
            for target in re.findall(r"\]\(([^)\s]+)[^)]*\)", prose):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                place, _, name = target.partition("#")
                there = posixpath.normpath(posixpath.join(posixpath.dirname(path), place)) if place else path
                if place and there not in places:
                    say(f"no file {target}")
                elif name and there in documents and name not in headings(documents[there]):
                    say(f"no heading {target}")
            for piece in code:
                for typed in re.finditer(r"(?:^|&& |; |\| )(?:python3 nyx\.py|nyx) ([a-z]+)\b([^|&;]*)" if block else r"^(?:python3 nyx\.py|nyx) ([a-z]+)\b([^|&;]*)", piece):
                    word, rest = typed[1], typed[2]
                    if f"nyx {word}" == nyx.MONITOR and not rest.strip():   # the name Nyx's own findings stand under
                        continue
                    if word not in known and word != "help":
                        say(f"no command nyx {word}")
                        continue
                    for option in re.findall(r"(?<!\S)\[?(--[a-z][a-z-]*)", rest):
                        if option not in re.findall(r"--[a-z][a-z-]*", known.get(word, "")) and not (option == "--json" and word in nyx.QUERIES):
                            say(f"no option {option} of nyx {word}")
                if path in OTHERS:
                    continue
                for word in piece.split():
                    word = word.strip(",.;:()'\"")
                    if word.startswith(".nyx/") or word in EXAMPLES or re.search(r"[*<>{}…]", word):
                        continue
                    if "/" in word and word.split("/")[0] in tops and posixpath.normpath(word) not in places:
                        say(f"no file {word}")
                    elif re.fullmatch(r"[\w-]+\.py|[A-Z_]+\.md", word) and word not in bare:
                        say(f"no file {word}")
    return found


HELP = """What it is.

  nyx run [--once]       run the jobs
                         --quiet says less
  nyx show <id> | nyx status   what there is
"""
FILES = {"README.md", "nyx.py", "docs/DESIGN.md", "docs/pictures/one.png", "tests/test_a.py"}


class Rules(unittest.TestCase):
    def tell(self, text, path="README.md", **others): return wrong({path: text, **{f"docs/{name}.md": each for name, each in others.items()}}, FILES, HELP)
    def test_a_file_that_is_not_there(self):
        self.assertEqual(self.tell("one\n\n`tests/gone.py` and `tests/test_a.py`, `gone.py`, `GONE.md`"), ["README.md:3: no file tests/gone.py", "README.md:3: no file gone.py", "README.md:3: no file GONE.md"])
    def test_a_command_that_is_not_there_in_a_block_too(self):
        self.assertEqual(self.tell("`nyx walk`\n```sh\npython3 nyx.py fly   # nyx swim\nnyx status && nyx hop\n```\n"), ["README.md:1: no command nyx walk", "README.md:3: no command nyx fly", "README.md:4: no command nyx hop"])
    def test_an_option_of_another_command(self):
        self.assertEqual(self.tell("`nyx run --once --quiet`\n`nyx show <id> --once`\n`nyx run --json`"), ["README.md:2: no option --once of nyx show", "README.md:3: no option --json of nyx run"])
    def test_a_link_to_a_file_or_a_heading_that_is_not_there(self):
        self.assertEqual(self.tell("# Here\n[a](docs/GONE.md) [b](#there) [c](docs/DESIGN.md#there) [d](#here)", DESIGN="# Other\n"), ["README.md:2: no file docs/GONE.md", "README.md:2: no heading #there", "README.md:2: no heading docs/DESIGN.md#there"])
    def test_a_heading_within_a_block_is_none(self): self.assertEqual(self.tell("```\n# Here\n```\n[a](#here)"), ["README.md:4: no heading #here"])
    def test_a_document_in_which_all_is_right(self):
        right = ("# The `nyx` way: 1, 2\n## Again\n## Again\n![p](docs/pictures/one.png) [out](https://example.com/gone.md) [a](#the-nyx-way-1-2) [b](#again-1) [c](docs/DESIGN.md) `[no](link)`\n"
                 "`.nyx/jobs/gone.md` `host.toml` `docs/*.md` `one.py` `nyx` `nyx monitor` `nyx help` `nyx status --json` `docs/pictures/`\n```sh\nnyx run --once   # tests/gone.py\n```\nnyx walk is prose")
        self.assertEqual(self.tell(right, DESIGN="[up](../README.md#again)"), [])
    def test_the_research_may_name_what_others_have_and_no_command_that_is_not_there(self):
        self.assertEqual(self.tell("`WORKFLOW.md` `tests/theirs.py`\n`nyx walk`", path="docs/RESEARCH.md"), ["docs/RESEARCH.md:2: no command nyx walk"])
    def test_what_is_empty_or_never_closed_raises_nothing(self): self.assertEqual((self.tell(""), self.tell("```\nnyx run")), ([], []))


class Documents(unittest.TestCase):
    def test_all_that_the_documents_name_is_there(self):
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True)
        if listed.returncode:
            self.skipTest("not a git checkout")
        files = {one for one in listed.stdout.splitlines() if (ROOT / one).exists()}
        documents = {one: (ROOT / one).read_text() for one in sorted(files) if one in ("README.md", "CLAUDE.md") or re.fullmatch(r"docs/[^/]+\.md", one)}
        self.assertIn("docs/DESIGN.md", documents)
        found = wrong(documents, files, nyx.__doc__)
        self.assertEqual(found, [], "\n".join(found))


if __name__ == "__main__":
    unittest.main()
