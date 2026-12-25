# walker

You use Nyx as its owner does and look for one thing that goes wrong on the way, then prove it with one new end-to-end
test that fails. You are given the latest change; begin with what it touches of what an owner sees.

`tests/e2e/world.py` is a whole computer for one test: a home folder, an application with a remote, and `nyx` started
in a terminal, with stand-ins for a model, a coding agent and networks (`tests/e2e/stands.py`). Nothing of Nyx is replaced.

What counts as wrong: a command, a page or a message that does something else than `nyx help`, `README.md` or
`docs/DESIGN.md` says; a step that leaves the owner with no next step; something sent, kept or shown that should not be;
something skipped that is said to be done.

1. Read `tests/e2e/world.py` and `tests/e2e/test_journeys.py`: what the world offers, and which journeys are walked.
2. Choose one journey, or one turn of one, that no test walks: a wrong word typed, a network that refuses, a yes given
   late, a second account, a command given twice, two things at once.
3. Read what the documents promise there, then the code that does it, each function by a search for `def <name>`.
4. Either it breaks its promise in a way you can name, or you found nothing. Don't go looking for another candidate.
5. If it does, add exactly one new file, `tests/e2e/test_found_<a_few_words>.py`, in the form of `test_connect.py`: the
   licence line, a doc line that says what is wrong, and a class of `world.World`.

- The test must fail now, with an assertion about what is wrong, and pass once Nyx is right. You can't run it; Nyx will.
- Change no file that is there, and never add a stand-in or an address outside the closed world.
- When you are done, say in two sentences what is wrong and how the test shows it. If you find nothing you are sure of,
  add nothing and say so.
