"""Recheck a paper's reported numbers and its source tables. Standard library only, runs offline.

A mismatch is a question to look into, not an error found, and never evidence of intent.
"""
import argparse
import csv
import json
import math
import random
import re
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree


class CheckError(ValueError):
    pass


# --- Reported numbers -------------------------------------------------------------------------

def reported(text, name="value"):
    """The range of true values that could have been rounded to this printed number.

    Takes text, because 0.30 and 0.3 are different claims. Both ends are included, so either way of
    rounding a half is allowed.
    """
    raw = str(text).strip().replace("\u2212", "-")
    scale = 100 if raw.endswith("%") else 1
    try:
        d = Decimal(raw.rstrip("% "))
    except InvalidOperation:
        raise CheckError(f"{name} is not a number: {text}") from None
    if not d.is_finite() or abs(d.adjusted()) > 30 or abs(d.as_tuple().exponent) > 30:
        raise CheckError(f"{name} is out of range: {text}")
    half = Fraction(10) ** d.as_tuple().exponent / 2
    return (Fraction(d) - half) / scale, (Fraction(d) + half) / scale


def whole(value, name, least=1):
    if type(value) != int or not least <= value <= 10**9:
        raise CheckError(f"{name} must be a whole number of at least {least}")
    return value


def whole_numbers(low, high, least=0, most=None):
    """Whole numbers inside a range, as a Python range."""
    top = math.floor(high) if most is None else min(most, math.floor(high))
    return range(max(least, math.ceil(low)), top + 1)


def answer(check, ok, detail, rule_out, **more):
    status = "cannot_tell" if ok is None else "consistent" if ok else "inconsistent"
    return {"check": check, "status": status, "detail": detail, **more, "rule_out_first": rule_out}


def check_percent(n, value, count=None):
    """Can a count out of n be reported as this percentage?"""
    whole(n, "n")
    text = str(value).strip()
    low, high = reported(text if text.endswith("%") else text + "%", "percentage")
    fits = whole_numbers(low * n, high * n, most=n)
    if count is None:
        ok, detail = bool(fits), f"Counts out of {n} that give {value}: {spell(fits)}"
    else:
        ok = whole(count, "count", 0) in fits
        detail = f"{count}/{n} is {100 * count / n:.4g}%. Counts that give {value}: {spell(fits)}"
    return answer("percent", ok, detail, "A different denominator, missing data, weighting or adjustment")


def spell(r):
    return "none" if not r else str(r[0]) if len(r) == 1 else f"{r[0]} to {r[-1]}"


def check_mean(n, mean, sd=None, items=1):
    """GRIM and GRIMMER: can n whole-number answers have this mean, and this standard deviation?"""
    whole(n, "n", 1 if sd is None else 2)
    whole(items, "items")
    rule_out = "Data that are not whole numbers, missing answers, weighting, or an SE printed as an SD"
    low, high = reported(mean, "mean")
    lowest = math.ceil(low * n * items)
    totals = range(lowest, math.floor(high * n * items) + 1)
    if not totals:
        near = [f"{(lowest - 1) / (n * items):.6g}", f"{lowest / (n * items):.6g}"]
        return answer("mean", False, f"No whole-number total gives a mean of {mean}. Nearest possible means: {' and '.join(near)}", rule_out)
    if sd is None:
        return answer("mean", True, f"A total of {spell(totals)} gives a mean of {mean}", rule_out)
    sd_low, sd_high = reported(sd, "SD")
    if sd_high < 0:
        raise CheckError("SD cannot be negative")
    sd_low = max(sd_low, Fraction(0))
    if len(totals) > 20000:
        return answer("mean_sd", None, "The sample is too large for this rounding to rule anything out", rule_out)
    for total in totals:
        # The sum of squares must be whole, odd or even like the total, and no smaller than an even spread gives.
        centre = Fraction(total * total, n)
        least = (n - 1) * (sd_low * items) ** 2 + centre
        most = (n - 1) * (sd_high * items) ** 2 + centre
        share, left = divmod(total, n)
        floor = n * share * share + left * (2 * share + 1)
        squares = max(floor, math.ceil(least))
        if (squares - total) % 2:
            squares += 1
        if squares <= most:
            return answer("mean_sd", True, f"Possible, for example with total {total} and sum of squares {squares}. The scale's limits were not checked", rule_out)
    return answer("mean_sd", False, f"A mean of {mean} is possible, but not together with an SD of {sd}", rule_out)


