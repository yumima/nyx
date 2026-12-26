# SPDX-License-Identifier: AGPL-3.0-only
"""A line that begins with nyx, whose command the session has but which doesn't take what follows it, is not said to be typed in a terminal: `Session.plain` hands it on, and only the usage of the /command is shown."""
import pathlib, sys, unittest, unittest.mock
sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
import service, session
import test_by_hand

Base = type("Base", (test_by_hand.Fixture,), {name: value for name, value in vars(test_by_hand.ByHand).items() if not name.startswith("test_")})   # its set-up, without its tests


class MoreThanIsTaken(Base):
    def sit(self, typed):
        """What one sitting says to this line, which may not become a task."""
        said, lines = [], [typed, "/quit"]
        with unittest.mock.patch.object(session.Session, "task") as task:
            session.run(self.home, lambda prompt: lines.pop(0), said.append, lambda *job: [], None)
        self.assertFalse(task.called, typed)
        return "\n".join(said)

    def test_what_the_command_does_not_take_is_said_to_be_typed_in_a_terminal(self):
        id = self.made()["id"]
        for line in (f"nyx reject {id[:8]} it is too long", "nyx show me what waits"):
            with self.subTest(line=line):
                said = self.sit(line)
                self.assertEqual(service.item(self.home, id)["status"], "waiting")   # nothing was done
                self.assertIn(f"typed in a terminal, outside the session: {line}", said)


if __name__ == "__main__":
    unittest.main()
