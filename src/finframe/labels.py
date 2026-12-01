"""Delayed outcome filtering for training snapshots."""
from datetime import datetime
import polars as pl


def mature_labels(labels: pl.DataFrame, *, as_of: datetime) -> pl.DataFrame:
    """Keep only explicitly observed outcomes known by an aware cutoff.

    Required columns: transaction_id, label, label_available_at. Missing
    outcomes are not negatives. Callers must define their own maturity policy
    for negative labels and use separate temporal evaluation splits.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    required = {"transaction_id", "label", "label_available_at"}
    if not required.issubset(labels.columns):
        raise ValueError("Missing label columns")
    dtype = labels.schema["label_available_at"]
    if not isinstance(dtype, pl.Datetime) or dtype.time_zone is None:
        raise ValueError("label_available_at must be timezone-aware")
    known = labels.filter(pl.col("label_available_at") <= as_of,
                          pl.col("label").is_not_null())
    if known["transaction_id"].null_count() or known["transaction_id"].n_unique() != known.height:
        raise ValueError("Known labels must have unique non-null transaction IDs")
    return known
