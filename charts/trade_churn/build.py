"""Rebuild the Trade Churn gallery snapshot with the project .venv and .env."""
import json
import re
import unicodedata
from collections import Counter, defaultdict
from decimal import getcontext
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import psycopg2
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
FIRST, LAST = 1399, 1404
FLOWS = {"export": "صادرات", "import": "واردات"}
METHODS = {"MONTHLY_NON_CUMULATIVE", "CUMULATIVE_DIFFERENCE",
           "CUMULATIVE_DISAPPEARANCE_REVERSAL"}
LEVELS = {"product": [], "country": ["country"], "customs": ["customs_name"],
          "full": ["country", "customs_name"]}
SCOPE = "FROM public.trade_clean WHERE year BETWEEN 1399 AND 1404"
getcontext().prec = 80  # Keep signed PostgreSQL numeric increments through cancellation.


def coverage(cur):
    cur.execute(f"""SELECT trade_type, year, month, period_type, calculation_method,
                    count(*), count(*) FILTER (WHERE dollar_value < 0),
                    count(*) FILTER (WHERE dollar_value = 0),
                    count(*) FILTER (WHERE dollar_value IS NULL),
                    count(*) FILTER (WHERE source_rows > 1),
                    count(*) FILTER (WHERE industry_no IS NULL OR NULLIF(trim(industry_title),'') IS NULL)
                    {SCOPE} GROUP BY 1,2,3,4,5""")
    months = {key: defaultdict(set) for key in FLOWS}
    audit = Counter()
    keys = {label: key for key, label in FLOWS.items()}
    for label, y, m, period, method, *counts in cur:
        if period != "MONTHLY" or method not in METHODS or not (m and 1 <= m <= 12):
            raise ValueError(f"Unexpected monthly source: {y}, {m}, {period}, {method}")
        months[keys[label]][y].add(m)
        audit.update(dict(zip(("rows", "negative", "zero", "missingUSD", "multiSource", "missingIndustry"), counts)))
    if audit["missingUSD"]:
        raise ValueError("Missing dollar values: review before determining positive net activity")
    common = set.intersection(*(months[f][y] for f in FLOWS for y in range(FIRST, LAST + 1)))
    end = next((m - 1 for m in range(1, 13) if m not in common), 12)
    if not end:
        raise ValueError("No comparable year-to-date window")
    return months, end, audit


