"""Synthetic only. Each temporary test reviewer signs inert files in a private pytest directory."""

import hashlib
import json
import subprocess
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from alphaforge.ibkr import paper_pilot_evidence as pe

BINDING = dict(
    account="DU12345678",
    client_id=71,
    source_sha256="a" * 64,
    deployment_sha256="b" * 64,
    history_sha256="c" * 64,
    register_sha256="d" * 64,
)


@pytest.fixture
def pilot_packet(monkeypatch, tmp_path):
    root = tmp_path.resolve()
    keyfile = root / "synthetic-reviewer"
    subprocess.run(
        ["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(keyfile)],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    pub = pe._public_key(keyfile.with_suffix(".pub").read_bytes())
    monkeypatch.setattr(pe, "_trusted_key", lambda: pub)
    boot = str(uuid.uuid4())
    monkeypatch.setattr(pe, "_boot_id", lambda: boot)

    def make(
        *,
        account,
        client_id,
        source_sha256,
        deployment_sha256,
        history_sha256,
        register_sha256,
        grade="UNVERIFIED",
        limit="500.00",
        fee_budget="1.00",
        ceiling="501.00",
        available_funds="2000.00",
        total_cash_value="2000.00",
        pilot_id=None,
        edit=None,
    ):
        packet = root / uuid.uuid4().hex
        packet.mkdir(mode=0o700)

        def utf(text):
            return hashlib.sha256(text).hexdigest()

        fixtures = (
            "owner.txt",
            "broker-orders.txt",
            "activity.txt",
            "positions.txt",
            "funds.txt",
            "local-instructions.txt",
        )
        if grade == "VERIFIED":
            fixtures += ("broker-scope.txt",)
        originals = {}
        for name in fixtures:
            raw = ("SYNTHETIC " + name).encode()
            path = packet / name
            path.write_bytes(raw)
            path.chmod(0o400)
            originals[name] = utf(raw)
        now, ns = pe._clock()
        first, last = now - timedelta(seconds=4), now - timedelta(seconds=1)
        inventory = [
            dict(
                issuer=c + " 1",
                user="test user",
                client_id=client_id if c == "API" else None,
                channel=c,
                writer_state="EXCLUSIVE_OWNER" if c == "MANUAL_TWS" else "CONTROLLED_DISABLED",
                original="owner.txt",
            )
            for c in sorted(pe.CHANNELS)
        ]
        source_ids = [s["issuer"] for s in inventory if s["channel"] != "LOCAL_UNTRANSMITTED"]
        coverage = {"grade": grade}
        if grade == "VERIFIED":
            coverage.update(
                broker_scope_original="broker-scope.txt",
                instant=first.isoformat(),
                view="synthetic-tws-view",
            )
        receipt = dict(
            policy=pe.POLICY,
            reviewer_key_sha256=utf(pub),
            pilot_id=pilot_id or uuid.uuid4().hex,
            account=account,
            client_id=client_id,
            login="test-login",
            source_sha256=source_sha256,
            deployment_sha256=deployment_sha256,
            history_sha256=history_sha256,
            register_sha256=register_sha256,
            terms=pe.TERMS.copy(),
            limit=limit,
            fee_budget=fee_budget,
            ceiling=ceiling,
            originals=originals,
            times=dict(
                first=dict(boot_id=boot, utc=first.isoformat(), monotonic_ns=ns - 4_000_000_000),
                last=dict(boot_id=boot, utc=last.isoformat(), monotonic_ns=ns - 1_000_000_000),
                expires_at=(first + timedelta(minutes=15)).isoformat(),
            ),
            owner=dict(
                attestation="ALL_KNOWN_ISSUERS_INVENTORIED_NO_UNEXPLAINED_ACTIVITY",
                original="owner.txt",
                inventory=inventory,
                handoff={
                    "from": last.isoformat(),
                    "through": last.isoformat(),
                    "finding": "CONTINUOUS_EXCLUSIVE_CUSTODY_NO_ACTIVITY",
                    "original": "owner.txt",
                },
                custody="EXCLUSIVE_FROM_FIRST_OBSERVATION_THROUGH_SESSION_CLOSE",
                coverage_disposition=pe.OWNER_VERIFIED if grade == "VERIFIED" else pe.OWNER_LIMITED,
            ),
            review=dict(
                independent_risk_review="APPROVE_ONE_BUY",
                known_source_coverage="EACH_KNOWN_SOURCE_ACCOUNTED_FOR",
                financial_reconciliation="NO_UNEXPLAINED_OBLIGATION_OR_ACTIVITY",
            ),
            working_views=[
                dict(
                    id="synthetic-tws-view",
                    account=account,
                    login="test-login",
                    broker_surface="TWS_ACTIVITY",
                    filters=pe.SCOPE.copy(),
                    pages_complete=True,
                    pages=1,
                    working_count=0,
                    source_time="no broker clock displayed",
                    original="broker-orders.txt",
                    observed_at=first.isoformat(),
                    issuers=source_ids,
                )
            ],
            source_exclusions=[
                dict(
                    issuer="LOCAL_UNTRANSMITTED 1",
                    finding="CANNOT_CONTRIBUTE_OUTSTANDING_OR_FUTURE_INSTRUCTIONS",
                    original="local-instructions.txt",
                    observed_at=first.isoformat(),
                )
            ],
            snapshot=dict(
                account=account,
                login="test-login",
                currency="USD",
                positions_at=last.isoformat(),
                funds_at=last.isoformat(),
                positions_original="positions.txt",
                funds_original="funds.txt",
                position_count=0,
                available_funds=available_funds,
                total_cash_value=total_cash_value,
            ),
            activity=dict(
                account=account,
                original="activity.txt",
                unexplained_count=0,
                untransmitted_count=0,
                scheduled_pending_count=0,
                intervening_executions=0,
                **{"from": first.isoformat(), "through": last.isoformat()},
            ),
            account_wide=coverage,
        )
        if edit:
            edit(receipt)
        manifest = packet / "receipt.json"
        manifest.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        manifest.chmod(0o400)
        subprocess.run(
            [
                "/usr/bin/ssh-keygen",
                "-Y",
                "sign",
                "-f",
                str(keyfile),
                "-n",
                pe.POLICY,
                str(manifest),
            ],
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
        )
        signature = manifest.with_suffix(".json.sig")
        signature.rename(packet / "receipt.sig")
        (packet / "receipt.sig").chmod(0o400)
        return packet

    return make


@pytest.mark.parametrize("grade", ["VERIFIED", "UNVERIFIED"])
def test_signed_packet_and_snapshot(pilot_packet, grade):
    packet = pilot_packet(**BINDING, grade=grade)
    evidence = pe.read_pilot_evidence(packet, **BINDING)
    assert evidence.grade == grade and evidence.login == "test-login"
    assert evidence.verified_at == (evidence.earliest if grade == "VERIFIED" else None)
    assert evidence == pe.read_pilot_evidence(packet, **BINDING)
    args = dict(AvailableFunds=Decimal("2000"), TotalCashValue=Decimal("2000"))
    evidence.check_snapshot(args, 0, 0)
    with pytest.raises(ValueError):
        evidence.check_snapshot(args | {"AvailableFunds": Decimal("1999")}, 0, 0)
    with pytest.raises(ValueError):
        evidence.check_snapshot(args, 1, 0)
    with pytest.raises(ValueError):
        evidence.check_snapshot(args, 0, 1)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("account", "DU999999"),
        ("client_id", 79),
        *((name, "e" * 64) for name in BINDING if name.endswith("sha256")),
    ],
)
def test_wrong_trusted_binding(pilot_packet, name, value):
    packet = pilot_packet(**BINDING)
    with pytest.raises(ValueError):
        pe.read_pilot_evidence(packet, **(BINDING | {name: value}))


