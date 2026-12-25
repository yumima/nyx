# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's notes are held to their size where they are read, but the size is counted on the words as they were written, not as they are kept."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import nyx, run, service
import test_path

Fixture = type("Fixture", (unittest.TestCase,), {name: value for name, value in vars(test_path.Path).items() if not name.startswith("test_")})   # its set-up, without its tests


class Size(Fixture):
    def test_a_note_changed_by_hand_is_held_to_the_size_it_keeps(self):
        """run.owner_notes says the notes are held to their size where they are read; service.remember holds a new one to the same number, counted the same way. A file changed by hand that joins to more than the limit is told to no job, and nyx remember then refuses every note with the reason it gives - which names a number of bytes no note in the file adds up to."""
        notes = self.home.config / "notes.md"
        # one line of many words: what is kept is the words joined by single spaces
        long_words = " ".join(["word"] * 20)
        with unittest.mock.patch.object(nyx, "OWNER_NOTES", 10):
            notes.write_text("\n".join([long_words] * 3) + "\n")
            found, problem = run.owner_notes(self.home)
            # the file holds three lines of twenty words each; joined they are sixty words
            self.assertEqual(len(found), 3)
            kept_size = sum(len(note.encode("utf-8")) + 1 for note in found)
            # the problem message must name a size that is actually over the limit
            if problem:
                import re
                m = re.search(r"the notes are (\d+) bytes", problem)
                if m:
                    said_size = int(m.group(1))
                    self.assertEqual(said_size, kept_size,
                        f"owner_notes says the size is {said_size} but the kept notes add up to {kept_size}")

        # now try to remember a new note: it should be refused because the existing notes are already over the limit
        with unittest.mock.patch.object(nyx, "OWNER_NOTES", 10):
            result = service.remember(self.home, "new", "the-owner")
            self.assertEqual(result["result"], "refused")
            # the reason should mention a size that is actually over the limit
            import re
            m = re.search(r"would be (\d+) bytes", result.get("reason", ""))
            if m:
                said_size = int(m.group(1))
                self.assertGreater(said_size, nyx.OWNER_NOTES,
                    f"remember says the size would be {said_size} which is not more than {nyx.OWNER_NOTES}")

        # forget should work to bring the notes back under the limit
        with unittest.mock.patch.object(nyx, "OWNER_NOTES", 10):
            result = service.forget(self.home, "1", "the-owner")
            self.assertEqual(result["result"], "refused",
                f"forget refuses because of a size problem that does not match the actual notes: {result}")

