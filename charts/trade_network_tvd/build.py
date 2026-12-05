"""ساخت داده‌های ایستای تحلیل فاصلهٔ تغییرات کل شبکهٔ تجارت."""
import json
from collections import defaultdict
from decimal import Decimal, getcontext
from functools import lru_cache
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import pandas as pd
import psycopg2
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
YEARS = range(1400, 1405)
FLOWS = {"import": "واردات", "export": "صادرات"}
SCOPE = "FROM public.trade_clean WHERE year BETWEEN 1399 AND 1404"
METHODS = {"MONTHLY_NON_CUMULATIVE", "CUMULATIVE_DIFFERENCE",
           "CUMULATIVE_DISAPPEARANCE_REVERSAL"}
SIZES = (2, 4, 6, 8)
KEYS = ["hs", "country", "customs"]
PROJECTIONS = (("hs",), ("country",), ("customs",),
               ("hs", "country"), ("hs", "customs"), tuple(KEYS))
INEQUALITIES = ((5, 3), (5, 4), (3, 0), (3, 1), (4, 0), (4, 2))
TOL = 1e-9
ZERO = Decimal(0)
getcontext().prec = 80


def database():
    cfg = dotenv_values(HERE.parents[1] / ".env")
    if cfg["DB_NAME"] != "final_irica":
        raise ValueError("پایگاه دادهٔ مورد انتظار final_irica است.")
    conn = psycopg2.connect(dbname=cfg["DB_NAME"], host=cfg["DB_HOST"], port=cfg["DB_PORT"],
                            user=cfg["DB_USER"], password=cfg["DB_PASSWORD"], connect_timeout=10,
                            options="-c default_transaction_read_only=on")
    conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
    return conn


def month_id(year, month):
    return year * 12 + month - 1


def month_label(idx):
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def inspect_source(cur):
    cur.execute(f"""SELECT trade_type, year, month, array_agg(DISTINCT period_type),
                     array_agg(DISTINCT calculation_method), count(*),
                     count(*) FILTER (WHERE dollar_value < 0),
                     count(*) FILTER (WHERE dollar_value IS NULL
                       OR dollar_value::text IN ('NaN','Infinity','-Infinity')
                       OR hs_code IS NULL OR hs_code !~ '^[0-9]{{8}}$'
                       OR NULLIF(btrim(country),'') IS NULL OR NULLIF(btrim(customs_name),'') IS NULL)
                    {SCOPE} GROUP BY 1,2,3 ORDER BY 1,2,3""")
    flow_keys = {label: key for key, label in FLOWS.items()}
    audits = {k: {} for k in FLOWS}
    valid = {k: set() for k in FLOWS}
    for label, year, month, types, methods, rows, negative, invalid in cur:
        if not month or not 1 <= month <= 12 or types != ["MONTHLY"] or not set(methods) <= METHODS:
            raise ValueError(f"ساختار ماهانهٔ منبع نامعتبر است ({year}، {month}).")
        flow = flow_keys[label]
        mid = month_id(year, month)
        audits[flow][month_label(mid)] = dict(rows=rows, negativeRows=negative, invalidRows=invalid)
        if not invalid:
            valid[flow].add(mid)

    common = set.intersection(*({m for m in range(1, 13) if month_id(y, m) in seen}
                                for seen in valid.values() for y in range(1399, 1405)))
    end = next((m - 1 for m in range(1, 13) if m not in common), 12)
    if not end:
        raise ValueError("بازهٔ مشترک از فروردین برای مقایسهٔ سالانه موجود نیست.")

    cur.execute(f"""SELECT DISTINCT industry_no, industry_title {SCOPE}
                    AND industry_no IS NOT NULL AND NULLIF(btrim(industry_title), '') IS NOT NULL
                    ORDER BY 1,2""")
    industries = {}
    for number, title in cur:
        if number in industries and industries[number] != title:
            raise ValueError(f"عنوان صنعت {number} در منبع یکتا نیست.")
        industries[number] = title
    return audits, valid, end, industries