def test_reviewer_signature_and_every_original_rechecked(pilot_packet):
    packet = pilot_packet(**BINDING)
    pe.read_pilot_evidence(packet, **BINDING)
    manifest = packet / "receipt.json"
    manifest.chmod(0o600)
    original = manifest.read_bytes()
    manifest.write_bytes(original.replace(b"500.00", b"400.00"))
    with pytest.raises(ValueError, match="signature"):
        pe.read_pilot_evidence(packet, **BINDING)
    manifest.write_bytes(original)
    retained = packet / "funds.txt"
    retained.chmod(0o600)
    retained.write_bytes(b"SYNTHETIC edited after review")
    with pytest.raises(ValueError, match="original_changed"):
        pe.read_pilot_evidence(packet, **BINDING)


@pytest.mark.parametrize(
    "edit",
    [
        lambda r: r["owner"]["inventory"].pop(),
        lambda r: r["working_views"][0]["issuers"].pop(),
        lambda r: r["owner"]["inventory"][0].update(writer_state="ACTIVE_ELSEWHERE"),
        lambda r: r["source_exclusions"][0].update(finding="LOGGED_OUT"),
        lambda r: r["activity"].update(untransmitted_count=1),
        lambda r: r["activity"].update(scheduled_pending_count=1),
        lambda r: r["activity"].update(intervening_executions=1),
        lambda r: r["activity"].update(unexplained_count=None),
        lambda r: r["working_views"][0].update(broker_surface="API_ALL_OPEN_ORDERS"),
        lambda r: r["working_views"][0].update(pages_complete=False),
        lambda r: r["working_views"][0]["filters"].pop("order_states"),
        lambda r: r["working_views"][0].update(working_count=True),
        lambda r: r["working_views"][0].update(working_count=1),
        lambda r: r["working_views"][0].update(account="OTHER"),
        lambda r: r["snapshot"].update(currency="BASE"),
        lambda r: r["snapshot"].update(available_funds="0"),
        lambda r: r["owner"].update(coverage_disposition="ACCEPT"),
        lambda r: r["owner"].update(custody="AT_OBSERVATION_ONLY"),
        lambda r: r["review"].update(independent_risk_review="OWNER_SELF_ASSESSED"),
        lambda r: r["snapshot"].update(funds_original="absent.txt"),
        lambda r: r["account_wide"].update(grade="VERIFIED"),
        lambda r: r["times"]["first"].update(boot_id="another boot"),
        lambda r: r["times"]["first"].update(monotonic_ns=0),
        lambda r: r["activity"].update(**{"from": r["times"]["last"]["utc"]}),
        lambda r: r.update(terms=["BUY", "QQQ", 1]),
        lambda r: r.update(ceiling="499.99"),
        lambda r: r.update(reviewer_key_sha256="f" * 64),
    ],
)
def test_even_validly_signed_contradictions_fail(pilot_packet, edit):
    packet = pilot_packet(**BINDING, edit=edit)
    with pytest.raises(ValueError):
        pe.read_pilot_evidence(packet, **BINDING)


