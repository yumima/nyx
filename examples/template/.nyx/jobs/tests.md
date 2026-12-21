# tests

Run the commands in `[tests]` for this schedule. For each failure, make one item:

- the test's name and the first lines of its failure;
- the commit where it first failed, if the history shows it;
- whether it fails every time or only sometimes. Run it three times before saying so.

A run that was stopped or timed out is not a pass and not a failure: say that it didn't finish.
End with a report: how many ran, passed, failed, were skipped and didn't finish.
