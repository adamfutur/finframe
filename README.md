# FinFrame

Financial transaction features, with explicit point-in-time semantics.

FinFrame is an early-stage Python library built on Polars. It converts canonical transaction events into historical features for fraud research, payment analytics and risk modeling. It is not a ledger, a fraud classifier or a replacement for a feature store.

## Install with pip

Until the first PyPI release, install the development version directly from GitHub:

```bash
python -m pip install "git+https://github.com/adamfutur/finframe.git@feat/finframe-mvp"
```

After successful PyPI publication, use `python -m pip install finframe` (verify the publisher first).

## Install from source

```bash
git clone https://github.com/adamfutur/finframe.git
cd finframe
pip install -e ".[dev]"
pytest -q
```

## Usage

```python
import finframe as ff

tx = ff.read_parquet("transactions.parquet").validate()
features = tx.features(windows=["5m", "1h", "24h"])
features.write_parquet("ml_features.parquet")
```

### Canonical schema

| Column | Type | Meaning |
|---|---|---|
| transaction_id | String | Unique immutable event ID |
| customer_id | String | Entity identifier |
| event_time | timezone-aware datetime | Event timestamp |
| available_at | timezone-aware datetime | Time the event became known |
| amount_minor | integer | Signed minor units; positive inflow, negative outflow |
| currency | String | Three uppercase letters; caller validates ISO membership |

Currency partitions prevent summing different currencies. No FX conversion is performed. All timestamps are normalized to UTC. Features use the half-open interval [event_time - window, event_time), excluding simultaneous events. The input order is preserved. Additional entity columns can be used through the entity parameter.

v0.1 intentionally rejects delayed events (available_at must equal event_time); full bitemporal processing is future work. Only pass immutable fields known at decision time. FinFrame cannot detect leakage in arbitrary upstream columns. The amount bound is deliberately conservative to avoid signed 64-bit overflow.

Features per window: tx_count, amount_sum_minor, inflow_minor, outflow_minor. No Python row loops; Polars groups concurrent events and performs rolling aggregations.

For delayed outcomes, mature_labels(labels, as_of=...) returns explicitly observed labels known at the cutoff. Unknown outcomes are not negatives; users must define negative-label maturity separately.

## Scope and roadmap

- Implemented: canonical schema checks, integer amounts, currency-separated rolling features, delayed label filtering, regression tests.
- Planned: full event-time/availability-time joins, lifecycle reconstruction, real-data adapters, independent correctness and performance benchmarks.
- No speedup claims until measured against equivalent native Polars, DuckDB and pandas pipelines.
- Not production-ready; no PyPI release yet.