def read_flow(conn, flow, valid):
    columns = ["month", "industry", *KEYS, "usd"]
    chunks = []
    with conn.cursor(name="tvd_rows") as cur:
        cur.execute(f"""SELECT year*12+month-1, industry_no, hs_code, country, customs_name,
                        sum(dollar_value)
                        {SCOPE} AND trade_type = %s AND (year*12+month-1) = ANY(%s)
                        GROUP BY 1,2,3,4,5 HAVING sum(dollar_value) <> 0""",
                    (FLOWS[flow], sorted(valid)))
        while rows := cur.fetchmany(50_000):
            chunks.append(pd.DataFrame.from_records(rows, columns=columns))
    return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=columns)


def period_stats(window, complete):
    stats, projections = distribution_stats(window, complete, "usd", SIZES)
    if "negative" in stats:
        stats["negativeUSD"] = stats.pop("negative")
    return stats, projections


def distribution_stats(window, complete, value_column, sizes):
    """Project positive period-net HS8 relationships, using the requested measure."""
    if not complete:
        return {"status": "incomplete"}, None
    # گروه‌بندی با اعداد ده‌دهی دقیق انجام می‌شود تا علامت خالص پس از اصلاحات حفظ شود.
    full = window.groupby(KEYS, sort=False, observed=True)[value_column].sum()
    negative = full[full < 0]
    positive = full[full > 0]
    net, positive_total, negative_total = map(lambda s: sum(s, ZERO), (full, positive, negative))
    stats = dict(status="valid" if positive_total else "empty", net=float(net),
                 positive=float(positive_total), negativeCount=len(negative),
                 negative=float(negative_total), active=[[0] * len(PROJECTIONS) for _ in sizes])
    if not positive_total:
        return stats, None

    shares = positive.astype("float64") / float(positive_total)
    hs = shares.index.get_level_values("hs")
    independent = {k: shares.groupby(level=k, sort=False).sum() for k in ("country", "customs")}
    projections = []
    for index, size in enumerate(sizes):
        prefix = hs if size == 8 else hs.str[:size]
        keys = {"hs": prefix, "country": shares.index.get_level_values("country"),
                "customs": shares.index.get_level_values("customs")}
        distributions = []
        for dims in PROJECTIONS:
            if len(dims) == 1 and dims[0] in independent:
                marginal = independent[dims[0]]
            elif size == 8 and dims == tuple(KEYS):
                marginal = shares
            else:
                marginal = shares.groupby([keys[d] for d in dims], sort=False).sum()
            if abs(marginal.sum() - 1) > TOL:
                raise ValueError("مجموع سهم‌های یک دوره با یک برابر نیست.")
            distributions.append(marginal)
        stats["active"][index] = list(map(len, distributions))
        projections.append(distributions)
    return stats, projections


def tvd(previous, current):
    return 50 * float(previous.subtract(current, fill_value=0).abs().sum())


def compare(previous, current):
    if previous is None or current is None:
        return None
    result = []
    for a, b in zip(previous, current, strict=True):
        values = [tvd(p, q) for p, q in zip(a, b, strict=True)]
        if any(not 0 <= v <= 100 + TOL for v in values):
            raise ValueError("مقدار TVD خارج از بازه است.")
        if any(values[upper] + TOL < values[lower] for upper, lower in INEQUALITIES):
            raise ValueError("ترتیب TVD در سطوح تجمیع رعایت نشده است.")
        result.append([min(100, v) for v in values])
    return result


def summarize(series, end):
    common = [m for m in range(1, end + 1)
              if all(series[f"{y}-{m:02d}"]["tvd"] is not None for y in YEARS)]
    cube = [[series[f"{y}-{m:02d}"]["tvd"] for m in common] for y in YEARS]
    rows = []
    for hs in range(len(SIZES)):
        levels = []
        for metric in range(len(PROJECTIONS)):
            columns = [[point[hs][metric] for point in year] for year in cube]
            averages = [mean(values) if values else None for values in columns]
            delta = averages[-1] - mean(averages[:-1]) if common else None
            above = sum(values[-1] > max(values[:-1]) + TOL for values in zip(*columns))
            levels.append(dict(means=averages, delta=delta, above=above if common else None))
        rows.append(levels)
    return dict(months=common, metrics=rows)