def periods(months, end):
    """Use true calendar predecessors, including across year boundaries."""
    result = {}
    for mode, step in (("annual", 12), ("quarter", 3), ("month", 1)):
        complete = set()
        for year in range(FIRST, LAST + 1):
            for start in range(1, 13, step):
                length = end if mode == "annual" else step
                if set(range(start, start + length)) <= months[year]:
                    complete.add((year * 12 + start - 1) // step)
        first = (FIRST + 1) * 12 // step
        last = max(complete, default=first - 1)
        result[mode] = [(p, p in complete and p - 1 in complete) for p in range(first, last + 1)]
    return result


def normalized_label(label):
    label = unicodedata.normalize("NFKC", label).translate(str.maketrans("يىك", "ییک"))
    return re.sub(r"[\s\u200c\u200dـ]+", "", label)


def spelling_candidates(names):
    variants = defaultdict(set)
    for name in names:
        variants[normalized_label(name)].add(name)
    return [sorted(v) for v in variants.values() if len(v) > 1]


def code_candidates(cur, end):
    # Same description uniquely identifies a different HS8 in adjacent windows,
    # and both codes leave/enter the observed vocabulary, across both flows.
    cur.execute(f"""SELECT DISTINCT year, hs_code, hs_text {SCOPE}
                    AND month <= %s AND NULLIF(trim(hs_text), '') IS NOT NULL""", (end,))
    descriptions = defaultdict(lambda: defaultdict(set))
    for year, code, label in cur:
        descriptions[year][normalized_label(label)].add(code)
    cur.execute(f"SELECT DISTINCT year, hs_code {SCOPE} AND month <= %s", (end,))
    codes = defaultdict(set)
    for year, code in cur:
        codes[year].add(code)
    counts = {}
    for year in range(FIRST + 1, LAST + 1):
        previous, current = descriptions[year - 1], descriptions[year]
        pairs = set()
        for label in previous.keys() & current.keys():
            if len(previous[label]) == len(current[label]) == 1:
                a, b = next(iter(previous[label])), next(iter(current[label]))
                if a not in codes[year] and b not in codes[year - 1]:
                    pairs.add((a, b))
        counts[year] = len(pairs)
    return counts


def read_flow(conn, flow, end, audit, names):
    # A server-side cursor bounds transfer memory. Factorize repeated strings per
    # chunk, then reconcile categories across chunks when concatenating.
    columns = ["year", "month", "industry", "hs", "country", "customs_name", "usd"]
    dimensions = ["hs", "country", "customs_name"]
    dictionaries = {d: {} for d in dimensions}
    chunks = []
    with conn.cursor(name="churn_rows") as cur:
        cur.execute(f"""SELECT year, month, industry_no, hs_code, country, customs_name, dollar_value
                        {SCOPE} AND trade_type = %s""", (FLOWS[flow],))
        while rows := cur.fetchmany(40000):
            chunk = pd.DataFrame.from_records(rows, columns=columns)
            for dimension in dimensions:
                values = dictionaries[dimension]
                labels = chunk[dimension].dropna().unique()
                for item in labels:
                    if item.strip() and item not in values:
                        values[item] = len(values)
                chunk[dimension] = chunk[dimension].map(values).fillna(-1).astype('int32')
            chunks.append(chunk)
    frame = pd.concat(chunks, ignore_index=True)
    del chunks
    audit["duplicateExtras"] += int(frame.duplicated(["year", "month", *dimensions]).sum())
    for col in dimensions:
        audit["missing_" + col] += int((frame[col] < 0).sum())
    changes = {}
    latest = frame.loc[(frame.year >= LAST - 1) & (frame.month <= end)]
    for col in names:
        names[col].update(dictionaries[col])
        before = set(latest.loc[latest.year == LAST - 1, col]) - {-1}
        after = set(latest.loc[latest.year == LAST, col]) - {-1}
        changes[col] = [len(after - before), len(before - after)]
    audit.setdefault("nameChanges", {})[flow] = changes
    frame = frame.loc[(frame.usd != 0) & (frame.hs >= 0)].copy()
    valid = {i: code for code, i in dictionaries["hs"].items() if re.fullmatch(r"[0-9]{8}", code)}
    if len(valid) != len(dictionaries["hs"]):
        raise ValueError("Unexpected HS code format")
    frame["hs"] = frame.hs.map(valid).astype("category")
    return frame


def compare(active, calendar):
    rows = []
    empty = frozenset()
    for period, comparable in calendar:
        if not comparable:
            rows.append(None)
            continue
        prev, curr = active.get(period - 1, empty), active.get(period, empty)
        rows.append([len(prev), len(curr), len(prev & curr)])
    return rows


def calculate(frame, calendar, end):
    result = {}
    month_id = frame.year * 12 + frame.month - 1
    period_ids = {"month": month_id, "quarter": month_id // 3, "annual": frame.year}
    for size in (2, 4, 6, 8):
        hs = frame.hs if size == 8 else frame.hs.astype(str).str[:size]
        product = pd.Series(pd.factorize(hs)[0], index=frame.index)
        for level, dims in LEVELS.items():
            valid = pd.Series(True, index=frame.index)
            for dim in dims:
                valid &= frame[dim] >= 0
            keys = [product, *(frame[d] for d in dims)]
            relationship = frame.groupby(keys, sort=False, observed=True).ngroup()
            for mode, ids in period_ids.items():
                select = valid & (frame.month <= end) if mode == "annual" else valid
                totals = frame.usd[select].groupby([ids[select], relationship[select]], sort=False).sum()
                positive = totals[totals > 0]
                active = {p: set(s.index.get_level_values(1))
                          for p, s in positive.groupby(level=0, sort=False)}
                result[f"{size}/{level}/{mode}"] = compare(active, calendar[mode])
    return result


def build():
    cfg = dotenv_values(HERE.parents[1] / ".env")
    if cfg["DB_NAME"] != "final_irica":
        raise ValueError("Expected DB_NAME=final_irica")
    conn = psycopg2.connect(dbname=cfg["DB_NAME"], host=cfg["DB_HOST"], port=cfg["DB_PORT"],
                            user=cfg["DB_USER"], password=cfg["DB_PASSWORD"], connect_timeout=10,
                            options="-c default_transaction_read_only=on")
    conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
    try:
        with conn, conn.cursor() as cur:
            months, end, audit = coverage(cur)
            cur.execute(f"SELECT DISTINCT industry_no, industry_title {SCOPE} ORDER BY 1,2")
            industries = {}
            for number, title in cur:
                if number is not None and title:
                    if number in industries and industries[number] != title:
                        raise ValueError(f"Conflicting titles for industry {number}")
                    industries[number] = title
            data = dict(end=end, industries=industries, calendar={}, series={}, audit=audit)
            audit["codePairs"] = code_candidates(cur, end)
            names = {"country": set(), "customs_name": set()}
            for flow in FLOWS:
                frame = read_flow(conn, flow, end, audit, names)
                calendar = periods(months[flow], end)
                data["calendar"][flow] = {m: [p for p, _ in entries] for m, entries in calendar.items()}
                data["series"][flow] = {}
                for industry in ["all", *industries]:
                    subset = frame if industry == "all" else frame[frame.industry == industry]
                    data["series"][flow][industry] = calculate(subset, calendar, end)
                print(f"Completed {flow}", flush=True)
                del frame, subset
            for key, labels in names.items():
                groups = sorted(spelling_candidates(labels))
                audit[key + "Variants"] = {"count": len(groups), "example": groups[:1]}
    finally:
        conn.close()
    out = HERE / "data.js"
    with TemporaryDirectory(dir=HERE) as folder:
        staging = Path(folder) / out.name
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        staging.write_text("const TRADE_CHURN = " + payload + ";\n", encoding="utf-8")
        staging.replace(out)


if __name__ == "__main__":
    build()
