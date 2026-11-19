# Single-owner Paper BUY observed-cash contract V1

This separate safety boundary does not change D2/D4, funding authentication or
execution authority. `ELIGIBLE_UNDER_PAPER_PREMISES` means only consistency of
observed amounts and explicit owner premises for a single Paper experiment.
`D2_PROOF` and `D4_PROOF` remain INDETERMINATE. The issuer requires its own review.

Scope: one user/account/slot, initially empty account and no open API-visible
orders, one integer share of SPY/QQQ/NVDA/AMD/MSFT, STK/USD/SMART, LMT/DAY,
outsideRth=false. No automatic repeat, SELL, exit permission, borrowing or FX.

The planning debit is one share times the explicit limit plus a positive USD
fee reserve. It must fit both the owner's maximum risk budget (at most USD 2,000)
and min(owner maximum risk, USD SettledCash, TotalCashValue, AvailableFunds,
BuyingPower, 2000), less
gross known obligations and all retained local reservations. BuyingPower never
increases the cash ceiling. Prices and fees have exact supported decimal ticks;
debit and each gross reservation/obligation round up to cents, while observed
capacity rounds down to cents. The owner maximum risk covers retained
commitments as well as the new order. Missing, negative, conflicting,
wrong-currency and expired values fail closed. NetLiquidation is not an input.
The USD 300 development budget is separate; this work authorizes zero spending.

The owner must currently inspect TWS Paper identity and all currency balances:
only USD cash, no negative balance, borrowing, pending transfer/debit or auto FX;
no other users, clients, manual trading or unreported obligations. These are
explicit unauthenticated premises, not broker-enforced guarantees. A USD base
currency or a USD account-summary value alone does not prove this. Complete
empty positions and reqAllOpenOrders observations are mandatory, but do not
prove absence of unpublished liabilities or future external activity. Native
acquisition must preserve account, request, client/session, times and raw source
hashes; the pure assessor cannot authenticate a caller-created observation.

Fees are `NOT_A_FEE_UPPER_BOUND`: a planning reserve accepted by the owner, not a
promise of broker applicability or guaranteed maximum charges. Future/corrected
fees and unknown liabilities stay unknown. If a guaranteed total fee/risk cap is
required, this profile is unsuitable and execution must remain disabled. No fee
schedule, WhatIf estimate or synthetic fixture silently upgrades this statement.
The owner approves this limitation as part of each exact order. After any
possible send, retain all principal and fee commitments. Neither a terminal
order nor a fee callback automatically releases them or authorizes another BUY.

Evidence must be no more than 60 seconds old, including acquisition start;
receipt time does not establish the age of IBKR's underlying cached balance.
The owner must additionally inspect current TWS balances immediately before
approval. AccountReady=false, resetting account data, activity, uncertainty or
any evidence conflict requires stopping and reacquiring in a separately approved
session. No renewal by relabeling old evidence.

## Official source limits

Consulted 2026-11-18; no actual account or fee plan was verified:

- [Account summary](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/summary):
  field definitions and the three-minute update cadence.
- [Account updates](https://www.interactivebrokers.com/docs/tws-api/doc/accounts/updates):
  AccountReady and currency/account field semantics.
- [Open orders](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/open-orders):
  reqAllOpenOrders is a snapshot, not a global activity subscription.
- [Commission and fees](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/commission-and-fees-report):
  execution-linked reports do not certify future fee finality.
- [Paper limitations](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733):
  simulated fills do not establish live execution or clearing behavior.

Independent implementation acceptance and exact reviewed source hashes are
recorded separately. This document is not owner runtime approval.