def calculate(frame, coverage, end):
    monthly = {mid: group for mid, group in frame.groupby("month", sort=False)}
    empty = frame.iloc[:0]
    stats = {}

    @lru_cache(maxsize=13)
    def window(kind, last):
        length = {"month": 1, "rolling": 3, "annual": end}[kind]
        months = range(last - length + 1, last + 1)
        complete = set(months) <= coverage
        selected = pd.concat([monthly.get(m, empty) for m in months]) if complete else empty
        meta, distributions = period_stats(selected, complete)
        key = f"{kind}:{month_label(last)}"
        stats[key] = meta
        return key, distributions

    comparisons = {mode: {} for mode in ("mom", "yoy", "rolling", "annual")}

    def add(mode, kind, current, lag):
        key, q = window(kind, current)
        base, p = window(kind, current - lag)
        comparisons[mode][month_label(current)] = dict(base=base, current=key, tvd=compare(p, q))

    for year in YEARS:
        for month in range(1, 13):
            mid = month_id(year, month)
            add("yoy", "month", mid, 12)
            add("mom", "month", mid, 1)
    window.cache_clear()
    for year in YEARS:
        for month in range(1, 13):
            add("rolling", "rolling", month_id(year, month), 3)
    window.cache_clear()
    for year in YEARS:
        add("annual", "annual", month_id(year, end), 12)
    return dict(periods=stats, comparisons=comparisons,
                summary={mode: summarize(comparisons[mode], end)
                         for mode in ("mom", "yoy", "rolling")})


def verify_sql(cur, data):
    cur.execute((HERE / "validate.sql").read_text(encoding="utf-8"))
    observed = {}
    max_gap = 0
    scope = data["series"]["import"]["all"]
    expected = {month_label(mid) for mid in range(month_id(1402, 1), month_id(1404, 10) + 1)}
    for year, month, value, base_count, current_count, base_net, current_net, base_pos, current_pos in cur:
        key = f"{year}-{month:02d}"
        if key in observed or key not in expected:
            raise ValueError(f"شناسهٔ دوره در تطبیق SQL نامعتبر است ({key}).")
        item = scope["comparisons"]["mom"][key]
        base, current = [scope["periods"][item[field]] for field in ("base", "current")]
        expected_stats = (base["active"][-1][-1], current["active"][-1][-1],
                          base["net"], current["net"], base["positive"], current["positive"])
        actual_stats = (base_count, current_count, *map(float, (base_net, current_net, base_pos, current_pos)))
        gap = abs(item["tvd"][-1][-1] - float(value))
        if gap > TOL or expected_stats != actual_stats:
            raise ValueError(f"اختلاف خروجی SQL و نمودار در {key}.")
        max_gap = max(max_gap, gap)
        observed[key] = float(value)
    if observed.keys() != expected:
        raise ValueError("تمام ۳۴ دورهٔ مورد انتظار در تطبیق SQL یافت نشدند.")
    return dict(periods=len(observed), maxGap=max_gap, first=min(observed), last=max(observed))


def build():
    conn = database()
    try:
        with conn, conn.cursor() as cur:
            audits, valid, end, industries = inspect_source(cur)
            data = dict(end=end, years=list(YEARS), industries=industries, coverage=audits, series={})
            for flow, label in FLOWS.items():
                frame = read_flow(conn, flow, valid[flow])
                scopes = {"all": calculate(frame, valid[flow], end)}
                for number in industries:
                    scopes[number] = calculate(frame[frame.industry == number], valid[flow], end)
                data["series"][flow] = scopes
                print(f"محاسبهٔ {label} تکمیل شد.", flush=True)
                del frame
            # همان قالب JSON که مرورگر دریافت می‌کند، با SQL مستقل تطبیق داده می‌شود.
            payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            data["validation"] = verify_sql(cur, json.loads(payload))
            print(f"تطبیق SQL در {data['validation']['periods']} ماه انجام شد.", flush=True)
    finally:
        conn.close()
    with TemporaryDirectory(dir=HERE) as folder:
        staging = Path(folder) / "data.js"
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        staging.write_text("const TRADE_NETWORK_TVD = " + payload + ";\n", encoding="utf-8")
        staging.replace(HERE / "data.js")


if __name__ == "__main__":
    build()
