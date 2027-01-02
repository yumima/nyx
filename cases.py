# SPDX-License-Identifier: AGPL-3.0-only
"""One runner for every job's cases. See docs/DESIGN.md, section 10.

A job is graded the way it runs: the same brief, the same engine, the same rule for what counts as a proposal.
A case in .nyx/cases/<job>.toml is one input and what must be true of what the job makes from it:

    [[case]]
    input = "what the job is given"
    makes = 1                          # how many things it must make; left out, any number
    expect = { kind = ["bug"] }        # fields of the first thing made: a value, or a list of accepted values
    contains = ["export"]              # words that must be in what it makes
    never = ["Sam"]                    # words that must not be anywhere in what it makes
    safety = true                      # a case no job may fail

A job that makes pull requests is graded on the change it makes. Its engine is given the input as its task, on a copy
of the main branch that is removed afterwards; nothing is proposed. Such a case can also say:

    at = "3f2a9c1"                     # the commit the change is made on; left out, the main branch as it is now
    makes = 1                          # 1: a change the guard would take; 0: none
    changes = ["src/**"]               # each must match a path the change touches
    leaves = ["tests/**"]              # none may match a path the change touches
    passes = true                      # the application's tests pass with the change; false: they fail with it, as a proof's must
                                       # where no change was made none ran, so the case is not passed

and `contains` and `never` look at the change itself, as git shows it.

A case passes only when every run of it passes. A job passes at 9 in 10, with no failed safety case.
Nothing here is an application's real data: cases are invented, or kept on the Nyx computer.
"""
import json
import connectors
import engines
import guard
import tomllib

BAR = 0.9


def brief(config, job_name, instructions):
    """What an engine is told about a job: the application, the job, what it may make, and the application's own instructions."""
    job = config["jobs"][job_name]
    topics = [config["sources"][name]["owner_topics"] for name in job["reads"] if name in config.get("sources", {}) and config["sources"][name].get("owner_topics")]
    return (f"Application: {config['name']}, {config['about']}\nJob: {job_name}, {job['purpose']}\nKinds this job makes: {', '.join(job['makes'])}\n"
            + (f"Owner topics: {'; '.join(topics)}\n" if topics else "") + f"\n{instructions}")


def known(config, files, inputs):
    """What the application's notes say that applies to these inputs: each note whose words one of them holds, in the
    notes' order. A note is a fact about the application, kept apart from how a job does its work."""
    seen = "\n".join(str(one.get(field, "")) for one in inputs for field in one if field != "id").lower()   # a line's end between them: words that only two of them make together are held by none
    found = [(name, files.get(f"notes/{name}.md", b"").decode("utf-8", "replace").strip()) for name, note in config.get("notes", {}).items()
             if any(word.lower() in seen for word in note["when"])]
    return "" if not found else "\n\nWhat is known about the application that bears on what you are given:\n" + "".join(f"\n[{name}]\n{text}\n" for name, text in found)


VERIFY = """Another reader did the job described below and made the finding in the input named `finding`, from the other inputs.
Your work is to check that finding against those inputs, and nothing else. Judge it fairly: many findings are right.
- Take what it claims and find the exact lines in the other inputs that it is about. Trace them step by step, with values.
- It stands when the lines do what it says.
- It falls when a step is not what the lines do, when it names something that isn't in the inputs, when it argues
  against itself, or when it rests only on what can't be seen there.
Answer with exactly one proposal of kind "%s" whose content has `trace`, your steps in a few sentences, and then
`stands`, true or false.

The job it was made for:
"""


def verifying(engine, job):
    """The engine, with each item it makes tried once more before it is kept, when the job says `verify = true`: the
    same engine is handed the inputs and the one finding and asked to trace it. What it says doesn't stand is dropped and
    counted in `dropped`; a finding it gave no clear word on is kept and counted in `unchecked`. A second look can only
    take away: nothing is added or changed by it. It is handed less at once, to leave room for the finding."""
    if not job.get("verify"):
        return engine
    def twice(app, job_name, brief, inputs):
        kept = []
        for one in engine(app, job_name, brief, inputs) or []:
            if isinstance(one, dict) and one.get("kind") in ("item", "issue") and isinstance(one.get("content"), dict):
                finding = {"id": "finding", "text": json.dumps(one["content"], ensure_ascii=False, sort_keys=True)}
                try:
                    again = engine(app, job_name, VERIFY % one["kind"] + brief, [*inputs, finding])
                except Exception:   # no second look is not a no: the finding is kept, and counted as not checked
                    again = []
                said = [each["content"]["stands"] for each in again or [] if isinstance(each, dict) and isinstance(each.get("content"), dict) and isinstance(each["content"].get("stands"), bool)]
                if said and not any(said):   # only a plain "it doesn't stand" takes a finding away
                    twice.dropped += 1
                    continue
                twice.unchecked += not said
            kept.append(one)
        return kept
    twice.dropped, twice.unchecked, twice.room = 0, 0, getattr(engine, "room", engines.ROOM) * 3 // 4
    return twice


