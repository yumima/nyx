# SPDX-License-Identifier: AGPL-3.0-only
"""A source: JSON files kept in S3, or in a store that speaks its protocol. Each file whose name ends in .json is one item.

Location: https://<bucket>.s3.<region>.amazonaws.com/<folder>/, or for another host https://<host>/<bucket>/<folder>/
with `region = "…"` in the source's table. Files in folders below that one are read too. The key is
<access key id>:<secret>, of a user that can only list and read that folder.
`fields = ["…"]` in the table names the only fields that are shown, in the order they are named, so that a text cut at its
end keeps the first ones; without it a file's whole text is shown. `where = { … }` passes over each file in which not all
of these fields have these values: a text is compared without regard to case and to spaces around it, any other value
exactly, its type included.
An item is named by its file's name and a digest of what is shown, so a file whose shown words changed is new and one
that changed elsewhere is not. At most 5,000 names are listed and 500 files read, those that changed last first; what
was left unread is said, and so is a file that holds no JSON.
Every request is a GET, signed with Signature Version 4. `check` lists one name, and changes nothing.
"""
import concurrent.futures
import datetime
import hashlib
import hmac
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree

import common

NAMES, PAGE, FILES = 5000, 1000, 500   # names listed at most, those of one answer, and files read at most
LISTING = 8_000_000   # bytes read of one listing: a thousand long names are more than other answers are
AT_ONCE = 8           # files asked for at the same time
ENOUGH = 60           # seconds after which nothing more is asked for: the seal gives a whole call 120
WAIT = 20             # seconds one request waits
AMAZON = re.compile(r"(.+)\.s3\.([a-z0-9-]+)\.amazonaws\.com")
EMPTY = hashlib.sha256(b"").hexdigest()   # the digest of a request's body: none has one


