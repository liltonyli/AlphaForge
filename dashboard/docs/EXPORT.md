# Owner-approved offline display export

## Required Owner action before the first real import

No real import is authorized or performed by the implementation task. Outside the browser,
the Owner must select each exact, already-published **redacted** `result.json`, inspect/approve
its release for Dashboard display, approve its SHA-256 byte hash, and name a dedicated private
destination outside Git. Authorization must cover the specific source bytes and destination.
A directory-wide approval, old Paper BUY approval, raw evidence path or mere browser refresh
is not source-release authorization.

The approved input is either the completed public account/positions result or the completed
SPY one-shot probe result supported in [API.md](API.md). Account identifiers must already be
redacted. The public result lacks enough evidence for independent authentication; that limit
is retained. No source is searched for automatically. No original evidence is modified/deleted.

The Owner may hash the specifically selected permitted result record, then invoke:

```sh
uv run --offline --no-sync python -m dashboard.backend.export \
  --account-result /absolute/approved-account-publication/result.json \
  --approve-account-sha256 <OWNER_APPROVED_SHA256_OF_EXACT_FILE_BYTES> \
  --quote-result /absolute/approved-quote-publication/result.json \
  --approve-quote-sha256 <OWNER_APPROVED_SHA256_OF_EXACT_FILE_BYTES> \
  --display-dir /absolute/owner-selected/dashboard-display-v1
```

These are illustrative placeholders, not discovered local paths. Omit a kind's path/hash
pair when it is not separately authorized. An export replaces the complete display snapshot;
it does not silently carry forward data from earlier imports. Do not pass an approval file,
credential, `.env`, raw callback/wire capture or execution database. Only the literal
`result.json` leaf name is accepted. Source references are not followed, even when present.

The destination's parent must already exist. The exporter creates the final dedicated
`dashboard-display-v1` directory with mode 0700 and writes mode 0600. Existing permissions
must be exact. Only `snapshot.json` may already be present. A bounded temporary file is
fsynced, atomically replaced and the directory fsynced. Unexpected files, crash leftovers,
symlink components, nonregular files, hard links and inconsistent rereads are rejected.
A failed export returns only `EXPORT_REJECTED`; it does not fall back to another source.
If a crash leaves a staging file, preserve it for local review and use a new dedicated
private parent/destination; never delete or repair original Broker evidence through this module.

The approved source hashes are retained only inside the private disk snapshot, not browser
payloads. No source paths are retained. Owner approval of a hash is a procedural release
control, not a digitally signed authorization. Another process with the same OS user rights
can forge/replace files; the Dashboard explicitly does not claim protection against that actor.

## Separate real-data smoke test

Only after explicit per-source Owner authorization and independent acceptance:

1. Run the offline exporter on the approved redacted records only.
2. Start the local service with the dedicated display directory and built frontend.
3. Check that net liquidation/cash/buying power retain their meanings and missing fields
   stay unknown, identifiers do not enter payloads, and old quotes are marked historical.
4. Confirm that the API/read action creates no Broker connection and does not alter sources.
5. Record actual results separately from synthetic software tests.

The source result alone cannot establish account observation time or independently prove
quote contract/type. Do not read raw captures or execution approvals to fill those gaps.
A future richer redacted publication contract requires a separately authorized change;
this V0.2 branch does not modify protected financial-core code.