def check_auc(positives, negatives, auc):
    """An area under the curve from ranked cases can only take certain values."""
    steps = 2 * whole(positives, "positives") * whole(negatives, "negatives")
    low, high = reported(auc, "AUC")
    fits = whole_numbers(low * steps, high * steps, most=steps)
    return answer("auc", bool(fits), f"The AUC must be a multiple of 1/{steps}. Multiples that round to {auc}: {spell(fits)}",
                  "An AUC averaged over folds, smoothed, weighted, time-dependent or from another set of cases")


def check_confusion(positives, negatives, **rates):
    """Is there one confusion matrix that gives every reported rate?"""
    whole(positives, "positives")
    whole(negatives, "negatives")
    given = {k: reported(v, k) for k, v in rates.items() if v is not None}
    unknown = set(given) - {"sensitivity", "specificity", "accuracy", "precision"}
    if unknown or not given:
        raise CheckError("Give at least one of sensitivity, specificity, accuracy or precision")

    def options(name, size):
        if name not in given:
            return range(size + 1)
        return whole_numbers(given[name][0] * size, given[name][1] * size, most=size)

    hits, clears = options("sensitivity", positives), options("specificity", negatives)
    if len(hits) * len(clears) > 3_000_000:
        raise CheckError("Too many possibilities. Give sensitivity or specificity")
    found = []
    for tp in hits:
        for tn in clears:
            fp = negatives - tn
            if "accuracy" in given and not given["accuracy"][0] <= Fraction(tp + tn, positives + negatives) <= given["accuracy"][1]:
                continue
            if "precision" in given and (tp + fp == 0 or not given["precision"][0] <= Fraction(tp, tp + fp) <= given["precision"][1]):
                continue
            found.append({"tp": tp, "fn": positives - tp, "tn": tn, "fp": fp})
            if len(found) == 3:
                break
        if len(found) == 3:
            break
    return answer("confusion", bool(found), "Some tables that fit are listed" if found else "No single table gives all the reported rates",
                  "Rates averaged over folds or classes, different thresholds, or different cases for each rate", examples=found)


def beta_tail(x, a, b):
    """Regularised incomplete beta function, by continued fraction."""
    if x <= 0 or x >= 1:
        return float(x >= 1)
    if x > (a + 1) / (a + b + 2):
        return 1 - beta_tail(1 - x, b, a)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)) / a
    tiny = 1e-300
    c, d, total = 1.0, 0.0, 1.0
    for i in range(20000):
        m = i // 2
        if i == 0:
            term = 1.0
        elif i % 2 == 0:
            term = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            term = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1 / ((1 + term * d) or tiny)
        c = (1 + term / c) or tiny
        total *= c * d
        if i and abs(c * d - 1) < 1e-14:
            return front * (total - 1)
    raise CheckError("The p-value did not converge")


def gamma_tail(a, x):
    """Upper regularised incomplete gamma function."""
    if x <= 0:
        return 1.0
    front = math.exp(a * math.log(x) - x - math.lgamma(a))
    if x < a + 1:
        term = total = 1 / a
        k = a
        while abs(term) > abs(total) * 1e-16:
            k += 1
            term *= x / k
            total += term
        return 1 - front * total
    tail, b = 0.0, x + 1 - a
    steps = int(200 + 20 * math.sqrt(a))
    for i in range(steps, 0, -1):
        tail = -i * (i - a) / (b + 2 * i + tail)
    return front / (b + tail)


def p_value(test, stat, df=None, df2=None):
    """Two-sided for t, z and r. Upper tail for chi2 and F."""
    if test == "z":
        return math.erfc(abs(stat) / math.sqrt(2))
    if test == "t":
        return beta_tail(df / (df + stat * stat), df / 2, 0.5)
    if test == "r":
        return beta_tail(max(0.0, 1 - stat * stat), df / 2, 0.5)
    if test == "chi2":
        return gamma_tail(df / 2, stat / 2)
    return beta_tail(df2 / (df2 + df * stat), df2 / 2, df / 2)


