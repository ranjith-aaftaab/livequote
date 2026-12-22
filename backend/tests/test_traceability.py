"""T38: every test ID, test function and module path named in TRACEABILITY.md exists."""

import re

from app.paths import REPO_ROOT

DOC = (REPO_ROOT / "docs" / "TRACEABILITY.md").read_text(encoding="utf-8")


def _index() -> dict[str, str]:
    return dict(re.findall(r"^\| (T\d+|benchmark|backtest|demo) \| `([^`]+)` \|$", DOC, re.M))


def test_t38_matrix_references_exist() -> None:
    index = _index()
    assert {f"T{n}" for n in range(1, 39)} <= set(index)
    for ref, node in index.items():
        path, func = node.split("::")
        source = (REPO_ROOT / "backend" / path).read_text(encoding="utf-8")
        assert f"def {func}(" in source, f"{ref}: {node} missing"
    matrix = DOC.split("## Test ID index")[0]
    for cited in re.findall(r"\b(T\d+|benchmark|backtest)\b", matrix):
        assert cited in index, f"{cited} cited in the matrix but not indexed"
    for path in re.findall(r"`((?:backend|frontend|data|docs)/[^`]+?)`", matrix):
        assert (REPO_ROOT / path).exists(), f"{path} does not exist"
