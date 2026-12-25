# SPDX-License-Identifier: AGPL-3.0-only
"""The record survives a full disk, a last line cut by a power loss, a backup that fails and a copy that is cut."""
import contextlib, io, os, pathlib, sys, tarfile, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import json
import ledger, nyx, ops, run, service
import test_ops

CUT = b'{"app": "example", "stage": "gu'


class Survives(test_ops.Fixture):
    def setUp(self):
        super().setUp()
        for n in range(3): ledger.append(self.home.ledger, {"app": "example", "job": "notes", "stage": "guard", "result": "refused", "n": n})
        self.new = run.Home(self.root / "new/config", self.root / "new/data")
        self.aside = self.home.ledger.with_name("ledger.jsonl.cut")
    def command(self, *args):
        out = io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"NYX_CONFIG": str(self.home.config), "NYX_DATA": str(self.home.data)}), contextlib.redirect_stdout(out):
            code = nyx.main(list(args))
        return code, out.getvalue()
    def add(self, data):
        with open(self.home.ledger, "ab") as handle: handle.write(data)
    def nothing_written(self): self.assertFalse(self.new.data.exists()); self.assertFalse(self.new.config.exists())

    def test_a_line_that_could_not_be_written_whole_leaves_nothing_behind(self):
        before, real, calls = self.home.ledger.read_bytes(), os.write, []
        def full(fd, data):   # most of the line goes in, and then the disk is full
            calls.append(fd)
            if len(calls) > 1: raise OSError(28, "No space left on device")
            return real(fd, data[:-10])
        with unittest.mock.patch.object(ledger.os, "write", full), self.assertRaises(OSError): ledger.append(self.home.ledger, {"app": "example"})
        self.assertEqual(len(calls), 2); self.assertEqual(self.home.ledger.read_bytes(), before)
        with unittest.mock.patch.object(ledger.os, "fsync", side_effect=OSError(5, "Input/output error")), self.assertRaises(OSError): ledger.append(self.home.ledger, {"app": "example"})
        self.assertEqual(self.home.ledger.read_bytes(), before)
        ledger.append(self.home.ledger, {"app": "example"})
        self.assertEqual(ledger.verify(self.home.ledger), []); self.assertEqual(len(service.log(self.home, limit=None)), 4)
    def test_a_cut_last_line_is_named_everywhere_and_moved_aside_by_the_repair(self):
        before = self.home.ledger.read_bytes(); self.add(CUT)
        with self.assertRaises(ledger.Incomplete) as raised: ledger.append(self.home.ledger, {"app": "example"})
        for said in (str(raised.exception), ledger.verify(self.home.ledger)[0], self.command("run", "--due", "example")[1], self.command("status")[1]):
            self.assertIn("the ledger's last line is incomplete", said); self.assertIn("nyx ledger repair", said)
        self.assertEqual(self.home.ledger.read_bytes(), before + CUT)
        code, said = self.command("ledger", "repair"); self.assertEqual(code, 0); self.assertIn(f"{len(CUT)} bytes was moved to {self.aside}", said)
        self.assertEqual(self.aside.read_bytes(), CUT + b"\n")
        after = self.home.ledger.read_bytes(); self.assertTrue(after.startswith(before))
        (line,) = after[len(before):].splitlines(); entry = json.loads(line)
        self.assertEqual((entry["stage"], entry["result"], entry["bytes"]), ("ledger", "repaired", len(CUT))); self.assertEqual(ledger.verify(self.home.ledger), [])
        self.assertIn("nothing was changed", self.command("ledger", "repair")[1]); self.assertEqual(self.home.ledger.read_bytes(), after)
        self.add(b'{"second'); self.command("ledger", "repair")
        self.assertEqual(self.aside.read_bytes(), CUT + b'\n{"second\n'); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_with_a_cut_last_line_nothing_is_changed_but_a_stop_and_a_demotion_hold(self):
        item = self.waiting(); service.stop(self.home, "the-owner")
        with open(self.home.ledger, "ab") as handle: handle.write(b'{"app": "exa')
        for change in (lambda: service.resume(self.home, "the-owner"), lambda: self.yes(item), lambda: service.reject(self.home, item["id"], "the-owner"), lambda: service.remember(self.home, "x", "the-owner"), lambda: service.ask(self.home, "example", "notes", "x", "the-owner"), lambda: service.survey(self.home, "example"), lambda: service.study(self.home, "example", "notes"), lambda: run.cycle(self.home, {})):
            with self.assertRaises(ledger.Incomplete): change()
        self.assertTrue(self.home.stop_file.exists()); self.assertEqual(service.item(self.home, item["id"])["status"], "waiting"); self.assertEqual(service.notes(self.home)["notes"], [])
        self.home.stop_file.unlink(); told = service.stop(self.home, "the-owner"); self.assertEqual(told["result"], "stopped"); self.assertIn("not recorded", told["reason"]); self.assertTrue(self.home.stop_file.exists())
        told = service.demote(self.home, "example", "post", "shadow", "x", "the-owner"); self.assertEqual(told["result"], "demoted"); self.assertIn("not recorded", told["reason"])
    def test_a_repair_that_cant_be_recorded_is_taken_back_and_made_by_the_next(self):
        whole = self.home.ledger.read_bytes()
        for broken in (whole + CUT, whole[:-1]):
            self.home.ledger.write_bytes(broken)
            with unittest.mock.patch.object(ledger, "added", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError): ledger.repair(self.home.ledger)
            self.assertEqual(self.home.ledger.read_bytes(), broken)
            self.assertNotIn("nothing was changed", ledger.repair(self.home.ledger)); self.assertIn(b"repaired", self.home.ledger.read_bytes()); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_the_head_that_is_said_is_the_head_of_the_copy(self):
        real = os.replace
        def late(*names): service.stop(self.home, "the-owner"); real(*names)   # a stop adds its line whoever holds the record
        with unittest.mock.patch.object(ops.os, "replace", late): head = ops.backup(self.home, self.root / "copy.tgz")
        self.assertNotEqual(head, ledger.head(self.home.ledger)); self.assertEqual(ops.recover(self.new, self.root / "copy.tgz", head), [])
    def test_a_line_being_written_is_not_a_cut_one(self):
        import fcntl, threading
        with open(self.home.ledger, "ab") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX); handle.write(b'{"half'); handle.flush(); size = len(b'{"half')
            wrong = []
            def look():
                try: ledger.ready(self.home.ledger)
                except ledger.Incomplete as error: wrong.append(error)
            looking = threading.Thread(target=look); looking.start(); looking.join(0.2); self.assertTrue(looking.is_alive())
            os.ftruncate(handle.fileno(), os.fstat(handle.fileno()).st_size - size); fcntl.flock(handle, fcntl.LOCK_UN)
            looking.join(5)
        self.assertEqual(wrong, [])
    def test_a_ledger_that_doesnt_hold_is_never_copied_over_a_good_copy(self):
        self.waiting(); copy = self.root / "copy.tgz"; ops.backup(self.home, copy); good = copy.read_bytes()
        with open(self.home.ledger, "ab") as handle: handle.write(b'{"app": "exa')
        with self.assertRaises(ledger.Broken): ops.backup(self.home, copy)
        self.assertEqual(copy.read_bytes(), good); self.assertEqual([one.name for one in self.root.glob(".copy*")], [])
    def test_a_last_line_that_lacks_only_its_end_is_kept(self):
        before = self.home.ledger.read_bytes(); self.home.ledger.write_bytes(before[:-1])
        self.assertIn("lacked only its end", ledger.repair(self.home.ledger))
        self.assertTrue(self.home.ledger.read_bytes().startswith(before)); self.assertFalse(self.aside.exists()); self.assertEqual(ledger.verify(self.home.ledger), [])
    def test_lines_that_cant_be_read_are_left_out_and_counted(self):
        self.add(b"\xff\xfe\n7\n" + CUT)
        self.assertEqual([line["n"] for line in service.log(self.home)], [0, 1, 2]); self.assertEqual(service.report(self.home)["unread"], 3)
        said = "3 line(s) of the ledger can't be read and are left out"
        self.assertEqual(service.report_lines(self.home)[1], said + "."); self.assertIn(said, self.command("log")[1])
    def test_a_backup_that_fails_leaves_the_last_copy_as_it_is(self):
        folder = self.root / "copies"; folder.mkdir(); copy = folder / "copy.tgz"
        ops.backup(self.home, copy); before = copy.read_bytes()
        with unittest.mock.patch.object(tarfile.TarFile, "add", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError): ops.backup(self.home, copy)
        self.assertEqual(copy.read_bytes(), before); self.assertEqual(list(folder.iterdir()), [copy])
    def test_what_was_halted_is_still_halted_after_a_recovery(self):
        self.home.stop_of("example").parent.mkdir()
        for path in (self.home.stop_file, self.home.stop_of("example"), self.home.stop_of("a.b/c")): path.touch()
        head = ops.backup(self.home, self.root / "copy.tgz")
        self.assertEqual(ops.recover(self.new, self.root / "copy.tgz", head), [])
        self.assertTrue(run.stopped(self.new)); self.new.stop_file.unlink()
        self.assertTrue(run.stopped(self.new, "example")); self.assertTrue(run.stopped(self.new, "a.b/c")); self.assertIsNone(run.stopped(self.new, "another"))
    def test_a_copy_with_a_stop_of_another_shape_is_refused(self):
        for name in ("config/stopped/../host.toml", "config/stopped/a/b", "config/stopped/"):
            with tarfile.open(self.root / "odd.tgz", "w:gz") as tar: tar.addfile(tarfile.TarInfo(name))
            self.assertIn("never does", ops.recover(self.new, self.root / "odd.tgz")[0], name)
        self.nothing_written()
    def test_a_backup_says_what_is_not_in_it(self):
        code, said = self.command("backup", str(self.root / "copy.tgz")); self.assertEqual(code, 0)
        for words in ("not in it: the keys", str(self.home.data / "files"), ledger.head(self.home.ledger)): self.assertIn(words, said)
    def test_a_copy_that_is_cut_or_damaged_is_refused_with_nothing_written(self):
        copy = self.root / "copy.tgz"; ops.backup(self.home, copy); data = copy.read_bytes(); middle = len(data) // 2
        for broken in (data[:middle], data[:-4], data[:12], b"", b"hello", data[:middle] + bytes(40) + data[middle + 40:]):
            copy.write_bytes(broken)
            (problem,) = ops.recover(self.new, copy); self.assertTrue(problem.startswith("the copy can't be read: it is"), problem)
        self.nothing_written()


if __name__ == "__main__":
    unittest.main()
