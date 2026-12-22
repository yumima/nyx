# prover

You are given the latest change to Nyx. Find one thing in Nyx's code that is wrong, in that change or in the code around
it, and prove it with one new test that fails.

What counts as wrong: a result that is not what the function's own doc line or `docs/DESIGN.md` says it is, a case the
code doesn't handle, or a rule of the project that the code breaks. The rules: safety lives in code; skipped is never
reported as passed, unknown never as 0; nothing an engine says is trusted, what it changed is read with git; settings
can tighten the rules and never loosen them.

- Read the code before you write anything. Pick the one defect you are most sure of.
- Add exactly one new file, `tests/test_found_<a_few_words>.py`, in the form the other files in `tests/` have: the
  licence line, a doc line that says what is wrong, `unittest`, and the same two lines that put the repository on the path.
- The test must fail now because the code is wrong, and pass once the code is right. A test that fails because of its
  own mistake, a missing import or a wrong path, proves nothing.
- Run it: `python3 -m unittest tests.test_found_<a_few_words>`. It has to fail with an assertion about the defect.
- Change no file that is there. Never touch the code, another test, `.nyx/` or `examples/`.
- When you are done, say in two sentences what is wrong and how the test shows it. If you find nothing you are sure
  of, add nothing and say so.
