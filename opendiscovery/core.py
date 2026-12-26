"""Shared vocabulary and input validation for research packages and reviews."""
import urllib.parse
from . import checks, disciplines

KINDS = {"audit", "discovery", "replication", "citation"}
CATEGORIES = {"numerical", "statistical", "methodological", "citation", "contradiction", "replication", "hypothesis", "negative_result"}
VERDICTS = {"support", "reject", "uncertain"}
CHECKED = {"numbers", "statistics", "methods", "citations", "data", "registration", "code", "proof", "images"}
OUTCOMES = {"no_problem_found", "possible_problem", "could_not_check"}
RELATIONS = {"supports", "contradicts", "extends", "uncertain"}


class Error(ValueError):
    pass


def val(x, name, limit=4000, minimum=1):
    if not isinstance(x, str) or not minimum <= len(x.strip()) <= limit:
        raise Error(f"{name}: expected {minimum}–{limit} characters")
    return x.strip()


def fields(x, name, allowed):
    """Require an object with only known fields, so nothing unscreened rides along in a package."""
    if not isinstance(x, dict):
        raise Error(f"{name}: expected an object")
    extra = sorted(str(k) for k in set(x) - set(allowed))
    if extra:
        raise Error(f"{name}: unexpected fields: " + ", ".join(extra)[:200])
    return x


def items(x, name, low, high):
    if not isinstance(x, list) or not low <= len(x) <= high:
        raise Error(f"{name}: expected a list of {low}–{high} entries")
    return x


def url(x):
    x = val(x, "URL", 1500)
    p = urllib.parse.urlsplit(x)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise Error("Evidence must use an HTTPS source URL")
    return x


def resolve_disciplines(ids):
    try:
        return disciplines.resolve(ids)
    except ValueError as e:
        raise Error(str(e)) from None


def evidence(v):
    out = []
    for x in items(v, "evidence", 1, 20):
        fields(x, "evidence entry", ("url", "locator", "observation"))
        out.append({"url": url(x.get("url")), "locator": val(x.get("locator"), "locator", 400), "observation": val(x.get("observation"), "observation", 2500)})
    return out


def calculation(v):
    try:
        return checks.check(v)
    except checks.CheckError as e:
        raise Error(str(e)) from None
