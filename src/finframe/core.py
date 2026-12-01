"""Strict transaction schema and vectorized historical features."""
from dataclasses import dataclass
import re
from pathlib import Path

import polars as pl

_REQUIRED = ("transaction_id", "customer_id", "event_time", "available_at",
             "amount_minor", "currency")
_WINDOW = re.compile(r"[1-9][0-9]*(?:s|m|h|d|w)")
# Conservative bound prevents overflow even when every amount has the same sign.
_I64_MAX = 2**63 - 1


def validate(data: pl.DataFrame, entity: str = "customer_id") -> pl.DataFrame:
    """Validate a canonical, immutable transaction event table.

    MVP assumes immediate availability; delayed arrivals are rejected rather
    than silently leaking future knowledge. Times must be timezone-aware.
    Amounts are signed integer minor units, never floating point.
    """
    required = set(_REQUIRED) | {entity}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if any(data[c].null_count() for c in required):
        raise ValueError("Required columns cannot contain nulls")
    for c in ("transaction_id", "customer_id", "currency", entity):
        if data.schema[c] != pl.String:
            raise ValueError(f"{c} must be a string")
        if data.select(pl.col(c).str.strip_chars().eq("").any()).item():
            raise ValueError(f"{c} cannot be blank")
    if data["transaction_id"].n_unique() != data.height:
        raise ValueError("Duplicate transaction_id")
    if not data.schema["amount_minor"].is_integer():
        raise ValueError("amount_minor must be integer minor units")
    if data.select((~pl.col("currency").str.contains(r"^[A-Z]{3}$")).any()).item():
        raise ValueError("currency must have three uppercase ASCII letters")
    for c in ("event_time", "available_at"):
        dtype = data.schema[c]
        if not isinstance(dtype, pl.Datetime) or dtype.time_zone is None:
            raise ValueError(f"{c} must be a timezone-aware Datetime")
    data = data.with_columns(
        pl.col("event_time", "available_at").dt.convert_time_zone("UTC"),
        pl.col("amount_minor").cast(pl.Int64, strict=True),
    )
    if data.select((pl.col("event_time") != pl.col("available_at")).any()).item():
        raise ValueError("v0.1 requires available_at == event_time")
    if data.height:
        lo, hi = data.select(pl.col("amount_minor").min().alias("lo"),
                             pl.col("amount_minor").max().alias("hi")).row(0)
        if max(abs(lo), abs(hi)) * data.height > _I64_MAX:
            raise ValueError("Potential Int64 aggregate overflow")
    return data


@dataclass(frozen=True)
class TransactionFrame:
    """A canonical Polars transaction table."""
    data: pl.DataFrame

    def validate(self) -> "TransactionFrame":
        return TransactionFrame(validate(self.data))

    def features(self, *, entity: str = "customer_id",
                 windows: tuple[str, ...] = ("5m", "1h", "24h", "7d", "30d"),
                 point_in_time: bool = True) -> pl.DataFrame:
        """Historical features over [event_time - window, event_time).

        Partition by entity and currency, exclude all simultaneous events,
        and preserve input order. Amounts remain signed minor units.
        """
        if point_in_time is not True:
            raise ValueError("Only point-in-time mode is supported")
        if entity in {"currency", "event_time", "transaction_id", "amount_minor", "available_at"}:
            raise ValueError("entity must identify a customer or another grouping entity")
        if isinstance(windows, str):
            raise ValueError("windows must be a sequence of durations")
        windows = tuple(windows)
        if not windows or len(set(windows)) != len(windows) or any(
            not isinstance(w, str) or not _WINDOW.fullmatch(w) for w in windows
        ):
            raise ValueError("Use distinct positive durations, e.g. 5m, 24h, 7d")
        data = validate(self.data, entity)
        keys = [entity, "currency", "event_time"]
        # Collapse equal timestamps before rolling, so each group has exactly
        # one row per timestamp. No many-to-many joins on concurrent events.
        names = [f"{metric}_{w}" for w in windows for metric in
                 ("tx_count", "amount_sum_minor", "inflow_minor", "outflow_minor")]
        if set(names) & set(data.columns):
            raise ValueError("Input contains reserved feature column names")
        buckets = data.group_by(keys).agg(
            pl.len().cast(pl.Int64).alias("n"),
            pl.col("amount_minor").sum().alias("net"),
            pl.col("amount_minor").clip(lower_bound=0).sum().alias("inflow"),
            (-pl.col("amount_minor").clip(upper_bound=0)).sum().alias("outflow"),
        ).sort(keys)
        result = buckets.select(keys)
        for w in windows:
            history = buckets.rolling(index_column="event_time", period=w,
                                      group_by=[entity, "currency"],
                                      closed="left").agg(
                pl.col("n").sum().alias(f"tx_count_{w}"),
                pl.col("net").sum().alias(f"amount_sum_minor_{w}"),
                pl.col("inflow").sum().alias(f"inflow_minor_{w}"),
                pl.col("outflow").sum().alias(f"outflow_minor_{w}"),
            )
            result = result.join(history, on=keys, how="left", validate="1:1")
        return data.join(result, on=keys, how="left", validate="m:1",
                         maintain_order="left").with_columns(pl.col(names).fill_null(0))


def read_parquet(path: str | Path) -> TransactionFrame:
    return TransactionFrame(pl.read_parquet(path))