def check_p(test, stat, p, df=None, df2=None):
    """statcheck: does the reported p-value follow from the reported statistic?"""
    if test not in ("t", "z", "r", "chi2", "f"):
        raise CheckError("test must be t, z, r, chi2 or f")
    for name, value, needed in (("df", df, test != "z"), ("df2", df2, test == "f")):
        if needed and (value is None or not 0 < value <= 1e7):
            raise CheckError(f"{name} is needed and must be positive")
    low, high = map(float, reported(stat, "statistic"))
    if test in ("chi2", "f") and high < 0:
        raise CheckError("chi2 and F cannot be negative")
    if test == "r" and (low >= 1 or high <= -1):
        raise CheckError("r must be between -1 and 1")
    nearest = 0.0 if low <= 0 <= high else min(abs(low), abs(high))
    furthest = max(abs(low), abs(high))
    if test in ("chi2", "f"):
        nearest, furthest = max(0.0, low), high
    elif test == "r":
        furthest = min(1.0, furthest)
    least, most = p_value(test, furthest, df, df2), p_value(test, nearest, df, df2)
    sign, number = re.fullmatch(r"\s*(<=|>=|[<>=\u2264\u2265])?\s*(.*?)\s*", str(p)).groups()
    p_low, p_high = map(float, reported(number, "p"))
    printed = float(Decimal(number.rstrip("% "))) / (100 if number.endswith("%") else 1)
    if not 0 <= printed <= 1:
        raise CheckError("p must be between 0 and 1")
    if sign in ("<", "<=", "\u2264"):
        p_low, p_high = 0.0, printed
    elif sign in (">", ">=", "\u2265"):
        p_low, p_high = printed, 1.0

    def agrees(a, b):
        return a <= p_high * (1 + 1e-9) and b >= p_low * (1 - 1e-9)

    ok = agrees(least, most)
    more = {"computed_p": [least, most]}
    if not ok:
        if test in ("t", "z", "r") and agrees(least / 2, most / 2):
            more["one_sided_matches"] = True
        claimed = p_high <= 0.05 if sign in ("<", "<=", "\u2264") else printed < 0.05
        if sign not in (">", ">=", "\u2265") or printed >= 0.05:
            more["crosses_0.05"] = claimed and least > 0.05 or not claimed and most < 0.05
    return answer("p_value", ok, f"The statistic gives p from {least:.4g} to {most:.4g}. Reported: {p}",
                  "A one-sided test, a correction for multiple tests, a different test, or rounded degrees of freedom", **more)


# --- Source tables ----------------------------------------------------------------------------

MAX_BYTES = 60_000_000
MAX_CELLS = 400_000
MIN_ROWS = 6          # shortest match worth reporting
MIN_DISTINCT = 4      # different values it must contain
MAX_WORK = 60_000_000


def letters(i):
    name = ""
    i += 1
    while i:
        i, rest = divmod(i - 1, 26)
        name = chr(65 + rest) + name
    return name


