from datetime import datetime, timedelta, timezone
import polars as pl
from finframe import TransactionFrame

t = datetime(2026, 1, 1, tzinfo=timezone.utc)
times = [t, t + timedelta(minutes=2), t + timedelta(minutes=3)]
data = pl.DataFrame({
    "transaction_id": ["a", "b", "c"], "customer_id": ["u1"] * 3,
    "event_time": times, "available_at": times,
    "amount_minor": [10000, -2500, 3000], "currency": ["MAD"] * 3,
})
print(TransactionFrame(data).features(windows=["5m", "1h"]))
