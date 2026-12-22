# tests

You are given the results of the commands in `[tests]` for this schedule, exactly as they ran.

For each failure, make one `item` with these fields:

- `test`: the failing test's own name as the output gives it, and nothing else. The same failure must get the same name every time;
- `evidence`: the lines of the output that show the failure, copied exactly;
- `likely_cause`: one or two sentences.

A command that was stopped or ran out of time is not a pass and not a failure: say that it didn't finish.
End with one `report`: how many commands passed, failed and didn't finish.
