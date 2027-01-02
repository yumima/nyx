# SPDX-License-Identifier: AGPL-3.0-only
"""Talking with the chief: what the owner says becomes words in the field, and an answer is read aloud. See docs/DESIGN.md, section 7.

    voice.listed(home)                # the models of this computer that could hear and speak
    voice.switch(home, "hearth", who) # the owner's switch; "" turns it off
    voice.heard(home, sound, kind)    # -> the words
    voice.spoken(home, text)          # -> the sound, a wav

Sound goes to a model on this computer and to no other, and is kept nowhere. What is heard is words and nothing more: it is never a command, and nothing
here approves, merges, posts or puts anything live. Those are presses, since a word that is heard wrong can't be taken back.
"""
import json
import re
import secrets
import urllib.error
import urllib.request

import connect
import engines
import run
import service

LONGEST_SOUND = 12 * 2 ** 20   # bytes of one thing said: some minutes of speech
LONGEST_SAID = 700             # characters of an answer that are read aloud; the rest is on the page
PATIENCE = 90                  # seconds: a model that was not asked for a while is loaded first
KINDS = ("audio/webm", "audio/ogg", "audio/mp4", "audio/wav")   # what a browser records


class Silent(Exception):
    """Nothing was heard or said. Its words say why."""


def base(table):
    """The address under which a model of this computer hears and speaks, or ""."""
    url = str(table.get("url", "")).rstrip("/")
    url = url.removesuffix("/chat/completions")
    return (url if url.endswith("/v1") else url + "/v1") + "/audio/" if url and table.get("kind") == "model" and table.get("runs") == "local" and engines.is_local(url) else ""


def asked(url, body=None, kind="", patience=PATIENCE):
    """What this address of this computer answers, at most as much as it may: bytes."""
    try:
        with engines.DIRECT.open(urllib.request.Request(url, data=body, headers={"Content-Type": kind} if kind else {}), timeout=patience) as answer:
            data = answer.read(4 * LONGEST_SOUND + 1)
    except urllib.error.HTTPError as error:
        raise Silent(f"it answered {error.code}") from None
    except (OSError, ValueError, urllib.error.URLError) as error:
        raise Silent("it took too long" if "timed out" in str(error) else "it does not answer") from None
    if len(data) > 4 * LONGEST_SOUND:
        raise Silent("its answer is too long")
    return data


def listed(home):
    """The models of this computer that could hear and speak, from the owner's settings alone: a page that is drawn asks none of them."""
    return [name for name, table in (home.host() or {}).get("engines", {}).items() if isinstance(table, dict) and base(table)]


def speaks(home, name):
    """Does this model say which voices it has? It is asked, for a moment."""
    try:
        return isinstance(json.loads(asked(base(home.host()["engines"][name]) + "voices", patience=2)).get("voices"), list)
    except (Silent, ValueError, AttributeError):
        return False


def on(home):
    """The engine that hears and speaks, as the owner switched it on, or ""."""
    host = home.host() or {}
    name = host.get("voice", "")
    return name if base(host.get("engines", {}).get(name, {})) else ""


def switch(home, name, who):
    """The owner's switch, kept in host.toml. Returns service.answer's."""
    if not who or who != service.owner(home):
        return service.answer(run.REFUSED, "only the owner of this computer switches the voice on or off")
    if name and not (name in listed(home) and speaks(home, name)):
        return service.answer(run.REFUSED, f"{name} does not hear and speak on this computer now")
    try:
        connect.renewed(home, lambda text, host: voiced(text, name))
    except (connect.Refused, service.state.Busy, OSError) as error:
        return service.answer(run.REFUSED, str(error) or type(error).__name__)
    run.record(home, stage="voice", result="on" if name else "off", by=who)
    return service.answer(run.DONE, "on" if name else "off")


def voiced(text, name):
    """The text of host.toml with the one line that names the voice, or without it; every other line as it is."""
    lines = text.split("\n")
    top = next((number for number, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))   # what stands under a table is of that table
    kept = [line for line in lines[:top] if not re.match(r"\s*voice\s*=", line)]
    at = next((number for number, line in enumerate(kept) if re.match(r"\s*owner\s*=", line)), -1) + 1
    return "\n".join([*kept[:at], *([f"voice = {json.dumps(name)}   # the model of this computer that hears and speaks"] if name else []), *kept[at:], *lines[top:]])