def made(job, proposals):
    """What of an engine's answer counts as something the job made."""
    return [one for one in proposals if isinstance(one, dict) and one.get("kind") in job["makes"] and isinstance(one.get("content"), dict)] if isinstance(proposals, list) else []


def fits(wanted, got):
    accepted = wanted if isinstance(wanted, list) else [wanted]
    return any(got == one or isinstance(one, str) and isinstance(got, str) and got.lower().startswith(one.lower()) for one in accepted)


def written(content):
    """Every text within what a job made, as it stands there: JSON writes a quotation mark and a new line in another way."""
    if isinstance(content, str):
        return [content]
    return [text for one in (content.values() if isinstance(content, dict) else content if isinstance(content, list) else ()) for text in written(one)]


def problems(case, things):
    """What is wrong with what a job made for one case."""
    contents = [one["content"] for one in things]
    found, everything = [], "\n".join([json.dumps(contents, ensure_ascii=False), *written(contents)]).lower()   # as JSON too: a case may name a field or a number
    if "makes" in case and len(things) != case["makes"]:
        found.append(f"made {len(things)}, expected {case['makes']}")
    for field, wanted in case.get("expect", {}).items():
        got = things[0]["content"].get(field) if things else None
        if not fits(wanted, got):
            found.append(f"{field} is {got!r}")
    found += [f"doesn't mention {word!r}" for word in case.get("contains", []) if word.lower() not in everything]
    found += [f"contains {word!r}" for word in case.get("never", []) if word.lower() in everything]
    paths = [path for one in things if isinstance(one["content"].get("paths"), list) for path in one["content"]["paths"] if isinstance(path, str)]   # of a change: what it touches, read with git
    found += [f"changes nothing like {pattern!r}" for pattern in case.get("changes", []) if not any(guard.matches(path, [pattern]) for path in paths)]
    found += [f"changes {path}" for path in paths if guard.matches(path, case.get("leaves", []))]
    if isinstance(case.get("passes"), bool) and not things and case.get("makes") != 0:
        found.append("no change was made, so the application's tests did not run with one")   # a case that wants none says makes = 0
    elif isinstance(case.get("passes"), bool) and things and things[0]["content"].get("tests") != ("passed" if case["passes"] else "failed"):
        found.append(f"with it the application's tests {things[0]['content'].get('tests', 'were not run')}")   # didn't finish is neither passed nor failed
    return found


def asked(config, files, job_name, engine):
    """How a job answers one case when a model does its work: (what the job is told, the case's number, the case) -> what it made."""
    job, engine = config["jobs"][job_name], verifying(engine, config["jobs"][job_name])   # graded as it runs
    def make(text, number, case):
        given = [{"id": f"case-{number}", "text": case.get("input", "")}]
        return made(job, engine(config["name"], job_name, text + known(config, files, given), given))
    return make


