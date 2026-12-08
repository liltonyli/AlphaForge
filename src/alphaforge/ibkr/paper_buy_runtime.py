"""Separate, default-inert Paper BUY issuer over the existing SDK/Wire.

No read-only gate is upgraded. The launcher alone obtains fresh controlling-TTY
consent. One connection, one slot, one placeOrder; no retry/reconnect/cancel order.
"""

import inspect
import socket
from contextlib import nullcontext
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns, sleep
from types import MethodType

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.bootstrap import ALL_PAIRS, bind_bootstrap, bootstrap_fields, bootstrap_types
from alphaforge.ibkr.callback_bridge import (
    Capture,
    Limits,
    _arguments,
    _encode,
    replay_native_captures,
)
from alphaforge.ibkr.execution_evidence import Binding, Provenance, SourceKind
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeJournalBinding,
    NativeReceipt,
    native_source_sha256,
    sell_echo_terms,
)
from alphaforge.ibkr.native_reconciliation import _project, reconcile_native_journal
from alphaforge.ibkr.paper_buy import (
    OwnerApproval,
    PaperBuySlot,
    QuoteObservation,
    RuntimeBinding,
    digest,
)
from alphaforge.ibkr.paper_buy_diagnostics import BuyStage, failure_stage
from alphaforge.ibkr.paper_buy_financial import (
    FUNCTIONAL_PROFILE,
    BuyProposal,
    CashObservation,
    PaperPremises,
    profile_terms,
    validate_functional_proposal,
)
from alphaforge.ibkr.paper_buy_financial import (
    PROFILE as STRICT_FINANCIAL_PROFILE,
)
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_boundary import MESSAGE_IDS, SIGNATURES
from alphaforge.ibkr.wire import SDKBindings, _WireBoundary
from alphaforge.paper.codec import dumps

OBSERVATION_NS = 10_000_000_000
BUY_LIMITS = Limits(timeout_ns=60_000_000_000, record_bytes=262_144, total_bytes=4_194_304)


@dataclass(frozen=True)
class _Endpoint:
    host: str = "127.0.0.1"
    port: int = 7497


@dataclass(frozen=True)
class _Config:
    account: str
    client_id: int
    endpoint: _Endpoint = _Endpoint()


class _BuyActivation:
    """Constructed only after terminal session consent; no persistent activation."""

    def __init__(self, check, *, test_factory=None):
        self.check = check
        self.test_factory = test_factory
        self.opened = False

    def open_socket(self):
        self.check()
        o.require(not self.opened, "buy_socket_reuse")
        self.opened = True
        if self.test_factory is not None:
            result = self.test_factory()
            o.require(not isinstance(result, socket.socket), "buy_test_socket_real")
            return result
        raise ValueError("legacy_order_transport_retired")

    def authorized_io(self):
        from contextlib import contextmanager

        @contextmanager
        def guarded():
            self.check()
            yield

        return guarded()


