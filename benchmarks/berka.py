"""Compare identical historical features on original PKDD99 trans.asc."""
import argparse
import hashlib
import json
import platform
import statistics
import time
from pathlib import Path

import duckdb
import pandas as pd
import polars as pl
import pyarrow
from finframe import TransactionFrame

KEYS = ["customer_id", "currency", "event_time"]
WINDOWS = (7, 30, 90)
METRICS = ("tx_count", "amount_sum_minor", "inflow_minor", "outflow_minor")
COLS = [f"{m}_{w}d" for w in WINDOWS for m in METRICS]


def load(path):
    raw = pl.read_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")
    signs = {"PRIJEM": 1, "VYDAJ": -1, "VYBER": -1}
    unknown = set(raw["type"].unique().to_list()) - signs.keys()
    if unknown:
        raise ValueError(f"Unknown transaction types: {unknown}")
    return raw.select(
        pl.col("trans_id").alias("transaction_id"),
        pl.col("account_id").alias("customer_id"),
        pl.concat_str([pl.lit("19"), pl.col("date")]).str.strptime(pl.Datetime, "%Y%m%d").dt.replace_time_zone("UTC").alias("event_time"),
        ((pl.col("amount").cast(pl.Decimal(18, 2)) * 100).cast(pl.Int64)
         * pl.col("type").replace_strict(signs, return_dtype=pl.Int64)).alias("amount_minor"),
        pl.lit("CZK").alias("currency"),
    ).with_columns(pl.col("event_time").alias("available_at"))


def native_polars(data):
    b = data.group_by(KEYS).agg(
        pl.len().cast(pl.Int64).alias("tx_count"),
        pl.col("amount_minor").sum().alias("amount_sum_minor"),
        pl.col("amount_minor").clip(lower_bound=0).sum().alias("inflow_minor"),
        (-pl.col("amount_minor").clip(upper_bound=0)).sum().alias("outflow_minor"),
    ).sort(KEYS)
    out = b.select(KEYS)
    for w in WINDOWS:
        h = b.rolling("event_time", period=f"{w}d", group_by=KEYS[:2], closed="left").agg(
            [pl.col(m).sum().alias(f"{m}_{w}d") for m in METRICS])
        out = out.join(h, on=KEYS, how="left")
    return data.join(out, on=KEYS, how="left", maintain_order="left").with_columns(pl.col(COLS).fill_null(0))


def native_pandas(data):
    d = data.copy()
    d["tx_count"] = 1
    d["amount_sum_minor"] = d.amount_minor
    d["inflow_minor"] = d.amount_minor.clip(lower=0)
    d["outflow_minor"] = -d.amount_minor.clip(upper=0)
    b = d.groupby(KEYS, as_index=False)[list(METRICS)].sum().sort_values(KEYS)
    out = b[KEYS].copy()
    for w in WINDOWS:
        h = b.set_index("event_time").groupby(KEYS[:2])[list(METRICS)].rolling(f"{w}d", closed="left").sum().reset_index()
        h = h.rename(columns={m: f"{m}_{w}d" for m in METRICS})
        out = out.merge(h, on=KEYS, how="left", validate="one_to_one")
    out = d.drop(columns=list(METRICS)).merge(out, on=KEYS, how="left", validate="many_to_one")
    out[COLS] = out[COLS].fillna(0).astype("int64")
    return out


def native_duckdb(con):
    expr = []
    for w in WINDOWS:
        window = f"OVER (PARTITION BY customer_id, currency ORDER BY event_time RANGE BETWEEN INTERVAL {w} DAY PRECEDING AND INTERVAL 1 DAY PRECEDING)"
        for m, agg in zip(METRICS, ["count(*)", "sum(amount_minor)", "sum(greatest(amount_minor,0))", "sum(greatest(-amount_minor,0))"]):
            expr.append(f"CAST(coalesce({agg} {window}, 0) AS BIGINT) AS {m}_{w}d")
    # Day-granularity dataset: 1 day preceding excludes all current-day peers.
    return con.sql("SELECT transaction_id, " + ", ".join(expr) + " FROM tx").pl()


def canonical(result):
    if isinstance(result, pd.DataFrame):
        result = pl.from_pandas(result)
    return result.select("transaction_id", *[pl.col(c).cast(pl.Int64) for c in COLS]).sort("transaction_id")


def run(path, repeats):
    data = load(path)
    if data.height != 1056320:
        raise ValueError(f"Expected full original dataset, got {data.height} rows")
    pdf = data.to_pandas()
    con = duckdb.connect()
    con.register("tx", data.to_arrow())
    funcs = {"finframe": lambda: TransactionFrame(data).features(windows=[f"{w}d" for w in WINDOWS]),
             "polars": lambda: native_polars(data),
             "pandas": lambda: native_pandas(pdf),
             "duckdb": lambda: native_duckdb(con)}
    reference = canonical(funcs["polars"]())
    results = {}
    for name, fn in funcs.items():
        assert canonical(fn()).equals(reference), f"{name} differs"
        times = []
        for _ in range(repeats):
            start = time.perf_counter()
            out = fn()
            times.append(time.perf_counter() - start)
            assert canonical(out).equals(reference), f"{name} differs"
            del out
        results[name] = {"seconds": times, "median_seconds": statistics.median(times)}
    return {"rows": data.height, "accounts": data["customer_id"].n_unique(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "platform": platform.platform(), "processor": platform.processor(),
            "versions": {"polars": pl.__version__, "pandas": pd.__version__, "duckdb": duckdb.__version__, "pyarrow": pyarrow.__version__},
            "windows_days": WINDOWS, "exact_output_match": True,
            "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("benchmark-results.json"))
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    report = run(args.path, args.repeats)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