def number(text):
    """A finite number, tidied so that 0.30000000000000004 counts as 0.3."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return float(f"{value:.12g}") if math.isfinite(value) else None


def read_text(path):
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    first = text.split("\n", 1)[0]
    rows = csv.reader(text.splitlines(), delimiter=max("\t,;", key=first.count))
    cells = {(r, c): v.strip() for r, row in enumerate(rows) for c, v in enumerate(row) if v.strip()}
    return {path.name: (cells, set())}


def read_xlsx(path):
    """Stored values from a workbook. Formulas are noted, never run."""
    space = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    link = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as z:
        sizes = {i.filename: i.file_size for i in z.infolist()}

        def part(name):
            if sizes.get(name, 0) > MAX_BYTES:
                raise CheckError(f"{path.name} is too large. Save the part you need as CSV")
            data = z.read(name)
            if b"<!DOCTYPE" in data[:2000]:
                raise CheckError(f"{path.name} contains unexpected XML")
            return ElementTree.fromstring(data)

        shared = []
        if "xl/sharedStrings.xml" in sizes:
            shared = ["".join(t.text or "" for t in s.iter(space + "t")) for s in part("xl/sharedStrings.xml")]
        targets = {r.get("Id"): r.get("Target") for r in part("xl/_rels/workbook.xml.rels")}
        sheets = {}
        for sheet in part("xl/workbook.xml").iter(space + "sheet"):
            target = targets[sheet.get(link)]
            name = target.lstrip("/") if target.startswith("/") else "xl/" + target
            if "worksheets/" not in name:
                continue        # a chart sheet
            cells, formulas = {}, set()
            row = -1
            for line in part(name).iter(space + "row"):
                row = int(line.get("r")) - 1 if line.get("r") else row + 1
                col = -1
                for cell in line.iter(space + "c"):
                    ref = re.match(r"[A-Z]+", cell.get("r") or "")
                    col = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(ref.group()))) - 1 if ref else col + 1
                    value, kind = cell.findtext(space + "v"), cell.get("t")
                    if kind == "s" and value is not None:
                        value = shared[int(value)]
                    elif kind == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter(space + "t"))
                    elif kind in ("b", "e"):
                        value = None
                    if cell.find(space + "f") is not None:
                        formulas.add((row, col))
                    if value not in (None, ""):
                        cells[row, col] = value
            sheets[f"{path.name}:{sheet.get('name')}"] = (cells, formulas)
    return sheets


def lines(path, by_row=False):
    """Every column (or row) that holds numbers: a label, {position: value} and where formulas are."""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise CheckError(f"{path.name} is too large. Save the part you need as CSV")
    try:
        sheets = read_xlsx(path) if path.suffix.lower() in (".xlsx", ".xlsm") else read_text(path)
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError, csv.Error) as e:
        raise CheckError(f"Could not read {path.name}: {e}") from None
    out = []
    for sheet, (cells, formulas) in sheets.items():
        found, headings = defaultdict(dict), {}
        for (r, c), text in sorted(cells.items()):
            line, place = (r, c) if by_row else (c, r)
            value = number(text)
            if value is not None:
                found[line][place] = value
            elif line not in found:
                headings[line] = text[:60]
        for line, values in sorted(found.items()):
            out.append({"sheet": sheet, "line": line, "by_row": by_row, "heading": headings.get(line, ""), "values": values,
                        "formulas": {(c if by_row else r) for r, c in formulas if (r if by_row else c) == line}})
    return out


def where(line, first, last):
    if line["by_row"]:
        cells = f"{letters(first)}{line['line'] + 1}:{letters(last)}{line['line'] + 1}"
    else:
        cells = f"{letters(line['line'])}{first + 1}:{letters(line['line'])}{last + 1}"
    return {"sheet": line["sheet"], "cells": cells, "heading": line["heading"]}


def usable(line):
    """Enough varied numbers to compare, and not just a counter or a time axis."""
    items = sorted(line["values"].items())
    if len(items) < MIN_ROWS or len({v for _, v in items}) < MIN_DISTINCT:
        return False
    steps = Counter(f"{(b[1] - a[1]) / (b[0] - a[0]):.9g}" for a, b in zip(items, items[1:]))
    return steps.most_common(1)[0][1] < 0.8 * (len(items) - 1)


def decimals(values):
    return max(max(0, -Decimal(repr(v)).normalize().as_tuple().exponent) for v in values)


def near(a, b, slack=0.0):
    return abs(a - b) <= slack + 1e-9 * max(abs(a), abs(b))


def best_factor(pairs, half):
    """The factor that fits the most pairs, allowing for rounding in the second value."""
    edges = []
    for a, b in pairs:
        slack = half + 1e-9 * abs(b)
        low, high = sorted(((b - slack) / a, (b + slack) / a))
        edges += [(low, 0), (high, 1)]
    edges.sort()
    count = most = 0
    best = None
    for k, (at, closes) in enumerate(edges):
        if closes:
            count -= 1
        else:
            count += 1
            if count > most:
                most, best = count, (at + edges[k + 1][0]) / 2
    return best if most >= 3 else None


def match_pair(x, y, places):
    """Best rule linking two lines position by position: a copy, a constant added or a constant factor.

    The constant is chosen on every second row only, so the remaining rows are a fair test of it.
    """
    rows = [r for r in x if r in y and (x[r] or y[r])]
    if len(rows) < MIN_ROWS:
        return None
    half = 0.5 * 10.0 ** -places
    fit, test = rows[::2], rows[1::2]
    rules = [("copy", 0.0)]
    shift, votes = Counter(f"{y[r] - x[r]:.9g}" for r in fit).most_common(1)[0]
    if votes >= 3 and float(shift):
        rules.append(("shift", float(shift)))
    spread = max(y[r] for r in rows) - min(y[r] for r in rows)
    # With coarse values, rounding alone would let almost any factor fit.
    factor = best_factor([(x[r], y[r]) for r in fit if x[r] and y[r]], half) if half <= 0.01 * spread else None
    if factor is not None and not near(factor, 1):
        rules.append(("scale", factor))
    top = None
    for kind, k in rules:
        def holds(r):
            if kind == "copy":
                return x[r] == y[r]
            return near(x[r] + k, y[r]) if kind == "shift" else near(x[r] * k, y[r], half)
        hit = [r for r in rows if holds(r)]
        if len({x[r] for r in hit}) < MIN_DISTINCT or len({y[r] for r in hit}) < MIN_DISTINCT:
            continue
        if len(hit) >= MIN_ROWS and len(hit) >= 0.6 * len(rows) and (top is None or len(hit) > len(top["hit"])):
            top = {"rule": kind, "constant": k, "rows": rows, "hit": hit,
                   "held_out": [len(set(test) & set(hit)), len(test)]}
    return top


def find_runs(data):
    """The same sequence of numbers in two different places, forwards or reversed."""
    seqs = [sorted(d.items()) for d in data]
    windows = defaultdict(list)
    for i, seq in enumerate(seqs):
        values = [v for _, v in seq]
        for s in range(len(values) - MIN_ROWS + 1):
            piece = tuple(values[s:s + MIN_ROWS])
            if len(set(piece)) >= MIN_DISTINCT:
                windows[piece].append((i, s))
    found, done = [], set()
    for piece, places in windows.items():
        if len(places) > 50:
            continue        # a common filler pattern
        pairs = [(a, b, 1) for k, a in enumerate(places) for b in places[k + 1:]]
        pairs += [(a, b, -1) for a in places for b in windows.get(piece[::-1], ()) if a < b]
        for (i, s), (j, t), way in pairs:
            if way == -1:
                t += MIN_ROWS - 1
            if (i, s, j, t, way) in done:
                continue
            a, b = seqs[i], seqs[j]
            while s > 0 and 0 <= t - way < len(b) and a[s - 1][1] == b[t - way][1]:
                s, t = s - 1, t - way
            size = 0
            while s + size < len(a) and 0 <= t + way * size < len(b) and a[s + size][1] == b[t + way * size][1]:
                done.add((i, s + size, j, t + way * size, way))
                size += 1
            ends = sorted((t, t + way * (size - 1)))
            if i == j and ends[0] <= s + size - 1:
                continue    # overlaps itself, so a repeating pattern rather than a second copy
            if way == 1 and a[s][0] == b[t][0] and i != j:
                continue    # same rows, so already covered by match_pair
            found.append({"a": (i, a[s][0], a[s + size - 1][0]), "b": (j, b[ends[0]][0], b[ends[1]][0]),
                          "size": size, "reversed": way == -1})
    # Labels such as years or doses repeat many times, so keep the longest run for each pair of lines.
    best, count = {}, Counter()
    for run in found:
        pair = (run["a"][0], run["b"][0])
        count[pair] += 1
        if pair not in best or run["size"] > best[pair]["size"]:
            best[pair] = run
    return [{**run, "others": count[pair] - 1} for pair, run in best.items()]


def search(data, places):
    pairs = []
    for i in range(len(data)):
        for j in range(i + 1, len(data)):
            m = match_pair(data[i], data[j], places[j])
            if m:
                pairs.append((i, j, m))
    return pairs, find_runs(data)


def scan(paths, by_row=False, rounds=99, seed=1):
    """Look for numbers that match across columns that should have been measured separately."""
    every = [line for p in paths for line in lines(p, by_row)]
    kept = [line for line in every if usable(line)]
    cells = sum(len(line["values"]) for line in every)
    if cells > MAX_CELLS:
        raise CheckError(f"{cells} numbers is too many to scan at once. Split the files")
    data = [line["values"] for line in kept]
    size = sum(map(len, data))
    work = 3 * size * len(data)
    if work > MAX_WORK:
        raise CheckError("Too many columns to compare at once. Split the files")
    places = [decimals(d.values()) for d in data]
    pairs, runs = search(data, places)
    # Would the same search find matches this long if the numbers had no order? Shuffle and repeat it.
    done, best_pair, best_run = 0, [], []
    if pairs or runs:
        done = max(1, min(rounds, MAX_WORK // max(1, work)))
        rng = random.Random(seed)
        for _ in range(done):
            mixed = []
            for d in data:
                values = list(d.values())
                rng.shuffle(values)
                mixed.append(dict(zip(d, values)))
            p, r = search(mixed, places)
            best_pair.append(max((len(m["hit"]) for _, _, m in p), default=0))
            best_run.append(max((x["size"] for x in r), default=0))
    matches = []
    for i, j, m in pairs:
        hit = set(m["hit"])
        misses = [r for r in m["rows"] if r not in hit]
        a, b = kept[i], kept[j]
        matches.append({
            "rule": m["rule"], "constant": None if m["rule"] == "copy" else float(f"{m['constant']:.9g}"),
            "a": where(a, m["rows"][0], m["rows"][-1]), "b": where(b, m["rows"][0], m["rows"][-1]),
            "matching": len(hit), "compared": len(m["rows"]), "matching_in_held_out_rows": m["held_out"],
            "exceptions": [{"at": letters(r) if by_row else r + 1, "a": a["values"][r], "b": b["values"][r]} for r in misses[:20]],
            "has_formulas": bool((a["formulas"] | b["formulas"]) & set(m["rows"])),
            "as_long_when_shuffled": f"{sum(x >= len(hit) for x in best_pair)} of {done}"})
    for r in runs:
        (i, s, e), (j, t, u) = r["a"], r["b"]
        matches.append({
            "rule": "repeated_sequence", "reversed": r["reversed"], "a": where(kept[i], s, e), "b": where(kept[j], t, u),
            "matching": r["size"], "compared": r["size"], "shorter_repeats_in_same_lines": r["others"],
            "has_formulas": any(s <= f <= e for f in kept[i]["formulas"]) or any(t <= f <= u for f in kept[j]["formulas"]),
            "as_long_when_shuffled": f"{sum(x >= r['size'] for x in best_run)} of {done}"})
    matches.sort(key=lambda m: -m["matching"])
    return {
        "scanned": {"files": [Path(p).name for p in paths], "numbers": cells, "lines_compared": len(kept),
                    "pairs_compared": len(kept) * (len(kept) - 1) // 2,
                    "skipped": [where(x, min(x["values"]), max(x["values"])) for x in every if not usable(x)][:50],
                    "skipped_total": len(every) - len(kept)},
        "matches_total": len(matches), "matches": matches[:50],
        "not_covered": "Skipped lines (too short, too few different values, or evenly spaced), text cells, images, and matches between rows that do not line up unless the numbers are identical.",
        "rule_out_first": "Labels that should repeat, such as years, doses, times or sample numbers; unit conversion, normalising, a calculated column, a shared control, the same samples shown twice, sorted data, or disclosed simulation. Shuffling does not account for smooth or strongly related data.",
    }


def main():
    a = argparse.ArgumentParser(description=__doc__)
    sub = a.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("percent", help="Can a count out of n give this percentage?")
    s.add_argument("--n", type=int, required=True); s.add_argument("--value", required=True); s.add_argument("--count", type=int)
    s = sub.add_parser("mean", help="Can whole-number data have this mean and SD?")
    s.add_argument("--n", type=int, required=True); s.add_argument("--mean", required=True); s.add_argument("--sd")
    s.add_argument("--items", type=int, default=1, help="Questions averaged for each person")
    s = sub.add_parser("p", help="Does the p-value follow from the test statistic?")
    s.add_argument("--test", choices=("t", "z", "r", "chi2", "f"), required=True); s.add_argument("--stat", required=True)
    s.add_argument("--df", type=float); s.add_argument("--df2", type=float); s.add_argument("--p", required=True, help='As printed, such as 0.030 or "<.001"')
    s = sub.add_parser("auc", help="Is this AUC possible with these numbers of cases?")
    s.add_argument("--positives", type=int, required=True); s.add_argument("--negatives", type=int, required=True); s.add_argument("--auc", required=True)
    s = sub.add_parser("confusion", help="Does one table of cases give all the reported rates?")
    s.add_argument("--positives", type=int, required=True); s.add_argument("--negatives", type=int, required=True)
    for name in ("sensitivity", "specificity", "accuracy", "precision"):
        s.add_argument("--" + name)
    s = sub.add_parser("scan", help="Look for repeated or shifted numbers in CSV, TSV or XLSX files")
    s.add_argument("files", nargs="+"); s.add_argument("--by-row", action="store_true", help="Compare rows instead of columns")
    args = vars(a.parse_args())
    run = {"percent": check_percent, "mean": check_mean, "p": check_p, "auc": check_auc, "confusion": check_confusion}
    cmd = args.pop("cmd")
    try:
        out = scan(args["files"], args["by_row"]) if cmd == "scan" else run[cmd](**args)
    except (CheckError, OSError) as e:
        raise SystemExit(str(e)) from None
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
