"""Safe arithmetic for template rules (DECISIONS D6). No eval, Decimal only."""

import ast
from collections.abc import Callable, Mapping
from decimal import Decimal

from app.pricing.money import D, ceil_int


class RuleError(ValueError):
    """A template rule is malformed or references an unknown parameter."""


_FUNCS: dict[str, Callable[..., Decimal]] = {
    "min": lambda *a: min(a),
    "max": lambda *a: max(a),
    "ceil": ceil_int,
}


def evaluate(expression: str, names: Mapping[str, Decimal]) -> Decimal:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise RuleError(f"cannot parse rule {expression!r}") from exc
    return _eval(tree.body, names)


def _eval(node: ast.expr, names: Mapping[str, Decimal]) -> Decimal:  # noqa: PLR0911
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return D(str(node.value))
    if isinstance(node, ast.Name):
        if node.id not in names:
            raise RuleError(f"unknown parameter {node.id!r}")
        return names[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval(node.operand, names)
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, names), _eval(node.right, names)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCS
        and not node.keywords
    ):
        return _FUNCS[node.func.id](*(_eval(a, names) for a in node.args))
    raise RuleError(f"unsupported expression element {ast.dump(node)}")
