from datetime import datetime, timedelta, timezone
import polars as pl
import pytest
from finframe import TransactionFrame, mature_labels

T = datetime(2026, 1, 1, tzinfo=timezone.utc)


def frame():
    times = [T + timedelta(minutes=5), T, T + timedelta(minutes=5),
             T + timedelta(minutes=6), T]
    return pl.DataFrame({
        "transaction_id": ["b", "a", "c", "d", "e"],
        "customer_id": ["x"] * 5,
        "event_time": times, "available_at": times,
        "amount_minor": [200, -100, 300, 400, 999],
        "currency": ["MAD", "MAD", "MAD", "MAD", "USD"],
    })


def test_windows_exclude_current_and_ties():
    out = TransactionFrame(frame()).features(windows=["5m"])
    assert out["transaction_id"].to_list() == ["b", "a", "c", "d", "e"]
    assert out["tx_count_5m"].to_list() == [1, 0, 1, 2, 0]
    assert out["amount_sum_minor_5m"].to_list() == [-100, 0, -100, 500, 0]
    assert out["outflow_minor_5m"].to_list() == [100, 0, 100, 0, 0]


def test_future_rows_do_not_change_past_features():
    full = TransactionFrame(frame()).features(windows=["1h"])
    past = TransactionFrame(frame().filter(pl.col("event_time") < T + timedelta(minutes=6))).features(windows=["1h"])
    assert full.filter(pl.col("transaction_id") != "d").equals(past)


def test_delayed_events_rejected():
    data = frame().with_columns(pl.col("available_at") + timedelta(seconds=1))
    with pytest.raises(ValueError, match="available_at"):
        TransactionFrame(data).features()


def test_float_money_rejected():
    with pytest.raises(ValueError, match="integer"):
        TransactionFrame(frame().with_columns(pl.col("amount_minor").cast(pl.Float64))).validate()


def test_duplicate_ids_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        TransactionFrame(pl.concat([frame(), frame()])).validate()


def test_mature_labels():
    labels = pl.DataFrame({"transaction_id": ["a", "b", "c"],
                          "label": [1, 1, None],
                          "label_available_at": [T, T + timedelta(days=1), T]})
    assert mature_labels(labels, as_of=T)["transaction_id"].to_list() == ["a"]


def test_currency_and_entity_separation():
    data = frame().with_columns(pl.when(pl.col("transaction_id") == "a")
                                .then(pl.lit("y")).otherwise(pl.col("customer_id")).alias("customer_id"))
    out = TransactionFrame(data).features(windows=["5m"])
    assert out["tx_count_5m"].to_list() == [0, 0, 0, 2, 0]


def test_empty():
    assert TransactionFrame(frame().head(0)).features(windows=["5m"]).height == 0