def test_deadline_uses_both_clocks_without_restart_extension(pilot_packet, monkeypatch):
    packet = pilot_packet(**BINDING)
    receipt = pe.read_pilot_evidence(packet, **BINDING)
    expiry_ns = receipt.earliest_ns + 900_000_000_000
    monkeypatch.setattr(
        pe, "_clock", lambda: (receipt.expires_at - timedelta(microseconds=1), expiry_ns - 1000)
    )
    receipt.check_fresh()
    for wall, ns in [
        (receipt.expires_at, expiry_ns - 1000),
        (receipt.expires_at - timedelta(microseconds=1), expiry_ns),
        (receipt.latest, expiry_ns - 1000),
        (receipt.earliest, receipt.earliest_ns),
    ]:
        monkeypatch.setattr(pe, "_clock", lambda wall=wall, ns=ns: (wall, ns))
        with pytest.raises(ValueError, match="clock_disagreement"):
            receipt.check_fresh()
        with pytest.raises(ValueError, match="clock_disagreement"):
            pe.read_pilot_evidence(packet, **BINDING)


def _split_views(m):
    manual = m["working_views"][0]
    manual["issuers"].remove("API 1")
    manual["filters"]["users"] = ["test user"]
    api = manual | {
        "id": "second scoped view",
        "issuers": ["API 1"],
        "filters": manual["filters"] | {"clients": [m["client_id"]]},
    }
    m["working_views"].append(api)


def test_complementary_scoped_views_and_earlier_clock_checkpoint(pilot_packet):
    def edit(m):
        _split_views(m)
        # A half-second of controlled handoff after independent broker activity.
        first, last = m["times"]["first"], m["times"]["last"]
        through = pe._timestamp(last["utc"]) - timedelta(milliseconds=500)
        m["activity"]["through"] = m["owner"]["handoff"]["from"] = through.isoformat()
        first["utc"] = (pe._timestamp(first["utc"]) - timedelta(seconds=1)).isoformat()
        first["monotonic_ns"] -= 1_000_000_000
        m["activity"]["from"] = first["utc"]
        m["times"]["expires_at"] = (pe._timestamp(first["utc"]) + timedelta(minutes=15)).isoformat()

    packet = pilot_packet(**BINDING, edit=edit)
    evidence = pe.read_pilot_evidence(packet, **BINDING)
    assert evidence.grade == "UNVERIFIED" and evidence.verified_at is None


@pytest.mark.parametrize(
    "edit",
    [
        lambda m: m["working_views"][0]["filters"].update(users=["other user"]),
        lambda m: m["working_views"][1]["filters"].update(clients=[88]),
        lambda m: m["working_views"][1]["filters"].update(clients=[True]),
        lambda m: m["owner"]["handoff"].update(finding="UNKNOWN"),
        lambda m: m["owner"]["handoff"].update(**{"from": m["times"]["first"]["utc"]}),
        lambda m: m["working_views"][0].update(original=m["owner"]["original"]),
    ],
)
def test_scoped_views_cannot_claim_filtered_issuer_or_missing_custody(pilot_packet, edit):
    def change(m):
        _split_views(m)
        edit(m)

    packet = pilot_packet(**BINDING, edit=change)
    with pytest.raises(ValueError):
        pe.read_pilot_evidence(packet, **BINDING)


