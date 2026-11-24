# AlphaForge Dashboard V0.2

A local, read-only React/TypeScript frontend and standard-library Python display service.
The original Apple-style layout, Chinese copy, themes, responsive navigation and CSP remain.
There is no Broker adapter, acquisition route, execution authorization or order capability.

## Run without any private source

From the repository root, with Python 3.12 and Node 22.13+:

```sh
uv sync --locked --group dev
npm ci --offline=false --ignore-scripts --no-audit --no-fund --prefix dashboard
npm run build --prefix dashboard
uv run --offline --no-sync python -m dashboard.backend.server \
  --frontend "$PWD/dashboard/dist"
```

Open `http://127.0.0.1:8765`. The server binds exclusively to `127.0.0.1` and
accepts that exact Host with its port. Use the Python service for same-origin production
local use. The Vite dev/preview server is layout-only: no API proxy is configured.
Default startup reads no display source, research source, Broker evidence, credentials,
approvals or execution database. All account/market values remain unknown.

The only browser requests are fixed same-origin GETs to:

- `/api/v1/dashboard`
- `/api/v1/research/runs`
- `/api/v1/health`

The refresh button rereads local files. There is no network polling. A local timer
ages the displayed quote without making requests. A timeout or invalid API response
clears previously displayed values. Research is never combined with account performance.

## Owner-controlled source release

See [the offline export procedure](docs/EXPORT.md) before selecting a source.
No actual private source was selected or read during implementation. The exporter requires
an explicit path and Owner-approved SHA-256 for **each** already-published redacted
`result.json`. It never follows references to raw evidence. It publishes one bounded,
private, atomic `snapshot.json` in a dedicated `dashboard-display-v1` directory.

The server reads that display directory only when explicitly configured:

```sh
uv run --offline --no-sync python -m dashboard.backend.server \
  --frontend "$PWD/dashboard/dist" \
  --display-dir /absolute/owner-selected/dashboard-display-v1
```

V0.2 excludes research publications. The research GET has a fixed unavailable
response, and the service has no research path option or reader. AF-AUD-01
remains OPEN for future full research integration.

Paths must be absolute and contain no symlink components or `..`. On macOS, use
canonical `/private/tmp/...` rather than the `/tmp` symlink for synthetic exercises.
Real display directories belong outside the repository and remain private.

## Pages

| Page | Read-only contribution |
| --- | --- |
| Overview | Separate account measures, SPY bid/ask evidence and research integration status |
| Health | Local service accessibility, data validation/freshness, unknown Broker and risk state |
| Portfolio | Source-declared positions, explicit reported-empty versus unknown, no inferred P&L |
| Strategies | Explicit V0.2 unavailability and the existing research principles |
| Trading | Paper-only architectural placeholder; metadata and future stages, no execution controls |

Every page includes loading, unavailable and fail-closed error presentation. Retained
quote observations age to historical/STALE. Account observation time remains unknown.
The Strategies page has no performance data.

## Verification

```sh
uv run --offline --no-sync python -m pytest dashboard/backend_tests -q
npm test --prefix dashboard
npm run build --prefix dashboard
uv run --offline --no-sync python dashboard/scripts/check_offline.py
uv run --offline --no-sync python dashboard/scripts/check_protected.py
uv run --offline --no-sync ruff check .
uv run --offline --no-sync ruff format --check .
```

Python tests use explicit synthetic fixtures. The publication exclusion test invokes
the existing synthetic research producer in the **test process only**. The server never
imports it. Unit tests deny outbound socket calls; `test_http.py` is a separately identified
loopback HTTP integration suite using ephemeral ports, not a Broker/network unit test.
The frontend uses Node tests, React server rendering and static boundary checks; those do
not replace browser interaction testing. See [verification](VERIFICATION.md) for actual
results and [audit handoff](docs/AUDIT_HANDOFF.md) for limitations and remaining acceptance.

The API client is hash-pinned by `scripts/api-client.sha256`. A client edit requires
review of its fixed routes/method/credentials/redirect/body bounds and updating that hash.
The guard is a code-review aid, not an OS security boundary.

## Contracts and limits

- [API and disk schema](docs/API.md)
- [Owner export procedure](docs/EXPORT.md)
- [Independent audit handoff](docs/AUDIT_HANDOFF.md)
- [Actual verification](VERIFICATION.md)

No real-data verification, Broker connection or Paper BUY authorization is implied.
No cloud deployment, push, PR or merge is part of this development stage.

## Pinned main integration

The protected-source guard separately validates the original 147-file historical
record and the 161-file integration target at main
`f49f53b8baff704a7cba732a1c14200580175ed7`. Historical manifests are preserved;
current expected bytes are read directly from pinned Git blobs. See the
[local integration record](docs/MAIN_INTEGRATION.md) for provenance, inherited
changes, actual verification and the required reconciliation if main advances.
