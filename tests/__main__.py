# SPDX-License-Identifier: AGPL-3.0-only
"""Every test of tests/, a file at a time in a program of its own and a few files beside one another: python3 tests.
The same tests as `python3 -m unittest discover tests`, in a fifth of the time. What failed is told as unittest tells it.
With --system, only those whose outcome depends on the system they run on: programs and signals, sockets, rights and
links of files, the seal, the keys, the window, the service and the installer. The others say the same everywhere, so they are run where a change is made."""
import ast, concurrent.futures, os, pathlib, re, subprocess, sys, tempfile, time
HERE = pathlib.Path(__file__).resolve().parent
sys.path.append(str(HERE)); import own_folder
LIVE = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK")   # the ways to the person's live session, which no test has
ALONE = f"import sys; sys.path.insert(0, {str(HERE)!r}); import test_0_plain_git, unittest; unittest.main(module=None)"   # what holds for every test is set there, for one file as for all
LONGEST = 600   # seconds the tests of one file may take
PLAIN = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}   # the person's own git settings, a name or a signature on each commit, are no part of a test: what test_0_plain_git.py says where all run in one program
BESIDE = 6      # files at once: tests that send signals and wait for clocks need room beside them


TOUCHES = re.compile(r"\bMAC\b|sys\.platform|darwin|\bSIG[A-Z]{3,4}\b|killpg|os\.kill\b|/proc/|install\.sh|systemctl|launchctl|chmod|chown|symlink|Popen|\bsocket\b|busy\(\)|seal\.(?:room|available)|\bkeys\.(?:get|put|drop)\b")


def of_system(path, root=HERE.parent):
    """The tests of this file that depend on the system, by name; None for every one: the file is that of a part of Nyx that is written anew for a system."""
    part = root / f"{path.stem.removeprefix('test_')}.py"
    if part.is_file() and re.search(r"^MAC = ", part.read_text(encoding="utf-8"), re.M): return None
    text, found = path.read_text(encoding="utf-8"), []
    touches = lambda node: TOUCHES.search("\n".join(text.splitlines()[min([node.lineno, *(one.lineno for one in node.decorator_list)]) - 1:node.end_lineno]))
    for case in (node for node in ast.parse(text).body if isinstance(node, ast.ClassDef)):
        parts = [node for node in case.body if isinstance(node, ast.FunctionDef)]; tests = [node for node in parts if node.name.startswith("test")]
        shared = any(touches(node) for node in parts if node not in tests)   # its set-up, or what its tests are helped by
        found += [f"{path.stem}.{case.name}.{node.name}" for node in tests if shared or touches(node)]
    return found


def one(path, names=None, folder=None, held=()):
    with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as own:   # the owner's Nyx is no part of a test: one that names no home has an empty one here
        return ran(path, names, {"TMPDIR": own, "NYX_CONFIG": f"{own}/config", "NYX_DATA": f"{own}/data", "NYX_OWNERS": os.environ.get("NYX_CONFIG", "~/.config/nyx")}, held)   # test_public.py alone reads the last: the names that may not be here


def ran(path, names, own, held=()):
    try: done = subprocess.run([sys.executable, "-c", ALONE, *(names or ("discover", "-s", str(HERE), "-p", path.name))], cwd=HERE.parent, env={**{name: value for name, value in os.environ.items() if name not in LIVE}, **PLAIN, **own}, pass_fds=held, capture_output=True, text=True, errors="replace", timeout=LONGEST)
    except subprocess.TimeoutExpired: return path.name, None, f"ERROR: {path.name}\nit didn't end in {LONGEST} seconds\n"
    return path.name, done.returncode, done.stderr


def main(system=False):
    began, files = time.monotonic(), sorted(HERE.glob("test*.py"), key=lambda path: -path.stat().st_size)   # the longest first, so none is left for the end
    named = {path: of_system(path) if system else None for path in files}; files = [path for path in files if named[path] != []]
    with own_folder.of_a_run("nyx-tests-run.") as (folder, held), concurrent.futures.ThreadPoolExecutor(min(BESIDE, os.cpu_count() or 1)) as beside:
        ended = []
        for told in concurrent.futures.as_completed([beside.submit(one, path, named[path], folder, (held,)) for path in files]):
            ended.append(told.result())
            if os.environ.get("NYX_TESTS_SHOWN"): print(f"{len(ended)} of {len(files)} files", flush=True)   # for `nyx update`, which shows it; whoever else reads these tests is told only how they ended
    count = lambda pattern, said: sum(map(int, re.findall(pattern, said, re.M)[-1:]))
    wrong = [(name, said) for name, code, said in ended if code != 0 and not (code == 5 and count(r"skipped=(\d+)", said))]   # 5: Python's word for "no test ran"; where all were skipped, that is said
    for name, said in sorted(wrong): print(f"{said}\n{name} FAILED\n", file=sys.stderr)
    ran, skipped = (sum(count(pattern, said) for _, _, said in ended) for pattern in (r"^Ran (\d+) test", r"skipped=(\d+)"))
    print(f"Ran {ran} tests of {len(files)} files in {time.monotonic() - began:.0f}s: {len(wrong)} files failed, {skipped} tests skipped\n" + ("FAILED" if wrong or not files else "OK"), file=sys.stderr)
    return 1 if wrong or not files else 0


if __name__ == "__main__":
    sys.exit(main("--system" in sys.argv[1:]))
