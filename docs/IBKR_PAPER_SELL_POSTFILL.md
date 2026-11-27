# First Paper SELL post-fill correlation

The original issuer was the V1.2 release at `64adbb417ea04c7f3c4b0e450d4f9278308366b5`. The Owner observed the SPY round trip in Paper TWS. The statement-level SELL correlation has a separate evidence requirement.

## What the local evidence establishes

Under the existing shared nonblocking Slot lock, the inspected journal validated in SQLite memory. The Enrollment claim matched the committed closure and the successor claim. The old order had zero order writes. The successor's approval and declaration bound one SDK-encoded, fully written SELL LMT DAY frame.

Under socket denial, SDK 1052.1 and protobuf 7.36.2 replayed the archived inbound stream at negotiated version 226. All 84 captured callbacks, including their encoded sources and packet identities, matched. The first failure was record 35, logical packet 40, message 205, callback 83 (`openOrderProtoBuf`). The 308-byte framed OpenOrder lacked `contract.primaryExch`. The common bootstrap validator raised `ObservationError("bootstrap_missing_field")` before the SDK could deliver the classic openOrder to the projection. The server supplied a SMART-routed SPY echo with the approved account, order reference, client, API order ID, side, quantity and limit.

Record 35 also contained a 68-byte OrderStatus frame. Record 36 contained a second OpenOrder and OrderStatus. Both statuses reported PreSubmitted, zero filled and one remaining. The status frames omitted whyHeld. Record 37 contained a flat SPY position with an omitted primary exchange. The journal captured only the first OpenOrder protobuf callback and then connectionClosed after dispatch. These four residual packets explain the close-time pending-ingress flag. A positive PermID survives in both pairs of raw echoes. There is no confirmed native binding, execution frame, commission frame or native journal for this session. A flat position supplies no ExecID, execution price or fee.

## Read-only verifier

Use isolated macOS Python 3.12.16, protobuf 7.36.2 and the previously pinned local SDK. Supply the journal SHA-256 obtained in the independent forensic inspection. Pins establish byte identity with material in the Owner's custody. The verifier checks the original close, Enrollment, successor identity, risk review, approval, complete physical write and the specific retained ingress. The Slot and Enrollment are opened read-only under the existing lock. The SDK supplies encoders and local protobuf classes. The CLI denies socket operations.

```sh
.venv/bin/python -B -I tools/ibkr_paper_sell_postfill.py --journal-sha256 "$INSPECTED_SELL_SHA256"
```

For the confirmation stage the fixed private input is `~/Library/Application Support/AlphaForge/PaperSellPostFill/AlphaForge_First_Paper_SELL.xml`. Its parent must be owner-only mode 0700 and the regular, single-link original must be mode 0600. Preserve the original trade-level TCF export and obtain its SHA-256 independently. Run the same read-only command with `--confirmation-sha256 "$SELL_TCF_SHA256"`. The report contains private order identifiers. Keep it outside Git.

The supported report has one uncorrected API execution row, a matching Paper account and full successor order reference, SELL SPY conId 756733, one share in magnitude, USD 723.66 at NYSE, and a price at or above the approved minimum. Quantity direction comes from the explicit SELL field. The original quantity and commission strings are retained. Broker ExecID, statement orderID and brokerageOrderID must be present and distinct from the corresponding BUY identifiers. The report records each in its own namespace alongside the local API order ID and wire PermID. The join uses account, reference, terms and time. The TCF profile has no PermID field.

The Flex execution second uses the Owner's New York reporting timezone and synchronized clocks. Its interval must overlap or follow the beginning of the physical write on the same DAY session and precede the XNYS close, including early closes. The signed USD commission must be finite and within the recorded fee allowance. A magnitude differing from the approximate TWS display of USD 1.01 after cent rounding produces `REVIEW_COMMISSION` with the original fee. Missing, corrected, multi-row, differently shaped or conflicting evidence requires separate inspection.

Without a TCF, the report returns `AWAITING_CONFIRMATION`. A verified TCF yields a detached `MATCHED` finding with the source hashes, journal head, enrollment receipt, successor and wire identities, and exact statement terms. The local status stays `CONFLICT`. The verifier emits JSON to private stdout. It has no persistence or execution command.

## Optional evidence retention design

For subsequent archival, use a separate private append-only evidence register outside both original directories. An entry would retain the exact detached finding, verifier source digest, verification UTC, operator provenance and the previous entry digest. Key duplicate detection on the original statement digest and successor identity. Serialize appends under an exclusive register lock, enforce uniqueness in a single durable transaction, and make identical repeats idempotent. Preserve a conflicting or corrected statement as a new, linked review event. The Owner should retain an independent copy of each committed head for rollback detection. This register has no reader in the issuer, reservation ledger or native callback projection. This release implements only the read-only verification and JSON output.
