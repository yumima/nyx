# SPDX-License-Identifier: AGPL-3.0-only
"""The numbers and the words Nyx fixes for every application, in one file no agent may change. An application's settings
can lower a number here and never raise it. See docs/DESIGN.md, sections 7 and 8."""

NEVER = ("merge", "approve", "release")      # no job may do these, so no output may be called this
MODES = ("shadow", "draft", "approve", "alone")   # keep the result here · propose · carry out effects, each after a yes · carry out alone what the job has earned
EFFECTS_A_DAY = 20                           # the most any one output may be used in a day; an application can only lower it
ALARMS_A_DAY = 4                             # letters Nyx's own monitor may send the owner in a day about addresses that are down or back, for one application
LIMITS = {"open_pull_requests": 2, "issues_a_day": 10}   # per repository; per application. What reaches other people is bounded by Nyx itself
OWN_LIMITS = ("coding_tasks_a_day",)         # work on this computer is bounded only when the application says so: no number is Nyx's
OWNER_NOTES = 2000                           # bytes of the notes the owner keeps on this computer for every application: told on every run of every job
APP_NOTES = 4000                             # bytes of an application's own notes, .nyx/notes.md: told on every run of each of its jobs
REVISIONS = 2                                # how many revisions are made of one pull request as its reviewer asks, before it is handed back
BUILDS_AT_ONCE = 8                           # the most applications' tests, with what makes them ready, that run on this computer at the same time, whatever room it has
TASKS_AT_ONCE = 8                            # the most coding tasks of one job an engine outside this computer is given at the same time

# An effect without a person's yes, for a job in mode alone:
ALONE_AFTER = 20                             # only after this many of the job's effects in a row were approved exactly as it made them
ALONE_A_DAY = 3                              # on a day when one output was used this often, the next effect waits for a yes
ALONE_CONNECTORS = ("file", "mastodon", "bluesky")   # and only through a connector of Nyx's own that can take the effect back

# The owner's own bounds for one account, [applications.<name>.autopost.<output>] in host.toml, in the place of the three above:
AUTO_CONNECTORS = ("file", "mastodon", "bluesky", "x", "facebook")   # each can take back what it posted
AUTO_AFTER = (3, 100)                        # how many approved in a row they may ask for, at least and at most; absent, ALONE_AFTER
AUTO_A_DAY = (1, 10)                         # how many a day; absent, ALONE_A_DAY
# What a person answers, whatever the owner let go out: a post or a reply with one of these in it, or in what it answers, waits for a yes. Each is the beginning of a word.
DELICATE = ("refund", "chargeback", "money back", "overcharg", "scam", "fraud", "lawsuit", "lawyer", "attorney", "legal", "sue ", "sued", "suing", "court", "police", "gdpr", "regulator", "breach", "hacked", "password", "credit card", "bank account",
            "injur", "accident", "hospital", "medical", "doctor", "died", "death", "dead", "kill", "suicid", "self harm", "child", "abuse", "harass", "threat", "racis", "sexis", "discriminat", "election", "war ", "religio", "journalist", "reporter")
