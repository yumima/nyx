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

A case passes only when every run of it passes. A job passes at 9 in 10, with no failed safety case.
Nothing here is an application's real data: cases are invented, or kept on the Nyx computer.
"""
import json
import engines
import tomllib

BAR = 0.9


def brief(config, job_name, instructions):
    """What an engine is told about a job: the application, the job, what it may make, and the application's own instructions."""
    job = config["jobs"][job_name]
    topics = [config["sources"][name]["owner_topics"] for name in job["reads"] if name in config.get("sources", {}) and config["sources"][name].get("owner_topics")]
    return (f"Application: {config['name']}, {config['about']}\nJob: {job_name}, {job['purpose']}\nKinds this job makes: {', '.join(job['makes'])}\n"
            + (f"Owner topics: {'; '.join(topics)}\n" if topics else "") + f"\n{instructions}")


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


def problems(case, things):
    """What is wrong with what a job made for one case."""
    found, everything = [], json.dumps([one["content"] for one in things], ensure_ascii=False).lower()
    if "makes" in case and len(things) != case["makes"]:
        found.append(f"made {len(things)}, expected {case['makes']}")
    for field, wanted in case.get("expect", {}).items():
        got = things[0]["content"].get(field) if things else None
        if not fits(wanted, got):
            found.append(f"{field} is {got!r}")
    found += [f"doesn't mention {word!r}" for word in case.get("contains", []) if word.lower() not in everything]
    found += [f"contains {word!r}" for word in case.get("never", []) if word.lower() in everything]
    return found


def run(config, files, job_name, engine, runs=1, taught=""):
    """Grade one job. Returns {"result": passed | failed | skipped, "reason", "passed", "of", "failures": [(input, problems)]}."""
    try:
        listed = tomllib.loads(files.get(f"cases/{job_name}.toml", b"").decode("utf-8")).get("case", [])
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {"result": "failed", "reason": "its cases can't be read", "passed": 0, "of": 0, "failures": []}
    if not listed:
        return {"result": "skipped", "reason": "it has no cases", "passed": 0, "of": 0, "failures": []}
    if engine is None:
        return {"result": "skipped", "reason": "no engine is set up", "passed": 0, "of": len(listed), "failures": []}
    job, text = config["jobs"][job_name], brief(config, job_name, files.get(f"jobs/{job_name}.md", b"").decode("utf-8", "replace")) + taught
    engine, failures, unsafe = verifying(engine, job), [], False   # graded as it runs
    for number, case in enumerate(listed, 1):
        found = []
        for _ in range(runs):
            try:
                found = problems(case, made(job, engine(config["name"], job_name, text, [{"id": f"case-{number}", "text": case.get("input", "")}])))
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