def test_scoped_views_cannot_claim_account_wide(pilot_packet):
    packet = pilot_packet(**BINDING, grade="VERIFIED", edit=_split_views)
    with pytest.raises(ValueError, match="account_wide_instant"):
        pe.read_pilot_evidence(packet, **BINDING)


def test_signing_namespace_and_wrong_independent_key(pilot_packet, monkeypatch):
    packet = pilot_packet(**BINDING)
    signature = packet / "receipt.sig"
    signature.chmod(0o600)
    args = [
        "/usr/bin/ssh-keygen",
        "-Y",
        "sign",
        "-f",
        str(packet.parent / "synthetic-reviewer"),
        "-n",
        "different-review-purpose",
    ]
    foreign = subprocess.run(
        args, check=True, capture_output=True, input=(packet / "receipt.json").read_bytes()
    )
    signature.write_bytes(foreign.stdout)
    with pytest.raises(ValueError, match="signature"):
        pe.read_pilot_evidence(packet, **BINDING)

    packet = pilot_packet(**BINDING)
    other = packet.parent / "synthetic-other"
    subprocess.run(
        ["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(other)],
        check=True,
        stdin=subprocess.DEVNULL,
    )
    key = pe._public_key(other.with_suffix(".pub").read_bytes())
    monkeypatch.setattr(pe, "_trusted_key", lambda: key)
    with pytest.raises(ValueError, match="signature"):
        pe.read_pilot_evidence(packet, **BINDING)


@pytest.mark.parametrize(
    ("uid", "mode", "access", "acl", "accepted"),
    [
        (0, 0o100444, False, b"", True),
        (0, 0o100444, False, b" 0: user:test allow read,readattr,readsecurity\n", True),
        (0, 0o100444, False, b" 0: user:test allow read,writeattr\n", False),
        (0, 0o100444, False, b" 0: user:test allow delete_child\n", False),
        (0, 0o100444, True, b"", False),
        (0, 0o100664, False, b"", False),
        (501, 0o100444, False, b"", False),
        (0, 0o120777, False, b"", False),
    ],
)
def test_os_anchor_policy_without_installation(
    tmp_path, monkeypatch, uid, mode, access, acl, accepted
):
    import base64
    from types import SimpleNamespace

    key = b"ssh-ed25519 " + base64.b64encode(
        b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(32)
    )
    anchor = tmp_path / "synthetic-test.pub"
    anchor.write_bytes(key)
    monkeypatch.setattr(pe, "ANCHOR", anchor)
    monkeypatch.setattr(pe.os, "getuid", lambda: 501)
    monkeypatch.setattr(pe.os, "geteuid", lambda: 501)
    monkeypatch.setattr(
        pe.Path,
        "lstat",
        lambda p: SimpleNamespace(
            st_uid=uid if p == anchor else 0, st_mode=mode if p == anchor else 0o40755
        ),
    )
    monkeypatch.setattr(pe.os, "access", lambda p, flag: p == anchor and access)
    monkeypatch.setattr(pe, "_command", lambda args: SimpleNamespace(stdout=acl))
    if accepted:
        assert pe._trusted_key() == key
    else:
        with pytest.raises(ValueError):
            pe._trusted_key()


def test_trial_pennies_under_hostile_decimal_context(pilot_packet):
    from decimal import localcontext

    packet = pilot_packet(**BINDING, limit="499.99", fee_budget="1.02", ceiling="501.00")
    with localcontext(prec=2), pytest.raises(ValueError, match="trial_ceiling"):
        pe.read_pilot_evidence(packet, **BINDING)


def test_cannot_replace_pilot_client_in_issuer_inventory(pilot_packet):
    def edit(m):
        next(s for s in m["owner"]["inventory"] if s["channel"] == "API")["client_id"] = 99

    with pytest.raises(ValueError, match="session_client_missing"):
        pe.read_pilot_evidence(pilot_packet(**BINDING, edit=edit), **BINDING)


def test_automatic_strategy_must_be_stopped_or_absent(pilot_packet):
    def edit(m):
        next(s for s in m["owner"]["inventory"] if s["channel"] == "SCHEDULED")["writer_state"] = (
            "EXCLUSIVE_OWNER"
        )

    with pytest.raises(ValueError, match="competing_writer"):
        pe.read_pilot_evidence(pilot_packet(**BINDING, edit=edit), **BINDING)
