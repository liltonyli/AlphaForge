"""Architectural source guards supplement behavior tests; not a hostile-process sandbox."""

import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_no_broker_or_execution_dependencies():
    allowed = {
        "argparse",
        "ast",
        "contextlib",
        "collections",
        "csv",
        "dataclasses",
        "datetime",
        "decimal",
        "hashlib",
        "http",
        "io",
        "json",
        "os",
        "pathlib",
        "re",
        "stat",
        "socket",
        "sys",
        "threading",
        "typing",
        "uuid",
    }
    relative = {"safeio", "schema", "research", "publication"}
    for path in (ROOT / "dashboard/backend").glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in allowed for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert (
                    node.module in relative if node.level else node.module.split(".")[0] in allowed
                )
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    assert node.func.attr not in {
                        "connect",
                        "connect_ex",
                        "create_connection",
                        "system",
                        "popen",
                        "spawn",
                        "execve",
                    }
                elif isinstance(node.func, ast.Name):
                    assert node.func.id not in {"eval", "exec", "__import__", "compile"}


def test_protected_inventory_preserved():
    spec = importlib.util.spec_from_file_location(
        "check_protected", ROOT / "dashboard/scripts/check_protected.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()
