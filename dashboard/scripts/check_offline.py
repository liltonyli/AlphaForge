"""Dependency-free source/lock guards; not a substitute for frontend runtime tests."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def resolve_package(packages: dict[str, dict], parent: str, name: str) -> str:
    parts = parent.split("/") if parent else []
    while parts:
        candidate = "/".join([*parts, "node_modules", name])
        if candidate in packages:
            return candidate
        parts.pop()
    candidate = f"node_modules/{name}"
    assert candidate in packages, f"Missing lock dependency: {parent}: {name}"
    return candidate


def main() -> None:
    manifest = json.loads((ROOT / "package.json").read_text())
    lock = json.loads((ROOT / "package-lock.json").read_text())
    packages = lock["packages"]
    for group in ("dependencies", "devDependencies"):
        assert manifest[group] == packages[""][group], f"Root lock mismatch: {group}"
        for name, version in manifest[group].items():
            assert packages[resolve_package(packages, "", name)]["version"] == version
    for path, entry in packages.items():
        if not path:
            continue
        assert entry["resolved"].startswith("https://registry.npmjs.org/")
        assert entry["integrity"].startswith("sha512-"), f"Missing SHA-512: {path}"
        edges = dict(entry.get("dependencies", {}))
        edges.update(entry.get("optionalDependencies", {}))
        for name in entry.get("peerDependencies", {}):
            if not entry.get("peerDependenciesMeta", {}).get(name, {}).get("optional"):
                edges[name] = entry["peerDependencies"][name]
        for name in edges:
            resolve_package(packages, path, name)

    sources = sorted((ROOT / "src").rglob("*.ts"))
    sources += sorted((ROOT / "src").rglob("*.tsx"))
    forbidden = re.compile(r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\s*\(")
    import_pattern = re.compile(r"\bfrom\s+['\"]([^'\"]+)['\"]")
    for path in sources:
        content = path.read_text()
        if path == ROOT / "src/api.ts":
            expected = (ROOT / "scripts/api-client.sha256").read_text().strip()
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, (
                "Review API client change"
            )
            assert len(forbidden.findall(content)) == 1, "Exactly one reviewed fetch"
        else:
            assert not forbidden.search(content), f"Network primitive in {path}"
        assert not re.search(r"\b(?:globalThis|window)\s*\[", content), (
            "Review indirect global access"
        )
        assert not re.search(r"\b(?:eval|Function|Worker|SharedWorker|importScripts)\s*\(", content)
        assert not re.search(r"(?:https?|wss?)://|(?:7496|7497|4001|4002)", content), (
            "Review remote endpoint"
        )
        assert "import(" not in content, f"Review dynamic import in {path}"
        for specifier in import_pattern.findall(content):
            if specifier.startswith("."):
                target = path.parent / specifier
                assert any(target.with_suffix(ext).is_file() for ext in (".ts", ".tsx")), (
                    f"Missing local import: {path}: {specifier}"
                )
            else:
                assert specifier in {"react", "react-dom/client"}, (
                    f"Review external runtime import: {specifier}"
                )
    html = (ROOT / "index.html").read_text()
    assert '<html lang="zh-CN">' in html
    assert 'http-equiv="Content-Security-Policy"' in html
    styles = "\n".join(path.read_text() for path in (ROOT / "src/styles").glob("*.css"))
    assert "prefers-reduced-motion: reduce" in styles
    assert not re.search(r"(?:@import|url\s*\()", styles), "Review remote CSS/assets"
    print(f"PASS: {len(packages) - 1} locked packages have complete references and SHA-512.")
    print(
        f"PASS: {len(sources)} TS/TSX sources restrict networking "
        "to the hash-pinned same-origin GET client."
    )
    print("PASS: zh-CN entry, CSP, reduced-motion CSS and no external CSS/assets.")
    print("LIMIT: static guards do not verify npm installation, types, rendering or interactions.")


if __name__ == "__main__":
    main()
