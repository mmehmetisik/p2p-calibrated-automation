# Data

Raw and derived data are **not** committed to this repository.

| Folder | Contents | Committed |
|---|---|---|
| `raw/` | The original event log, exactly as downloaded | No |
| `interim/` | Cleaned and filtered intermediate tables | No |
| `processed/` | Model-ready datasets | No |

## Source

**BPI Challenge 2019.** van Dongen, B. F. (2019). 4TU.ResearchData. <https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1>
License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Time coverage stated by the publisher: 2018.

Purchase order handling at a large multinational company in coatings and paints, for some of its 60 subsidiaries. One case is one purchase order line item.

## Get the file

```bash
python src/download_data.py
```

This downloads `BPI_Challenge_2019.xes` into `data/raw/` and stops with an error unless the file matches the publisher:

| Check | Value |
|---|---|
| Size | 728,558,522 bytes |
| MD5, as published on the dataset page | `4eb909242351193a61e1c15b9c3cc814` |
| SHA-256, computed on 2026-12-06 | `af63bc687fc4152f2123b05c3af7772b37ef3fce2d3f67f812666c9e356baae7` |

Then `python src/data_summary.py` recounts the log and writes [docs/data-summary.md](../docs/data-summary.md). On 2026-12-06 all seven of the publisher's counts matched: 76,349 purchase documents, 251,734 cases, 1,595,923 events, 42 activities, 627 users (607 human, 20 batch).

## Caveats

- **Money is anonymized.** The publisher translated every monetary value linearly, keeping zero at zero, so amounts can be compared and summed within the log but are not real euros. Results quote them as "anonymized EUR".
- **Some timestamps are implausible.** 97 events are dated before 2017 (the earliest in 1948) or in 2020, and 223 more fall in 2017, while the publisher states 2018 as the coverage (year table in [docs/data-summary.md](../docs/data-summary.md)). All of them are vendor document dates (`Vendor creates invoice`, `Vendor creates debit memo`), not system-recorded times. The analysis drops vendor-dated events dated before 2017 or after the last system-recorded event (2019-01-18): 104 events in 88 cases; every case is kept. See `apply_time_rule` in `src/process_analysis.py`.
- Company, vendor, system and document names are anonymized consistently across the log.
