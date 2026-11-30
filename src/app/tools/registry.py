from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

_ARITHMETIC: dict[type[ast.operator], Callable[[float, float], float | complex]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Pow: operator.pow,
}
_UNARY: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_MAX_EXPRESSION_LENGTH = 128
_MAX_ABS_EXPONENT = 100


def tool_now(_: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "utc": datetime.now(timezone.utc).isoformat()}


def _calculate(node: ast.expr) -> float:
    value: float | complex
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        value = float(node.value)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        value = _UNARY[type(node.op)](_calculate(node.operand))
    elif isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
        left = _calculate(node.left)
        right = _calculate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_ABS_EXPONENT:
            raise ValueError("Exponent is too large.")
        value = _ARITHMETIC[type(node.op)](left, right)
    else:
        raise ValueError("Unsupported arithmetic expression.")

    if not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError("A finite real result is required.")

    return float(value)


def tool_calculator(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("expression")
    if not isinstance(raw, str):
        return {"ok": False, "error": "A text expression is required."}

    expression = raw.strip()
    if (
        not expression
        or len(raw) > _MAX_EXPRESSION_LENGTH
        or not re.fullmatch(r"[0-9+*/().\s-]+", expression)
    ):
        return {"ok": False, "error": "A short arithmetic expression is required."}

    try:
        value = _calculate(ast.parse(expression, mode="eval").body)
    except (SyntaxError, ValueError, ArithmeticError):
        return {"ok": False, "error": "Unsupported or non-finite arithmetic expression."}

    return {"ok": True, "result": value}


TOOLS = {
    "now": tool_now,
    "calculator": tool_calculator,
}
