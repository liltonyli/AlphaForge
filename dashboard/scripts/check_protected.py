"""Reproduce all protected inventory algorithms without importing Broker modules."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "dashboard/docs/protected-before.json"


def current() -> dict:
    paths = sorted(
        [
            *ROOT.glob("src/**/*.py"),
            *ROOT.glob("tools/**/*.py"),
            ROOT / "uv.lock",
            ROOT / "pyproject.toml",
        ]
    )
    inventory = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    compact = hashlib.sha256(
        json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    spaced = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    assert inventory == json.loads(BASELINE.read_text())["inventory"], (
        "Protected inventory changed; do not execute extracted digest functions"
    )
    # Execute only the reviewed, pure digest function definitions extracted by AST.
    # No protected module imports, launchers, durable slots or deployment records.
    results = []
    for relative, names, function, args in (
        ("tools/ibkr_paper_buy_once.py", {"source_digest"}, "source_digest", ()),
        (
            "src/alphaforge/ibkr/live_quote_probe.py",
            {"source_digest", "digest"},
            "source_digest",
            (ROOT,),
        ),
    ):
        tree = ast.parse((ROOT / relative).read_text())
        subset = ast.Module(
            body=[
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name in names
            ],
            type_ignores=[],
        )
        scope = {"ROOT": ROOT, "Path": Path, "hashlib": hashlib, "json": json}
        exec(compile(subset, relative, "exec"), scope)
        results.append(scope[function](*args))
    relative = "src/alphaforge/ibkr/account_positions_gate.py"
    tree = ast.parse((ROOT / relative).read_text())
    subset = ast.Module(
        body=[
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_artifact_digest"
        ],
        type_ignores=[],
    )

    def require(condition: object, reason: str) -> None:
        assert condition, reason

    scope = {
        "__file__": str(ROOT / relative),
        "Path": Path,
        "hashlib": hashlib,
        "json": json,
        "require": require,
    }
    exec(compile(subset, relative, "exec"), scope)
    assert scope["_artifact_digest"]() == spaced, "Account digest algorithm changed"
    assert results == [compact, compact], "Protected digest algorithm changed"
    return {
        "file_count": len(paths),
        "buy_probe_sha256": compact,
        "account_artifact_sha256": spaced,
        "inventory": inventory,
    }


def main() -> None:
    before = json.loads(BASELINE.read_text())
    after = current()
    for name, value in after.items():
        assert value == before[name], f"Protected inventory changed: {name}"
    print(json.dumps({k: v for k, v in after.items() if k != "inventory"}, indent=2))
    print("PASS: protected inventory exactly preserved; deployment authorization NOT assessed.")


if __name__ == "__main__":
    main()
