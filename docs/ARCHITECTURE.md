# Phase 1 architecture

## Boundaries

Phase 1 is a local Python 3.12 data pipeline. Configuration fixes the provider,
symbols, inclusive start date, exclusive end date, storage root, and chart path.
The initial universe is SPY, QQQ, NVDA, AMD, and MSFT. No strategy, simulated
execution, live execution, or paid infrastructure belongs to this phase.

The pipeline separates provider access, normalization and validation, versioned
storage, and visualization. A provider adapter returns a single-symbol history
frame; a future data vendor can replace that adapter without changing downstream
validation or plotting. New providers must document their own price conventions.

## Data contract

Each processed dataset contains one symbol and these columns:

| Column | Meaning |
| --- | --- |
| `date` | Timezone-naive midnight label for a New York trading session |
| `symbol` | Requested US-listed ticker |
| `open`, `high`, `low`, `close` | Yahoo split-adjusted historical OHLC |
| `adj_close` | Provider-adjusted close, including distribution adjustments |
| `volume` | Provider-reported daily volume |
| `dividends` | Provider-reported cash dividend event; zero means no event |
| `stock_splits` | Split ratio for an event; zero means no event |
| `capital_gains` | Provider-reported capital-gain distribution; zero if no event |

Timezone-aware source timestamps are converted to New York time before creating
session labels. Naive midnight labels are treated as session dates; ambiguous
naive intraday timestamps are rejected. An absent optional capital-gain event
column becomes zero, which does not manufacture a price observation. No price
column is filled, repaired, or interpolated.

Validation requires the complete XNYS session set in `[start, end)`, in ascending
order, with no duplicates or out-of-range dates. XNYS is used as the common
session calendar for this initial liquid US universe, including Nasdaq-listed
symbols. This assumption must be revisited before adding other exchanges or
securities with listing changes, halts, or different calendars.

Prices must be finite and positive; volume and corporate-action fields must be
finite and nonnegative. OHLC must obey `low <= open, close <= high`. Each row
must identify the requested symbol. Incomplete coverage fails rather than being
silently shortened. Validation establishes structural consistency, not vendor
accuracy; a second independent source would be needed for that stronger claim.

## Acquisition and provenance

The yfinance request uses daily data with `auto_adjust=False`,
`back_adjust=False`, `actions=True`, `repair=False`, and `keepna=True`. Keeping
missing rows exposes source defects to validation. Disabling automatic adjustment
does **not** undo Yahoo's historical split adjustment.

Raw storage preserves the DataFrame returned by the provider library, including
its original index and columns. It is not a capture of the original HTTP response.
Raw and processed artifacts live in separate directories and are versioned.
Metadata records the provider, request bounds and options, UTC acquisition time,
software versions, adjustment and calendar conventions, file hashes, and source
lineage. Validation succeeds before a processed version becomes the current
dataset through an atomic pointer update. Existing valid versions remain
available if a subsequent request or validation fails.

An exact cached request is revalidated and its hashes checked before reuse.
Hashes detect artifact changes; they do not authenticate the underlying vendor
or demonstrate financial accuracy. Use the recorded immutable version, rather
than an unspecified latest version, to identify research inputs.

## Update policy

Full refresh is the conservative acquisition path. Incremental extension keeps
the original start date and requests a 14-calendar-day overlap before the prior
end. Matching overlap values allow validated merging. Changed overlapping
observations or new corporate actions trigger a complete refetch because Yahoo
can retroactively alter both split and dividend adjustments.

An unchanged overlap cannot prove that older observations were unchanged.
Periodic full refreshes and preserved prior versions are necessary to investigate
vendor revisions. A snapshot downloaded today is not evidence of what a trader
could have observed at a historical decision time.

## Visualization and reproducibility

All symbols must have exactly aligned dates and valid adjusted prices. The chart
normalizes each adjusted-close series to 100 on the first common session and
labels the result as historical price comparison. It does not calculate trading
performance or imply an investable adjusted price.

The committed `uv.lock` fixes direct and transitive packages. Synthetic tests
cover deterministic behavior separately from network ingestion. Stored snapshots,
hashes, manifests, and fixed configuration preserve the inputs needed to reproduce
the chart even if a later vendor download differs. Tests and source do not require
credentials. Generated market data and local caches must remain out of Git.
