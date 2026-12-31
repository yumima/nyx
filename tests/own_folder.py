# SPDX-License-Identifier: AGPL-3.0-only
"""One folder for all that a run of the tests writes. Who runs them removes it at the end; a run that was killed can't, so the next one does: whoever holds no lock on its folder is gone."""
import contextlib, fcntl, os, pathlib, shutil, tempfile


@contextlib.contextmanager
def of_a_run(prefix, top=None):
    """A folder for this run, named with this prefix, once those of earlier runs that ended without removing theirs are gone."""
    top = pathlib.Path(top or tempfile.gettempdir())
    for left in top.glob(prefix + "*"):
        with contextlib.suppress(OSError):
            if left.is_symlink() or left.stat().st_uid != os.getuid(): continue
            with open(left / "held") as held:   # a folder without it is none of ours, or is just being made
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB); shutil.rmtree(left, ignore_errors=True)
    folder = pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir=top))
    try:
        with open(folder / "making", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX); os.rename(folder / "making", folder / "held"); yield folder   # never seen without its lock
    finally: shutil.rmtree(folder, ignore_errors=True)
