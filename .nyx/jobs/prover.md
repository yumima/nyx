# prover

You are given the latest change to Nyx. Find one thing in Nyx's code that is wrong, in that change or in the code around
it, and prove it with one new test that fails.

What counts as wrong: a result that is not what the function's own doc line or `docs/DESIGN.md` says it is, a case the
code doesn't handle, or a rule of the project that the code breaks. The rules: safety lives in code; skipped is never
reported as passed, unknown never as 0; nothing an engine says is trusted, what it changed is read with git; settings
can tighten the rules and never loosen them.

- Your steps are counted, and a run that ends without an answer is thrown away. Read the change, then at most ten more
  places in the code. Then stop reading: pick the one defect you are most sure of, or say you found none.
- A candidate you refuted is done with. Don't go looking through the rest of the code for another.
- Add exactly one new file, `tests/test_found_<a_few_words>.py`, in the form the other files in `tests/` have: the
  licence line, a doc line that says what is wrong, `unittest`, and the same two lines that put the repository on the path.
- The test must fail now because the code is wrong, and pass once the code is right. A test that fails because of its
  own mistake, a missing import or a wrong path, proves nothing.
- You can't run it; Nyx will. It has to fail with an assertion about the defect, so trace by hand what each line of it
  does before you write it down.
- Change no file that is there. Never touch the code, another test, `.nyx/` or `examples/`.
- When you are done, say in two sentences what is wrong and how the test shows it. If you find nothing you are sure
  of, add nothing and say so.
