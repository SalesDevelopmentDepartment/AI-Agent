import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "hp"
FORBIDDEN = {
    "domain": ("hp.application", "hp.infrastructure", "hp.interfaces"),
    "application": ("hp.infrastructure", "hp.interfaces"),
    "infrastructure": ("hp.interfaces",),
}
MAX_LINES = 500


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def _modules(layer: str) -> list[Path]:
    return sorted((PACKAGE / layer).rglob("*.py"))


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_dependency_rule(layer):
    violations = [f"{p.relative_to(ROOT)} -> {m}" for p in _modules(layer) for m in _imports(p)
                  if m.startswith(FORBIDDEN[layer])]
    assert not violations, violations


def test_no_relative_imports():
    offenders = [str(p.relative_to(ROOT)) for p in PACKAGE.rglob("*.py")
                 if any(isinstance(n, ast.ImportFrom) and n.level for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))))]
    assert not offenders, offenders


def test_file_size_limit():
    files = [p for d in ("hp", "tests", "scripts", "sql") for p in (ROOT / d).rglob("*")
             if p.suffix in (".py", ".sql", ".ps1")]
    too_long = [(str(p.relative_to(ROOT)), n) for p in files if (n := len(p.read_text(encoding="utf-8").splitlines())) > MAX_LINES]
    assert not too_long, too_long