def ear(home):
    name = on(home)
    if not name:
        raise Silent("the voice is switched off: Details, Setup")
    return name, base(home.host()["engines"][name])


def heard(home, sound, kind):
    """The words of what was said, on one line, without a sign that would make them a command."""
    name, where = ear(home)
    kind = kind.partition(";")[0].strip().lower()
    if kind not in KINDS or not sound or len(sound) > LONGEST_SOUND:
        raise Silent("that is no sound it can hear")
    mark = secrets.token_hex(16)
    part = lambda head, body: f"--{mark}\r\nContent-Disposition: form-data; {head}\r\n\r\n".encode() + body + b"\r\n"
    form = part('name="model"', b"whisper-1") + part(f'name="file"; filename="said.{kind.partition("/")[2]}"\r\nContent-Type: {kind}', sound) + f"--{mark}--\r\n".encode()
    try:
        words = json.loads(asked(where + "transcriptions", form, f"multipart/form-data; boundary={mark}")).get("text")
    except (ValueError, AttributeError):
        words = None
    except Silent as error:
        raise Silent(f"{name} did not hear it: {error}") from None
    if not isinstance(words, str):
        raise Silent(f"{name} gave no words")
    return service.plain_line(words).lstrip("/ ")


DIVIDER = re.compile(r"[-*_=~\s\u2013\u2014]+")   # a line drawn between two parts of an answer
SENTENCE_END = re.compile(r"[.!?](?= )|[。！？]+[”’」』）)】》〉〕\]}］｝\"']*")   # Chinese and Japanese put no space after a sentence
ADDRESS = re.compile(r"https?://(?:[^\s\u2010-\u205e\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]*[^\s\u2010-\u205e\u3000-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef.,;:!?'\"()\[\]{}<>*`|]|[^\s\u2010-\u205e\u3000-\u303f\uff00-\uffef]+)", re.IGNORECASE)   # an address, which ends before a sentence's own marks and before a Chinese, Japanese or Korean letter; one whose name begins with such a letter goes on to the next mark


def ended(said, one):
    """Where this sentence ends, with its closing marks. A straight quotation mark closes only where one is open before it; an apostrophe within a word is none."""
    for at in range(one.start(), one.end()):
        if said[at] in "\"'" and len(re.findall(f"(?<![A-Za-z]){said[at]}|{said[at]}(?![A-Za-z])", said[:at])) % 2 == 0:
            return at
    return one.end()


def aloud(text):
    """What of an answer is read: its sentences, without code, addresses, tables and signs, and no more than an ear can hold."""
    text = re.sub(r"```.*?(```|\Z)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = ADDRESS.sub("a link", text)
    lines = [re.sub(r"^\s*(#+|[-*]|\d+[.)]|>)\s+", "", line).strip() for line in text.splitlines() if not line.lstrip().startswith("|")]
    said = " ".join(line if line[-1:] in ".!?:;," else line + "." for line in (re.sub(r"[`*_]", "", one) for one in lines if not DIVIDER.fullmatch(one)) if line)
    if len(said) <= LONGEST_SAID:
        return said
    cut = said[:LONGEST_SAID]
    ends = (ended(said, one) for one in SENTENCE_END.finditer(said) if 0 < one.start() < LONGEST_SAID)
    end = max((at for at in ends if at <= LONGEST_SAID), default=0)
    return (cut[:end] if end else re.sub(r" \S{0,40}\Z", "", cut) + ".") + " The rest is on the page."


def spoken(home, text):
    """This text read aloud, as a wav."""
    name, where = ear(home)
    words = aloud(text)
    if not words:
        raise Silent("there is nothing to read aloud")
    try:
        sound = asked(where + "speech", json.dumps({"model": "tts-1", "input": words, "response_format": "wav"}).encode(), "application/json")
    except Silent as error:
        raise Silent(f"{name} did not speak: {error}") from None
    if not sound.startswith(b"RIFF"):
        raise Silent(f"{name} gave no sound")
    return sound
