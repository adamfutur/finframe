# Real-data benchmark: Berka PKDD'99

Use original trans.asc from the [PKDD'99 Financial dataset](https://web.archive.org/web/20070214120527/http://lisp.vse.cz/pkdd99/DATA/data_berka.zip). Extract locally; do not commit or redistribute raw data without permission. The source is historical anonymized bank transactions, not simulated data.

Run from repository root:

```sh
python -m pip install -e . -r benchmarks/requirements.txt
python benchmarks/berka.py data/trans.asc --repeats 5
```

The benchmark requires the full 1,056,320-row original table (semicolon-delimited, YYMMDD dates, Czech transaction types). Amounts are signed CZK minor units, account IDs serve as entities. Dates become midnight UTC for comparison only; actual availability times are unknown. No claim of real-time or fraud validation.

All four engines calculate count, signed net, inflow and outflow for 7, 30, 90 days, excluding the current date. Every result is compared exactly by transaction ID against native Polars before and after timing. Input loading and conversions are excluded; FinFrame includes its schema validation. DuckDB results materialize to Polars, pandas to pandas, other engines to Polars; output normalization and comparison are outside timing. Results capture five repeated wall-clock timings, versions, source hash and platform. This is an in-memory feature benchmark, not a memory or cold-start benchmark. For more robust comparisons repeat in fresh processes and report peak RSS and CPU settings.

No measured performance numbers yet. FinFrame uses Polars internally, so native Polars is the baseline for wrapper overhead; do not claim FinFrame beats Polars without evidence.