class _BuyBoundary(_WireBoundary):
    _frame_limit = 12
    _signatures = {
        **SIGNATURES,
        "placeOrder": ("orderId", "contract", "order"),
        "reqContractDetails": ("reqId", "contract"),
        "reqMktData": (
            "reqId",
            "contract",
            "genericTickList",
            "snapshot",
            "regulatorySnapshot",
            "mktDataOptions",
        ),
        "cancelMktData": ("reqId",),
    }
    _message_ids = {
        **MESSAGE_IDS,
        "placeOrder": 3,
        "reqContractDetails": 9,
        "reqMktData": 1,
        "cancelMktData": 2,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Official encoder calls these pure validation helpers. Other EClient
        # methods remain denied by the inherited closed method/message allowlist.
        for name in ("validateOrderParameters", "validateAttachedOrdersParameters"):
            original = getattr(self.sdk.client, name)

            def helper(client, *args, _original=original, **kwargs):
                o.require(self._active == "placeOrder", "buy_sdk_helper")
                return _original(client, *args, **kwargs)

            setattr(self._client, name, MethodType(helper, self._client))
        for helper_name, operation in (
            ("reqContractDataProtoBuf", "reqContractDetails"),
            ("reqMarketDataProtoBuf", "reqMktData"),
            ("cancelMarketDataProtoBuf", "cancelMktData"),
        ):
            original = getattr(self.sdk.client, helper_name)

            def alias(client, *args, _original=original, _operation=operation, **kwargs):
                o.require(self._active == _operation, "buy_sdk_alias")
                return _original(client, *args, **kwargs)

            setattr(self._client, helper_name, MethodType(alias, self._client))
        self.order_args = None
        self.order_payload = None

    def _capture(self, message_id, payload, protobuf):
        if self._active == "placeOrder":
            o.require(
                protobuf and type(payload) is bytes and payload == self.order_payload,
                "buy_encoded_order_changed",
            )
        super()._capture(message_id, payload, protobuf)

    def invoke(self, operation: str, args: tuple = ()) -> None:
        if operation == "placeOrder":
            o.require(self.order_args is not None and args == self.order_args, "buy_exact_order")
        super().invoke(operation, args)


class _CaptureSession:
    """Retain SDK callbacks and wire packet identities; no custom wire decoder."""

    def __init__(
        self, sdk, proposal, clock=monotonic_ns, *, financial_profile=STRICT_FINANCIAL_PROFILE
    ):
        self.sdk, self.proposal, self.clock = sdk, proposal, clock
        self.tags, _ = profile_terms(financial_profile)
        self.started_ns = clock()
        self.started_at = datetime.now(UTC)
        self.captures = []
        self.packet_id = 0
        self.message_id = None
        self.types = bootstrap_types(sdk.wrapper, snapshot=True, native=True)
        self.summaries = {}
        self.ends = set()
        self.accounts = None
        self.next_id = None
        self.ids = set()
        self.positions = []
        self.open_orders = []
        self.details = []
        self.prices = {}
        self.price_times = {}
        self.market_type = None
        self.sent = False
        self.perm_id = None
        self.statuses = []
        self.failed = False
        self.total_bytes = 0
        self.pending = None

    _bootstrap_fields = staticmethod(bootstrap_fields)

    def wrapper(self):
        def forward(name):
            return lambda _wrapper, *args, **kwargs: self.receive(name, args, kwargs)

        methods = {
            name: forward(name)
            for name, method in inspect.getmembers(self.sdk.wrapper, inspect.isfunction)
            if not name.startswith("_")
        }
        methods["__init__"] = lambda _: None
        methods["_native_classic_fields"] = lambda _, message_id, fields, version: self.receive(
            "nativeClassicFields", (version, fields), {}
        )
        return type("PaperBuyCallbacks", (self.sdk.wrapper,), methods)()

    def receive(self, name, args, kwargs):
        try:
            source = _encode((args, kwargs), 262144, native=True)
            self.total_bytes += len(source)
            o.require(
                len(self.captures) < 512 and self.total_bytes <= 4_000_000, "buy_capture_bound"
            )
            self.captures.append(
                Capture(
                    1,
                    len(self.captures) + 1,
                    self.clock(),
                    name,
                    source,
                    None,
                    self.packet_id or None,
                    self.message_id,
                )
            )
            if name in self.types:
                fields = self._bootstrap_fields(
                    name, bind_bootstrap(name, *_arguments(source)), self.types[name]
                )
                o.require(
                    self.pending is None and self.message_id == ALL_PAIRS[name][0], "buy_proto_pair"
                )
                self.pending = ALL_PAIRS[name][1], fields
                return
            if name.endswith("ProtoBuf"):
                return  # Retained; quote/contract fields come from official decoder below.
            if self.pending is not None:
                expected, fields = self.pending
                o.require(name == expected, "buy_proto_pair")
                signature = inspect.signature(getattr(self.sdk.wrapper, name))
                bound = signature.bind(None, *args, **kwargs).arguments
                for path, expected_value in fields.items():
                    bits = path.split(".")
                    actual = bound[bits[0]]
                    for bit in bits[1:]:
                        actual = getattr(actual, bit)
                    o.require(
                        type(actual) is type(expected_value) and actual == expected_value,
                        "buy_proto_correspondence",
                    )
                self.pending = None
            self._project(name, args)
        except BaseException:
            self.failed = True
            raise

    @decimal_math
    def _project(self, name, args):
        p = self.proposal
        if name in {"connectAck", "connectionClosed", "nativeClassicFields"}:
            return
        if name == "managedAccounts":
            o.require(args == (p.account,) and self.accounts in {None, p.account}, "buy_account")
            self.accounts = p.account
        elif name == "nextValidId":
            value = args[0]
            o.require(
                type(value) is int and value > 0 and self.next_id in {None, value}, "buy_next_id"
            )
            self.next_id = value
        elif name == "accountSummary":
            req, account, tag, value, currency = args
            o.require(
                req == 9001
                and account == p.account
                and tag in self.tags
                and currency == "USD"
                and "summary" not in self.ends
                and tag not in self.summaries,
                "buy_summary",
            )
            number = Decimal(value)
            o.require(number.is_finite() and number >= 0, "buy_summary_amount")
            self.summaries[tag] = number
        elif name == "accountSummaryEnd":
            o.require(args == (9001,) and set(self.summaries) == set(self.tags), "buy_summary_end")
            self._end("summary")
        elif name == "position":
            o.require(not self.sent, "buy_unexpected_position_update")
            self.positions.append(args)
        elif name == "positionEnd":
            self._end("positions")
        elif name == "openOrderEnd":
            self._end("orders")
        elif name == "contractDetails":
            req, details = args
            c = details.contract
            o.require(req == 9002 and "contract" not in self.ends, "buy_contract_request")
            o.require(
                (
                    c.conId,
                    c.symbol,
                    c.secType,
                    c.currency,
                    c.exchange,
                    c.primaryExchange,
                    c.multiplier,
                )
                == (
                    p.contract.con_id,
                    p.contract.symbol,
                    "STK",
                    "USD",
                    p.contract.exchange,
                    p.contract.primary_exchange,
                    p.contract.multiplier,
                ),
                "buy_contract_correspondence",
            )
            tick = Decimal(str(details.minTick))
            o.require(tick.is_finite() and tick > 0 and p.limit % tick == 0, "buy_limit_tick")
            self.details.append(c.conId)
        elif name == "contractDetailsEnd":
            o.require(args == (9002,) and self.details == [p.contract.con_id], "buy_contract_end")
            self._end("contract")
        elif name == "marketDataType":
            o.require(args == (9003, 1), "buy_live_quote_required")
            self.market_type = 1
        elif name == "tickPrice":
            req, field, price, attributes = args
            o.require(req == 9003, "buy_quote_request")
            if field in {1, 2}:
                value = Decimal(str(price))
                o.require(
                    value.is_finite() and value > 0 and not attributes.preOpen, "buy_quote_value"
                )
                self.prices[field] = value
                self.price_times[field] = datetime.now(UTC)
            elif field in {66, 67, 68}:
                raise ValueError("buy_delayed_quote")
        elif name == "tickSnapshotEnd":
            o.require(args == (9003,), "buy_quote_end")
            self._end("quote")
        elif name in {"tickSize", "tickString", "tickGeneric", "tickReqParams"}:
            o.require(args[0] == 9003, "buy_quote_request")
        elif name == "openOrder":
            order_id, contract, order, state = args
            self.ids.add(order_id)
            if not self.sent:
                self.open_orders.append(order_id)
            else:
                self._native_identity(order_id, order.clientId, order.permId)
                o.require(
                    order.account == p.account
                    and contract.conId == p.contract.con_id
                    and order.action == "BUY"
                    and order.orderType == "LMT"
                    and Decimal(str(order.totalQuantity)) == p.quantity
                    and Decimal(str(order.lmtPrice)) == p.limit
                    and order.tif == "DAY"
                    and order.outsideRth is False,
                    "buy_order_echo",
                )
                self.statuses.append(state.status)
        elif name == "orderStatus":
            self.ids.add(args[0])
            o.require(self.sent, "buy_unexpected_order")
            self._native_identity(args[0], args[8], args[5])
            self.statuses.append(args[1])
        elif name == "execDetails":
            _, contract, execution = args
            o.require(
                self.sent
                and execution.acctNumber == p.account
                and contract.conId == p.contract.con_id
                and execution.side == "BOT",
                "buy_execution_identity",
            )
            self._native_identity(execution.orderId, execution.clientId, execution.permId)
        elif name in {"commissionAndFeesReport", "commissionReport", "execDetailsEnd"}:
            o.require(self.sent, "buy_unsolicited_execution")
        elif name == "error":
            # Connectivity status codes are observations, never account readiness.
            o.require(args[2] in {2104, 2106, 2158}, "buy_broker_error")
        else:
            raise ValueError("buy_callback_out_of_scope")

    def _native_identity(self, order_id, client_id, perm_id):
        o.require(
            order_id == self.next_id
            and client_id == self.proposal.client_id
            and type(perm_id) is int
            and perm_id > 0
            and self.perm_id in {None, perm_id},
            "buy_native_identity",
        )
        self.perm_id = perm_id

    def _end(self, stream):
        o.require(stream not in self.ends, "buy_duplicate_end")
        self.ends.add(stream)

    def ready(self):
        return (
            not self.failed
            and self.accounts == self.proposal.account
            and self.next_id is not None
            and {"summary", "positions", "orders", "contract"} <= self.ends
            and self.market_type == 1
            and set(self.prices) == {1, 2}
        )

    def financial(self):
        p = self.proposal
        return CashObservation(
            p.account,
            p.client_id,
            p.session,
            self.started_at,
            datetime.now(UTC),
            tuple((tag, "USD", self.summaries[tag]) for tag in self.tags),
            "summary" in self.ends,
            "positions" in self.ends,
            "orders" in self.ends,
            len(self.positions),
            len(self.open_orders),
            self.source_hash(),
        )

    def source_hash(self):
        return digest(
            tuple((c.name, c.source.hex(), c.packet_id, c.message_id) for c in self.captures)
        )


def _sdk_order(proposal: BuyProposal, order_id: int):
    return _sdk_limit_order(proposal, order_id, "BUY")


def _sdk_limit_order(proposal, order_id: int, action: str):
    from ibapi.contract import Contract
    from ibapi.order import Order

    o.require(action in ("BUY", "SELL"), "native_order_action")
    c, order = Contract(), Order()
    p = proposal.contract
    c.conId, c.symbol, c.secType, c.currency = p.con_id, p.symbol, p.security_type, p.currency
    c.exchange, c.primaryExchange = p.exchange, p.primary_exchange
    c.multiplier = p.multiplier
    order.orderId, order.clientId, order.account = order_id, proposal.client_id, proposal.account
    order.action, order.orderType, order.tif = action, "LMT", "DAY"
    order.totalQuantity, order.lmtPrice = Decimal(proposal.quantity), float(proposal.limit)
    o.require(Decimal(str(order.lmtPrice)) == proposal.limit, "buy_encoder_price")
    order.outsideRth, order.transmit, order.whatIf = False, True, False
    order.orderRef = proposal.key
    return c, order


def _request_window(boundary, capture, packet):
    code = capture.message_id
    if code > 200:
        code -= 200
    operation = None
    if code in {9, 15}:
        operation = "startApi"
    elif code in {63, 64}:
        operation = "reqAccountSummary"
    elif code in {61, 62}:
        operation = "reqPositions"
    elif code in {10, 52}:
        operation = "reqContractDetails"
    elif code in {1, 2, 45, 46, 57, 58, 81}:
        operation = "reqMktData"
    elif code == 53 or (code == 5 and not capture.sent):
        operation = "reqAllOpenOrders"
    elif code in {3, 5, 11, 55, 59}:
        operation = "placeOrder"
    if operation is not None:
        receipt = boundary.connection.writes.get(operation)
        o.require(
            receipt is not None
            and receipt.completed_record is not None
            and packet.first_record > receipt.completed_record,
            "buy_response_before_request",
        )


def _pump(boundary, capture):
    try:
        return _pump_checked(boundary, capture)
    except BaseException:
        capture.failed = True
        boundary.fail("buy_receive_validation_failed")
        raise


def _pump_checked(boundary, capture):
    packet = boundary.queue.take()
    if packet is not None:
        capture.packet_id += 1
        capture.message_id = boundary._message(packet)[0]
        _request_window(boundary, capture, packet)
        boundary.decode(packet)
        o.require(capture.pending is None, "buy_incomplete_callback_pair")
        capture.message_id = None
    o.require(
        not boundary.problems and not boundary.violated and not capture.failed, "buy_session_fault"
    )
    return packet is not None


@failure_stage(BuyStage.ACQUISITION)
def _wait(boundary, capture, predicate, deadline):
    while not predicate():
        o.require(monotonic_ns() < deadline, "buy_observation_timeout")
        if not _pump(boundary, capture):
            sleep(0.005)


@failure_stage(BuyStage.FINAL_APPROVAL)
def _terminal_consent(terminal, review, deadline_ns):
    content = digest(review)
    phrase = "APPROVE PAPER BUY " + content
    answer = terminal.read(
        dumps(review) + "\nType exactly: " + phrase + "\n", secret=False, deadline_ns=deadline_ns
    )
    o.require(answer == phrase, "buy_owner_denied")
    now = datetime.now(UTC)
    return OwnerApproval(
        content,
        now,
        min(
            now + timedelta(seconds=10),
            review["financial"]["expires_at"],
            review["quote"]["observed_at"] + timedelta(seconds=30),
        ),
    )


@failure_stage(BuyStage.RUNTIME)
def run_once(
    proposal: BuyProposal,
    sdk: SDKBindings,
    *,
    root: Path,
    source_sha256: str,
    deployment_sha256: str,
    terminal: OperatorTerminal,
    source_check,
    _successor: bool = False,
    financial_profile: str = STRICT_FINANCIAL_PROFILE,
) -> dict:
    """Real entry requires its launcher and owner personally at the terminal.

    Tests substitute the socket factory and terminal only under socket denial.
    Existing slot.sqlite3 always blocks; production has no test-mode argument.
    """
    from alphaforge.ibkr.paper_operational import refuse_legacy_issuer

    refuse_legacy_issuer()
    proposal.validate()
    tags, premise_terms = profile_terms(financial_profile)
    if financial_profile == FUNCTIONAL_PROFILE:
        from alphaforge.ibkr.paper_buy_workflow import canonical_root
        from alphaforge.ibkr.paper_functional_acceptance import require_rth

        o.require(_successor is True, "functional_canonical_successor_required")
        o.require(root == canonical_root(), "functional_canonical_root_required")
        validate_functional_proposal(proposal)
        require_rth(datetime.now(UTC))
    o.require(type(_successor) is bool, "buy_successor_mode")
    o.require(type(terminal) is OperatorTerminal, "buy_real_terminal_required")
    source_check()
    # Runtime consent explicitly distinguishes this from the historical read-only profile.
    prompt = (
        "Confirm current Paper TWS 127.0.0.1:7497, exact account, single client; "
        "Read-Only API was separately approved and manually disabled. "
        "No settings are changed here. Type CONNECT PAPER " + proposal.account + "\n"
    )
    if _successor:
        prompt = (
            "One new attempt after offline closure; a failure permanently consumes it.\n"
            f"Reviewed source SHA-256: {source_sha256}\n"
            f"New session/key: {proposal.session}/{proposal.key}\n"
            f"Proposed one-share BUY {proposal.contract.symbol}; limit {proposal.limit}; "
            f"fee reserve {proposal.fee_budget}; maximum risk {proposal.maximum_risk}.\n"
            "Connection consent also claims this exact fresh attempt; final order approval "
            "is requested only after new cash/quote evidence.\n" + prompt
        )
    if financial_profile == FUNCTIONAL_PROFILE:
        prompt = (
            "PAPER FUNCTIONAL ACCEPTANCE V1 ONLY. Settlement: NOT_VERIFIED; "
            "financing: NOT_VERIFIED; strict financial contract: NOT PASSED.\n"
            "Native AvailableFunds/TotalCashValue are capacity observations, not SettledCash.\n"
            + prompt
        )
    with failure_stage(BuyStage.CONNECTION_CONSENT):
        answer = terminal.read(prompt, secret=True, deadline_ns=monotonic_ns() + 60_000_000_000)
        o.require(answer == "CONNECT PAPER " + proposal.account, "buy_connection_denied")
    with failure_stage(BuyStage.PREMISES_CONSENT):
        premise_answer = terminal.read(
            "Inspect current TWS balances and every premise:\n"
            + "\n".join(premise_terms)
            + "\nType ACCEPT PAPER PREMISES within 60 seconds, then press Enter.\n",
            secret=False,
            deadline_ns=monotonic_ns() + 60_000_000_000,
        )
        o.require(premise_answer == "ACCEPT PAPER PREMISES", "buy_premises_denied")
    premises = PaperPremises(
        proposal.account, proposal.session, datetime.now(UTC), premise_terms, Decimal(0)
    )
    consent_at = datetime.now(UTC)

    with failure_stage(BuyStage.CLIENT_LEASE):
        lease = LocalClientLease(proposal.client_id)
    slot = boundary = None
    try:
        binding = RuntimeBinding(
            proposal.account,
            proposal.client_id,
            proposal.session,
            lease.epoch,
            source_sha256,
            deployment_sha256,
            "PAPER",
        )
        with failure_stage(BuyStage.SLOT):
            if _successor:
                from alphaforge.ibkr.paper_buy_successor import start_successor

                slot = start_successor(
                    root / "slot.sqlite3",
                    proposal,
                    binding,
                    lease,
                    consent_at=consent_at,
                    financial_profile=financial_profile,
                    clock=lambda: datetime.now(UTC),
                    monotonic=monotonic_ns,
                )
            else:
                slot = PaperBuySlot.create(
                    root / "slot.sqlite3",
                    proposal,
                    binding,
                    clock=lambda: datetime.now(UTC),
                    monotonic=monotonic_ns,
                )
        deadline = monotonic_ns() + 55_000_000_000

        def check():
            lease.check()
            o.require(not slot._control.status[3], "buy_killed")
            if boundary is not None and boundary._active == "placeOrder":
                source_check()
                slot._binding.validate(proposal)
                slot._check_approval(reviewed)
            o.require(monotonic_ns() < deadline, "buy_session_expired")

        capture = _CaptureSession(sdk, proposal, financial_profile=financial_profile)
        boundary = _BuyBoundary(
            sdk,
            capture.wrapper(),
            lease,
            config=_Config(proposal.account, proposal.client_id),
            activation=_BuyActivation(check),
            deadline_ns=deadline,
            clock=monotonic_ns,
        )
        boundary.invoke("startApi")
        o.require(219 <= boundary.negotiated_version <= 226, "buy_server_version")
        _wait(
            boundary,
            capture,
            lambda: capture.accounts is not None and capture.next_id is not None,
            monotonic_ns() + 5_000_000_000,
        )
        contract, order = _sdk_order(proposal, capture.next_id)
        boundary.invoke("reqAccountSummary", (9001, "All", ",".join(tags)))
        boundary.invoke("reqPositions")
        boundary.invoke("reqAllOpenOrders")
        boundary.invoke("reqContractDetails", (9002, contract))
        boundary.invoke("reqMktData", (9003, contract, "", False, False, []))
        _wait(boundary, capture, capture.ready, monotonic_ns() + 15_000_000_000)
        boundary.invoke("cancelAccountSummary", (9001,))
        boundary.invoke("cancelPositions")
        boundary.invoke("cancelMktData", (9003,))
        observation = capture.financial()
        quote = QuoteObservation(
            proposal.contract.con_id,
            capture.prices[1],
            capture.prices[2],
            min(capture.price_times.values()),
            capture.source_hash(),
        )

        def review():
            check()
            source_check()
            while _pump(boundary, capture):
                pass
            o.require(
                capture.ready() and not capture.positions and not capture.open_orders,
                "buy_readiness_changed",
            )
            return slot.review(
                observation, premises, quote, capture.next_id, tuple(sorted(capture.ids))
            )

        slot.record_evidence(
            {
                "admission_callbacks": tuple(
                    asdict(c) | {"source": c.source.hex()} for c in capture.captures
                )
            }
        )
        reviewed = review()
        approval = _terminal_consent(terminal, reviewed, monotonic_ns() + 20_000_000_000)
        slot.approve(reviewed, approval)
        boundary.order_args = (capture.next_id, contract, order)
        encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
        boundary.order_payload = encode(*boundary.order_args).SerializeToString()

        def send(order_id):
            o.require(order_id == capture.next_id, "buy_id_changed")
            capture.sent = True
            boundary.invoke("placeOrder", boundary.order_args)

        with failure_stage(BuyStage.DISPATCH):
            slot.dispatch(review, send)
        until = min(deadline - 1_000_000_000, monotonic_ns() + OBSERVATION_NS)
        while monotonic_ns() < until:
            if not _pump(boundary, capture):
                sleep(0.005)
    finally:
        if slot is not None:
            slot.stop()
        try:
            if _successor and slot is not None and boundary is None:
                slot.record_evidence(
                    {"event": "successor_failed_before_transport"}, status="CONFLICT"
                )
            if boundary is not None:
                try:
                    boundary.close()
                finally:
                    # Persist complete callback/wire sources even on rejection or unknown send.
                    if slot is not None:
                        slot.record_evidence(
                            {
                                "problems": tuple(sorted(boundary.problems)),
                                "capture_failed": capture.failed,
                                "callbacks": tuple(
                                    asdict(c) | {"source": c.source.hex()} for c in capture.captures
                                ),
                                "wire": tuple(
                                    asdict(r) | {"data": r.data.hex()}
                                    for r in boundary.trace.records
                                ),
                            },
                            status="CONFLICT" if boundary.problems or capture.failed else "UNKNOWN",
                        )
                        if capture.sent:
                            _persist_native(
                                root,
                                slot,
                                capture,
                                binding,
                                sdk,
                                problems=tuple(sorted(boundary.problems))
                                + (("capture_failed",) if capture.failed else ()),
                            )
                        final_state = slot.state
        finally:
            if slot is not None:
                slot.close()
            if boundary is None or (
                boundary.closed and (boundary.reader is None or not boundary.reader.is_alive())
            ):
                lease.close()
    return final_state


def run_successor_once(proposal: BuyProposal, sdk: SDKBindings, **kwargs) -> dict:
    """Fresh TTY, canonical claim/reservation, and the same one-use BUY issuer."""
    return run_once(proposal, sdk, **kwargs, _successor=True)


def _persist_native(root, slot, capture, binding, sdk, *, problems=()):
    """Use existing native journal/reconciliation; unknown permId remains unknown."""
    from alphaforge.backtesting.models import Side

    _persist_order_native(root, slot, capture, binding, sdk, Side.BUY, problems=problems)


def _native_captures(capture, sell):
    allowed = {
        "connectAck",
        "nativeClassicFields",
        "managedAccounts",
        "managedAccountsProtoBuf",
        "nextValidId",
        "nextValidIdProtoBuf",
        "openOrder",
        "openOrderProtoBuf",
        "orderStatus",
        "orderStatusProtoBuf",
        "execDetails",
        "executionDetailsProtoBuf",
        "commissionAndFeesReport",
        "commissionAndFeesReportProtoBuf",
        "execDetailsEnd",
        "executionDetailsEndProtoBuf",
    }
    return tuple(
        replace(c, sequence=i)
        for i, c in enumerate(
            (
                c
                for c in capture.captures
                if c.name in allowed
                or (
                    sell
                    and c.name in {"positionProtoBuf", "position"}
                    and c.packet_id in capture.flat_packets
                )
            ),
            1,
        )
    )


def _native_registration(root, p, side, identity, lease_epoch, started_at, created_at):
    from alphaforge.backtesting.models import OrderRequest, Side
    from alphaforge.paper.fake_models import PreparedOrder, Reservation, Transmission
    from alphaforge.paper.models import OrderIntent

    sell = side is Side.SELL
    owner = Binding(
        p.account,
        p.session,
        p.client_id,
        "owner",
        1,
        lease_epoch,
        "paper-sell-slot" if sell else "paper-buy-slot",
        0,
        "paper-sell-v1" if sell else "paper-buy-v1",
    )
    prepared = PreparedOrder(
        p.key,
        p.key,
        p.key,
        OrderIntent(OrderRequest(p.contract.symbol, side, p.quantity), p.limit, p.fee_budget),
        created_at,
    )
    return NativeJournalBinding(
        1,
        str(root / "native.sqlite3"),
        owner,
        prepared,
        identity,
        Reservation(Decimal(0), 1, p.fee_budget) if sell else Reservation(p.limit, 0, p.fee_budget),
        Transmission.POTENTIALLY_SENT,
        started_at,
        created_at,
        timedelta(seconds=60),
    )


def _persist_order_native(
    root, slot, capture, binding, sdk, side, *, problems, synthetic=False, archive=False
):
    """Both one-shot issuers retain the same native sources and reconciliation grammar."""
    from alphaforge.backtesting.models import Side

    o.require(side is Side.BUY or side is Side.SELL, "native_order_side")
    sell = side is Side.SELL
    if capture.perm_id is None:
        slot.record_evidence(
            {"native": "NO_CONFIRMED_PERMID", "problems": problems},
            status="CONFLICT" if (capture.failed if sell else problems) else "UNKNOWN",
        )
        return
    p = capture.proposal
    identity = o.NativeOrderIdentity(
        p.account,
        p.client_id,
        capture.next_id,
        capture.perm_id,
        p.contract.con_id,
        p.contract.symbol,
    )
    policy = o.Policy(p.account, 1, 9001, (p.client_id,), native_orders=(identity,))
    captures = _native_captures(capture, sell)
    now = datetime.now(UTC)
    registration = _native_registration(
        root, p, side, identity, binding.lease_epoch, capture.started_at, slot.state["created_at"]
    )
    owner, prepared = registration.owner, registration.prepared
    native = replay_native_captures(
        policy,
        client_id=p.client_id,
        limits=BUY_LIMITS,
        started_ns=capture.started_ns,
        observed_ns=monotonic_ns(),
        captures=captures,
        problems=problems,
        wrapper_type=sdk.wrapper,
        sell_terms=sell_echo_terms(registration),
    )
    provenance = Provenance(
        1,
        "native-1",
        SourceKind.SYNTHETIC if synthetic else SourceKind.BROKER_OBSERVED,
        owner,
        "owned-wire",
        native_source_sha256(native),
        "1052.1",
        capture.started_at,
        now,
        now + timedelta(seconds=30),
    )
    writer = NativeEvidenceJournal.create(
        registration, policy, limits=BUY_LIMITS, wrapper_type=sdk.wrapper
    )
    with (
        nullcontext(slot.archive_resources.enter_context(writer)) if archive else writer as journal
    ):
        recovery = journal.record(NativeReceipt(1, provenance, native), evaluated_at=now)
        if archive:
            journal.seal()
            slot.native_writer = journal
            report = _project(registration, recovery, now, None, BUY_LIMITS, sdk.wrapper)
    if not archive:
        report = reconcile_native_journal(
            registration, policy, evaluated_at=now, limits=BUY_LIMITS, wrapper_type=sdk.wrapper
        )
    financial_breach = (
        report.observed_fee_total is not None and report.observed_fee_total > p.fee_budget
    )
    snapshot = native.observation.snapshot
    if snapshot is not None:
        financial_breach = financial_breach or any(
            (Decimal(str(x.price)) < p.limit if sell else Decimal(str(x.price)) > p.limit)
            for x in snapshot.executions
        )
    status = "UNKNOWN"
    if (
        (sell and (problems or report.orphan_fees or capture.status_conflict(report)))
        or (synthetic and (problems or report.orphan_fees or capture.execution_conflict(report)))
        or native.status == "QUARANTINED"
        or report.outcome.value in {"BLOCKED", "INVALID"}
        or financial_breach
    ):
        status = "CONFLICT"
    elif report.observed_quantity is not None and report.observed_quantity > 0:
        status = (
            "PARTIAL"
            if report.observed_quantity < p.quantity
            else "FILLED_FEES_PENDING"
            if report.missing_fees
            else "FILLED_OBSERVED"
        )
    elif sell and capture.unresolved_flat(report):
        status = "UNKNOWN"
    elif capture.statuses and capture.statuses[-1] in {
        "Submitted",
        "PreSubmitted",
        "PendingSubmit",
        "ApiPending",
    }:
        status = "OPEN/PENDING"
    elif capture.statuses and capture.statuses[-1] in {"Cancelled", "ApiCancelled", "Inactive"}:
        status = "REJECTED_OR_CANCELLED"
    slot.record_evidence(
        {
            "reconciliation": report.to_json(),
            "financial_breach": financial_breach,
            **(
                {"native_source_sha256": provenance.source_sha256, "evaluated_at": now}
                if archive
                else {}
            ),
            "native_binding": asdict(registration)
            | {"prepared": prepared, "reservation": registration.reservation},
        },
        status=status,
        broker_acknowledged=native.observation.snapshot is not None,
    )
    return report