def signed(url, region, key, moment, more=None):
    """The headers that sign one GET of this address with Signature Version 4. The address is written as it is sent: each
    name and value in its query percent-encoded. `more` holds other headers that are sent and signed."""
    name, _, secret = key.partition(":")
    parts, stamp = urllib.parse.urlsplit(url), moment.strftime("%Y%m%dT%H%M%SZ")
    headers = {"host": parts.netloc, "x-amz-content-sha256": EMPTY, "x-amz-date": stamp, **{one.lower(): value for one, value in (more or {}).items()}}
    query = "&".join(sorted(one if "=" in one else one + "=" for one in parts.query.split("&") if one))
    names = ";".join(sorted(headers))
    asked = "\n".join(["GET", parts.path or "/", query, *(f"{one}:{headers[one]}" for one in sorted(headers)), "", names, EMPTY])
    scope = f"{stamp[:8]}/{region}/s3/aws4_request"
    made = ("AWS4" + secret).encode()
    for part in (*scope.split("/"), "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(asked.encode()).hexdigest()])):
        made = hmac.new(made, part.encode(), hashlib.sha256).digest()
    del headers["host"]   # urllib sends it by itself, the same
    return {**headers, "Authorization": f"AWS4-HMAC-SHA256 Credential={name}/{scope}, SignedHeaders={names}, Signature={made.hex()}"}


def get(url, region, most):
    """One signed GET: the answer's bytes, at most `most` of them."""
    moment = datetime.datetime.now(datetime.timezone.utc)
    return common.answered(url, headers={"Accept": "*/*", **signed(url, region, common.key(), moment)}, most=most)[0]


def place(request):
    """What a location names: the bucket's address, its region, the bucket and the folder in it."""
    name, _, secret = common.key().partition(":")
    if not name or not secret:
        raise SystemExit("the key of an s3 source is <access key id>:<secret>")
    root, path = common.root(request["location"])
    path = urllib.parse.unquote(path).strip("/")
    amazon = AMAZON.fullmatch(root.partition("://")[2])
    if amazon:
        return root, amazon[2], amazon[1], path and path + "/"   # a folder always: without the last slash its name would fit its neighbours' too
    bucket, _, folder = path.partition("/")
    if not bucket or not request.get("region"):
        raise SystemExit("an s3 source at another host than Amazon's names its bucket first in its location, and its region")
    return f"{root}/{urllib.parse.quote(bucket, safe='')}", request["region"], bucket, folder and folder + "/"


def listing(address, region, folder, most, onward=""):
    """One page of a folder's names: [(when it changed, name)], and what asks for the next page, or "" after the last."""
    asked = {"encoding-type": "url", "list-type": "2", "max-keys": str(most), "prefix": folder, **({"continuation-token": onward} if onward else {})}
    query = "&".join(f"{name}={urllib.parse.quote(value, safe='')}" for name, value in sorted(asked.items()))
    top = xml.etree.ElementTree.fromstring(get(f"{address}/?{query}", region, LISTING))
    tag = lambda node: node.tag.rpartition("}")[2]   # a store may leave the namespace out
    if tag(top) != "ListBucketResult":
        raise ValueError("the store answered with no list of names")
    told = {tag(node): node.text or "" for node in top}
    plain = urllib.parse.unquote_plus if told.get("EncodingType") == "url" else str
    files = [{tag(part): part.text or "" for part in node} for node in top if tag(node) == "Contents"]
    return [(one.get("LastModified", ""), plain(one["Key"])) for one in files], told.get("NextContinuationToken", "") if told.get("IsTruncated") == "true" else ""


def listed(address, region, folder, began):
    """The names of a folder's files, page by page, and whether these are all of them."""
    found, onward = listing(address, region, folder, PAGE)
    while onward and len(found) < NAMES and time.monotonic() - began < ENOUGH:
        try:
            more, onward = listing(address, region, folder, min(PAGE, NAMES - len(found)), onward)
        except Exception:   # what was listed is read all the same
            break
        found += more
    return found[:NAMES], not onward and len(found) <= NAMES


def same(value, wanted):
    """Whether a file's value is the one `where` names: a text without regard to case and to spaces around it, any other exactly."""
    if type(value) is not type(wanted):
        return False
    return value.strip().casefold() == wanted.strip().casefold() if isinstance(value, str) else value == wanted


def shown(data, fields, where):
    """What a job is shown of one file: (its words, ""), (None, "") for one that `where` passes over, or (None, why nothing of it can be shown)."""
    try:
        record = json.loads(data)
    except (ValueError, RecursionError):
        return None, "no JSON"
    if (fields or where) and not isinstance(record, dict):
        return None, "no JSON"
    if not all(name in record and same(record[name], value) for name, value in where.items()):
        return None, ""
    if not fields:
        return data.decode(json.detect_encoding(data), "replace"), ""   # read as json.loads read it: a file may be in UTF-16 too
    kept = {name: record[name] for name in fields if name in record}
    if not kept:
        return None, "no field"
    return json.dumps(kept, ensure_ascii=False).encode("utf-8", "replace").decode(), ""   # half a letter, which JSON can hold, is no text


def named(words, fields):
    """What a file's item is told apart by: what is shown of it, in whatever order. An order that changed, of `fields` or within a value, makes nothing new."""
    return common.digest(json.dumps(json.loads(words), ensure_ascii=False, sort_keys=True) if fields else words)


def read(request):
    began, common.wait = time.monotonic(), WAIT
    address, region, _, folder = place(request)
    names, whole = listed(address, region, folder, began)
    files = sorted((one for one in names if one[1].endswith(".json")), reverse=True)
    def fetched(name):
        if time.monotonic() - began > ENOUGH:
            return None, "not read"
        try:
            data = get(f"{address}/{urllib.parse.quote(name)}", region, common.MOST + 1)
        except Exception as error:
            return error, "failed"
        return shown(data, request.get("fields") or [], request.get("where") or {}) if len(data) <= common.MOST else (None, "failed")
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as several:
        told = list(several.map(fetched, [name for _, name in files[:FILES]]))
    failed = [said for said, why in told if why == "failed"]
    if failed and len(failed) == len(told) and isinstance(failed[0], Exception):   # no file can be read: the source can't be
        raise failed[0]
    items = [{"id": f"{name.removeprefix(folder)}@{named(words, request.get('fields'))}", "at": at, "text": words[:20_000]} for (at, name), (words, why) in zip(files, told) if words is not None and not why]
    count = lambda what: sum(why == what for _, why in told)
    older = len(files) - len(told) + count("not read")
    more = [said for number, said in ((not whole, f"only the first {len(names)} names were seen"), (older, f"older files not read: {older}"), (len(failed), f"{len(failed)} could not be read"),
                                      (count("no JSON"), f"no JSON object in {count('no JSON')}"), (count("no field"), f"none of its fields in {count('no field')}")) if number]
    return {"items": items, **({"more": "; ".join(more)} if more else {})}   # Nyx keeps 150 letters of it, and no file's name


def check(request):
    address, region, bucket, folder = place(request)
    listing(address, region, folder, 1)
    return {"as": f"a key that lists {bucket}/{folder}"}


common.serve(read=read, check=check)
