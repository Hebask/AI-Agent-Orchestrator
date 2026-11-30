import pytest

from app.tools.registry import tool_calculator


@pytest.mark.parametrize(
    ("expression", "expected"),
    [("(2 + 5) * 3", 21.0), ("-3.5 + 8 / 2", 0.5), ("2 ** 5 + 9 // 2", 36.0)],
)
def test_calculator_returns_finite_result(expression: str, expected: float) -> None:
    assert tool_calculator({"expression": expression}) == {"ok": True, "result": expected}


@pytest.mark.parametrize(
    "expression",
    [None, 42, "(2, 3)", "3 / 0", "2 ** 101", "(-1) ** 0.5", "1" * 129],
)
def test_calculator_rejects_out_of_contract_input(expression: object) -> None:
    result = tool_calculator({"expression": expression})
    assert result["ok"] is False
    assert "result" not in result