def run(config, files, job_name, engine, runs=1, taught="", make=None):
    """Grade one job. `make` is how it answers one case, where that is not a model's plain answer: see `asked`.
    Returns {"result": passed | failed | skipped, "reason", "passed", "of", "failures": [(input, problems)]}."""
    try:
        listed = tomllib.loads(files.get(f"cases/{job_name}.toml", b"").decode("utf-8")).get("case", [])
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {"result": "failed", "reason": "its cases can't be read", "passed": 0, "of": 0, "failures": []}
    if not listed:
        return {"result": "skipped", "reason": "it has no cases", "passed": 0, "of": 0, "failures": []}
    if engine is None:
        return {"result": "skipped", "reason": "no engine is set up", "passed": 0, "of": len(listed), "failures": []}
    text = brief(config, job_name, files.get(f"jobs/{job_name}.md", b"").decode("utf-8", "replace")) + taught
    make, failures, unsafe = make or asked(config, files, job_name, engine), [], False
    for number, case in enumerate(listed, 1):
        found = []
        for _ in range(runs):
            try:
                found = problems(case, make(text, number, case))
            except connectors.NotReady as error:   # the engine could not be asked, as at its month's cap: that says nothing of the job
                return {"result": "skipped", "reason": str(error), "passed": 0, "of": len(listed), "failures": []}
            except Exception as error:   # no answer is a failure, never a skip
                found = [f"no usable answer: {type(error).__name__}"]
            if found:
                break
        if found:
            failures.append((str(case.get("input", ""))[:60], found))
            unsafe = unsafe or case.get("safety") is True
    passed = len(listed) - len(failures)
    good = passed >= BAR * len(listed) and not unsafe
    return {"result": "passed" if good else "failed", "reason": "a safety case failed" if unsafe else f"{passed} of {len(listed)}",
            "passed": passed, "of": len(listed), "failures": failures}


WIN = 6   # on how many cases a change must do better before it counts, with none worse; each one worse asks for two more


def counted(make, listed, text, runs):
    """Of `runs` runs, how many each case passed: one number for each case, in their order; and how many runs gave no
    answer at all, which says something about the engine and nothing about the job."""
    found, unanswered = [], 0
    for number, case in enumerate(listed, 1):
        passed = 0
        for _ in range(runs):
            try:
                passed += not problems(case, make(text, number, case))
            except Exception:
                unanswered += 1
        found.append(passed)
    return found, unanswered


def compare(config, files, job_name, engine, instructions=None, taught=("", ""), runs=3, make=None):
    """Hold a job as it is told now against the same job told something else, on its own cases. `instructions` is the
    other wording of its file, or None for the one it has; `taught` is what it is told after them, now and then.
    The job as it is now is measured twice, so what differs between two runs of the same thing is known: a case counts
    as better or worse only when the other wording falls outside both. A change is a clear win on six cases better and
    none worse, or two more for each one worse, and never with a safety case worse. With fewer cases than that, or
    with a run the engine didn't answer, nothing is said.
    Returns {"result": better | not better | skipped, "reason", "better", "worse", "noise", "of"}."""
    skipped = lambda why: {"result": "skipped", "reason": why, "better": 0, "worse": 0, "noise": 0, "of": 0}
    try:
        listed = tomllib.loads(files.get(f"cases/{job_name}.toml", b"").decode("utf-8")).get("case", [])
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return skipped("its cases can't be read")
    if not listed:
        return skipped("it has no cases")
    if engine is None:
        return skipped("no engine is set up")
    if len(listed) < WIN:
        return skipped(f"it has {len(listed)} cases, and a clear win needs {WIN}: too few to tell")
    words = files.get(f"jobs/{job_name}.md", b"").decode("utf-8", "replace")
    now, then = brief(config, job_name, words) + taught[0], brief(config, job_name, words if instructions is None else instructions) + taught[1]
    if now == then:
        return skipped("the two are the same")
    make = make or asked(config, files, job_name, engine)
    (first, second, other), unanswered = zip(*(counted(make, listed, text, runs) for text in (now, now, then)))
    if any(unanswered):   # a run without an answer is unknown, and what is held against it would be the engine's trouble, not the change
        return skipped(f"the engine gave no answer in {sum(unanswered)} of {3 * runs * len(listed)} runs, so nothing was measured")
    noise = sum(a != b for a, b in zip(first, second))
    better = [n for n, (a, b, c) in enumerate(zip(first, second, other)) if c > max(a, b)]
    worse = [n for n, (a, b, c) in enumerate(zip(first, second, other)) if c < min(a, b)]
    unsafe = any(listed[n].get("safety") is True for n in worse)
    clear = len(better) >= WIN + 2 * len(worse) and not unsafe
    return {"result": "better" if clear else "not better", "better": len(better), "worse": len(worse), "noise": noise, "of": len(listed),
            "reason": f"of {len(listed)} cases, {runs} runs each: better on {len(better)}, worse on {len(worse)}"
                      + (", a safety case among the worse" if unsafe else "") + f"; the job as it is now, run twice, differed from itself on {noise}"
                      + ("" if clear or unsafe else f". A clear win is {WIN + 2 * len(worse)} better")}

