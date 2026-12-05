"""Build industry-level monthly heatmaps from final_irica.public.trade_clean."""
import json
import sys
from contextlib import closing
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from charts.trade_network_tvd import build as network

FIRST = network.month_id(network.YEARS.start - 1, 1)
DISPLAY = tuple(range(network.month_id(1400, 1), network.month_id(1404, 12) + 1))
MODES = {"mom": (1, 1), "yoy": (1, 12), "rolling": (3, 3)}
MEASURES = ("usd", "kg")


def inspect(cur, catalog):
    """Audit reports by flow, and missing keys/measure separately by industry."""
    cur.execute(f"""SELECT trade_type, year, month, industry_no,
                    array_agg(DISTINCT industry_title), array_agg(DISTINCT period_type),
                    array_agg(DISTINCT calculation_method), count(*),
                    count(*) FILTER (WHERE hs_code IS NULL OR hs_code !~ '^[0-9]{{8}}$'
                        OR NULLIF(trim(country),'') IS NULL OR NULLIF(trim(customs_name),'') IS NULL),
                    count(*) FILTER (WHERE dollar_value IS NULL OR dollar_value::text IN ('NaN','Infinity','-Infinity')),
                    count(*) FILTER (WHERE weight_kg IS NULL OR weight_kg::text IN ('NaN','Infinity','-Infinity')),
                    count(*) FILTER (WHERE dollar_value < 0), count(*) FILTER (WHERE weight_kg < 0)
                    {network.SCOPE} GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    keys = {label: key for key, label in network.FLOWS.items()}
    coverage = {f: set() for f in keys.values()}
    invalid = {f: {n: {m: set() for m in MEASURES} for n in catalog} for f in keys.values()}
    audit = {f: dict(rows=0, badKeys=0, badUSD=0, badKg=0, negativeUSD=0, negativeKg=0)
             for f in keys.values()}
    titles = {}
    for label, y, m, n, names, types, methods, *counts in cur:
        if types != ["MONTHLY"] or not set(methods) <= network.METHODS or not m or not 1 <= m <= 12:
            raise ValueError(f"Unexpected monthly source: {label}, {y}, {m}")
        if n not in catalog:
            raise ValueError(f"Review unassigned industry in {label}, {y}, {m}: {n}")
        for title in filter(None, names):
            if title.strip() and titles.setdefault(n, title) != title:
                raise ValueError(f"Conflicting source titles for industry {n}")
        flow, mid = keys[label], network.month_id(y, m)
        coverage[flow].add(mid)
        for key, count in zip(audit[flow], counts, strict=True):
            audit[flow][key] += count
        for measure, missing in zip(MEASURES, counts[2:4], strict=True):
            if counts[1] or missing:
                invalid[flow][n][measure].add(mid)
    return coverage, invalid, audit, catalog | titles


def read_industries(conn, flow):
    """Stream signed numeric totals one industry at a time in the same snapshot."""
    with conn.cursor(name="industry_months") as cur:
        cur.itersize = 30000
        cur.execute(f"""SELECT industry_no, year*12+month-1, hs_code, country, customs_name,
                        sum(dollar_value), sum(weight_kg) {network.SCOPE} AND trade_type = %s
                        GROUP BY 1,2,3,4,5 ORDER BY 1""", (network.FLOWS[flow],))
        for number, rows in groupby(cur, key=lambda row: row[0]):
            frame = pd.DataFrame.from_records(rows, columns=["industry", "month", *network.KEYS, *MEASURES])
            yield number, frame


def summary(points, level):
    def value(year, month):
        point = points[(year - 1400) * 12 + month - 1]
        return point["tvd"][level] if point else None

    months = [m for m in range(1, 13) if all(value(y, m) is not None for y in network.YEARS)]
    valid = {m: value(1404, m) for m in range(1, 13) if value(1404, m) is not None}
    peak = max(valid.values(), default=None)
    past = mean(value(y, m) for y in range(1400, 1404) for m in months) if months else None
    latest = mean(value(1404, m) for m in months) if months else None
    return dict(months=months, past=past, latest=latest, delta=latest-past if months else None,
                ratio=latest/past if past else None, peak=peak,
                peakMonths=[m for m, v in valid.items() if abs(v-peak) <= network.TOL])


def calculate(frame, coverage, measure):
    groups = {m: group for m, group in frame.groupby("month", sort=False)}
    periods, comparisons, summaries = {}, {}, {}
    for length in (1, 3):
        stats = []
        periods[length] = stats
        # A month is compared as far back as one year. Keep only the needed distributions.
        @lru_cache(maxsize=14)
        def window(end):
            ids = range(end-length+1, end+1)
            rows = [groups[m] for m in ids if m in groups]
            if not coverage.issuperset(ids):
                return {"status": "incomplete"}, None
            if not rows:
                return {"status": "absent"}, None
            info, projections = network.distribution_stats(pd.concat(rows), True, measure, (8,))
            info["active"] = info["active"][0]
            return info, projections

        modes = {k: lag for k, (width, lag) in MODES.items() if width == length}
        comparisons.update({mode: [] for mode in modes})
        for end in range(FIRST, DISPLAY[-1]+1):
            current_stats, current = window(end)
            stats.append(current_stats)
            if end < DISPLAY[0]:
                continue
            for mode, lag in modes.items():
                _, previous = window(end-lag)
                scores = network.compare(previous, current)
                point = None
                if scores is not None:
                    shared = [len(p.index.intersection(q.index, sort=False))
                              for p, q in zip(previous[0], current[0], strict=True)]
                    point = dict(tvd=scores[0], shared=shared)
                comparisons[mode].append(point)
        window.cache_clear()
        for mode in modes:
            summaries[mode] = [summary(comparisons[mode], i) for i in range(len(network.PROJECTIONS))]
    return dict(periods=periods, comparisons=comparisons, summary=summaries)


def build():
    catalog = {int(k): v for k, v in json.loads((HERE / "industries.json").read_text()).items()}
    if sorted(catalog) != list(range(1, 14)):
        raise ValueError("Expected the project's 13 industries")
    with closing(network.database()) as conn, conn, conn.cursor() as cur:
        coverage, invalid, audit, titles = inspect(cur, catalog)
        data = dict(industries=titles, first=FIRST, start=DISPLAY[0],
                    modes=MODES, coverage={f: sorted(ms) for f, ms in coverage.items()},
                    audit=audit, series={})
        for flow in network.FLOWS:
            scopes = {}
            for n, frame in read_industries(conn, flow):
                scopes[n] = {m: calculate(frame, coverage[flow] - invalid[flow][n][m], m)
                             for m in MEASURES}
            # Absent industries retain a named row. Their cells have no trade statistics.
            data["series"][flow] = scopes
            print(f"Completed {flow}: {len(scopes)} observed industries", flush=True)
    with TemporaryDirectory(dir=HERE) as folder:
        target = Path(folder) / "data.js"
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        target.write_text(f"const INDUSTRY_TVD = {payload};\n", encoding="utf-8")
        target.replace(HERE / "data.js")


if __name__ == "__main__":
    build()
