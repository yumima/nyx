# SPDX-License-Identifier: AGPL-3.0-only
"""One folder for all that a run of the tests writes. Who runs them removes it at the end; a run that was killed can't, so the next one does.
Its lock says whether it is in use: each program of the run is given it too, so a folder is in use until the last of them has ended."""
import contextlib, fcntl, os, pathlib, shutil, tempfile, time
MADE = 3600   # seconds after which a folder without a lock is one that was never finished, not one that is just being made


def gone(folder):
    """Remove a folder and all in it, its lock last, so that one cut short is still known. A test may have taken the rights to a folder away: they are given back first."""
    for top, folders, _ in os.walk(folder):
        for one in (os.path.join(top, name) for name in folders):
            if not os.path.islink(one):
                with contextlib.suppress(OSError): os.chmod(one, 0o700)
    for one in folder.iterdir():
        if one.name != "held": shutil.rmtree(one, ignore_errors=True) if one.is_dir() and not one.is_symlink() else one.unlink()
    shutil.rmtree(folder, ignore_errors=True)


@contextlib.contextmanager
def of_a_run(prefix, top=None):
    """(A folder for this run, named with this prefix, the number of its open lock, for each program of the run), once the folders of earlier runs that are in no use are gone."""
    top = pathlib.Path(top or tempfile.gettempdir())
    for left in top.glob(prefix + "*"):
        with contextlib.suppress(OSError):
            if left.is_symlink() or left.stat().st_uid != os.getuid(): continue
            if not (left / "held").exists():
                if left.stat().st_mtime < time.time() - MADE: gone(left)
                continue
            with open(left / "held") as held: fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB); gone(left)
    folder = pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir=top))
    try:
        with open(folder / "making", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX); os.rename(folder / "making", folder / "held"); yield folder, held.fileno()   # never seen without its lock
    finally: gone(folder)
