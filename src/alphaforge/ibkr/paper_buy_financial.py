"""Single-owner Paper planning contract; not D2/D4 proof or execution authority.

Amounts are observations, not authenticated available funds. Fees are a positive
planning reserve, never a broker-guaranteed upper bound. No network or issuer.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.observations import require
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import amount, utc

PROFILE = "single-owner-paper-buy-observed-cash-v1"
SYMBOLS = frozenset({"SPY", "QQQ", "NVDA", "AMD", "MSFT"})
TAGS = ("SettledCash", "TotalCashValue", "AvailableFunds", "BuyingPower")
FUNCTIONAL_PROFILE = "paper-functional-acceptance-v1"
FUNCTIONAL_TAGS = ("AvailableFunds", "TotalCashValue")
PREMISES = (
    "paper_tws_current_session",
    "sole_user_no_other_clients_or_manual_trades",
    "no_transfers_pending_debits_or_unreported_obligations",
    "all_cash_is_usd_no_negative_currency_balance_no_auto_fx",
    "no_borrowing_or_margin_use",
    "current_tws_balances_ready_no_reset_or_stale_display",
    "api_all_open_orders_is_not_global_activity_proof",
    "fee_reserve_is_not_a_guaranteed_fee_cap",
    "paper_fills_and_fees_do_not_establish_live_applicability",
    "buy_only_no_exit_or_sell_authority",
)


FUNCTIONAL_PREMISES = PREMISES + (
    "functional_acceptance_only_not_strict_financial_contract_pass",
    "available_funds_may_include_margin_capacity",
    "total_cash_value_may_include_unsettled_cash",
    "settlement_and_financing_status_are_NOT_VERIFIED",
)


def validate_functional_proposal(proposal: "BuyProposal") -> None:
    require(
        proposal.contract == NativeContract(756733, "SPY", "STK", "USD", "SMART", "ARCA", ""),
        "functional_spy_only",
    )


def profile_terms(profile: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    require(type(profile) is str and profile in {PROFILE, FUNCTIONAL_PROFILE}, "buy_profile")
    return (
        (FUNCTIONAL_TAGS, FUNCTIONAL_PREMISES)
        if profile == FUNCTIONAL_PROFILE
        else (TAGS, PREMISES)
    )


@dataclass(frozen=True)
class BuyProposal:
    account: str
    client_id: int
    session: str
    contract: NativeContract
    quantity: int
    limit: Decimal
    fee_budget: Decimal
    maximum_risk: Decimal
    key: str

    def content(self) -> dict:
        return asdict(self)

    def validate(self) -> None:
        require(type(self) is BuyProposal, "buy_proposal_type")
        require(
            type(self.account) is str
            and self.account.startswith(("DU", "DUR"))
            and self.account.isalnum()
            and len(self.account) <= 32,
            "buy_paper_account",
        )
        require(type(self.client_id) is int and self.client_id > 0, "buy_client")
        for value in (self.session, self.key):
            require(
                type(value) is str
                and 0 < len(value) <= 64
                and all(c.isalnum() or c in "-_." for c in value),
                "buy_identifier",
            )
        c = self.contract
        require(
            type(c) is NativeContract and type(c.con_id) is int and c.con_id > 0, "buy_contract"
        )
        require(
            c.symbol in SYMBOLS
            and c.security_type == "STK"
            and c.currency == "USD"
            and c.exchange == "SMART"
            and c.primary_exchange in {"NASDAQ", "NYSE", "ARCA"}
            and c.multiplier in {"", "1"},
            "buy_contract",
        )
        # V1 deliberately limits the first acceptance to one integer share.
        require(type(self.quantity) is int and self.quantity == 1, "buy_one_share")
        amount(self.limit, positive=True, tick="price")
        amount(self.fee_budget, positive=True, tick="cent")
        amount(self.maximum_risk, positive=True, tick="cent")
        require(self.maximum_risk <= Decimal(2000), "buy_risk_ceiling")
        dumps(self.content())


@dataclass(frozen=True)
class CashObservation:
    account: str
    client_id: int
    session: str
    started_at: datetime
    completed_at: datetime
    summary: tuple[tuple[str, str, Decimal], ...]
    summary_complete: bool
    positions_complete: bool
    orders_complete: bool
    position_count: int
    open_order_count: int
    source_sha256: str


@dataclass(frozen=True)
class PaperPremises:
    account: str
    session: str
    observed_at: datetime
    accepted: tuple[str, ...]
    known_obligations: Decimal


@dataclass(frozen=True)
class PaperCashAssessment:
    outcome: str
    planned_debit: Decimal
    observed_capacity: Decimal
    retained_reservations: Decimal
    evidence_sha256: str
    expires_at: datetime

    @property
    def d2_proof(self) -> str:
        return "INDETERMINATE"

    @property
    def d4_proof(self) -> str:
        return "INDETERMINATE"

    @property
    def fee_semantics(self) -> str:
        return "NOT_A_FEE_UPPER_BOUND"

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def authenticated(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Paper planning consistency is not execution authority")


@decimal_math
def assess_paper_cash(
    proposal: BuyProposal,
    observation: CashObservation,
    premises: PaperPremises,
    *,
    retained_reservations: Decimal,
    now: datetime,
    profile: str = PROFILE,
) -> PaperCashAssessment:
    """Reject missing/conflicting/expired observations, never substitute zero.

    Native acquisition must construct CashObservation from retained callbacks.
    This pure evaluator checks supplied content; it does not authenticate it.
    """
    proposal.validate()
    tags, required_premises = profile_terms(profile)
    if profile == FUNCTIONAL_PROFILE:
        validate_functional_proposal(proposal)
    require(
        type(observation) is CashObservation and type(premises) is PaperPremises, "buy_cash_shape"
    )
    utc(now)
    for at in (observation.started_at, observation.completed_at, premises.observed_at):
        utc(at)
        require(timedelta(0) <= now - at < timedelta(seconds=60), "buy_cash_stale")
    require(observation.started_at <= observation.completed_at, "buy_cash_interval")
    require(
        (observation.account, observation.client_id, observation.session)
        == (proposal.account, proposal.client_id, proposal.session)
        and (premises.account, premises.session) == (proposal.account, proposal.session),
        "buy_cash_binding",
    )
    require(premises.accepted == required_premises, "buy_premises_required")
    require(
        all(
            v is True
            for v in (
                observation.summary_complete,
                observation.positions_complete,
                observation.orders_complete,
            )
        ),
        "buy_cash_incomplete",
    )
    require(
        type(observation.position_count) is int
        and observation.position_count == 0
        and type(observation.open_order_count) is int
        and observation.open_order_count == 0,
        "buy_existing_activity",
    )
    require(
        type(observation.source_sha256) is str
        and len(observation.source_sha256) == 64
        and all(c in "0123456789abcdef" for c in observation.source_sha256),
        "buy_source_hash",
    )
    require(
        type(observation.summary) is tuple and len(observation.summary) == len(tags),
        "buy_cash_fields",
    )
    values = {}
    for tag, currency, value in observation.summary:
        require(tag in tags and tag not in values and currency == "USD", "buy_cash_fields")
        amount(value)
        if profile == FUNCTIONAL_PROFILE:
            require(value > 0, "functional_positive_native_funds")
        values[tag] = value
    amount(premises.known_obligations)
    amount(retained_reservations)
    capacity = min(proposal.maximum_risk, Decimal(2000), *values.values()).quantize(
        Decimal("0.01"), rounding=ROUND_FLOOR
    )
    retained_reservations = retained_reservations.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
    obligations = premises.known_obligations.quantize(Decimal("0.01"), rounding=ROUND_CEILING)
    debit = (proposal.limit * proposal.quantity + proposal.fee_budget).quantize(
        Decimal("0.01"), rounding=ROUND_CEILING
    )
    require(
        debit <= proposal.maximum_risk and debit + obligations + retained_reservations <= capacity,
        "buy_cash_insufficient",
    )
    import hashlib

    evidence = (proposal.content(), asdict(observation), asdict(premises), retained_reservations)
    if profile == FUNCTIONAL_PROFILE:
        evidence += (profile,)
    digest = hashlib.sha256(dumps(evidence).encode()).hexdigest()
    return PaperCashAssessment(
        "ELIGIBLE_UNDER_FUNCTIONAL_PAPER_PREMISES"
        if profile == FUNCTIONAL_PROFILE
        else "ELIGIBLE_UNDER_PAPER_PREMISES",
        debit,
        capacity,
        retained_reservations,
        digest,
        min(observation.started_at, premises.observed_at) + timedelta(seconds=60),
    )
