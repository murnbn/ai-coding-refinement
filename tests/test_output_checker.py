
from src.output_checker import outputs_match


def test_exact_match():
    assert outputs_match("2024\n", "2024")


def test_outer_whitespace():
    assert outputs_match(" 2024 \n", "2024")


def test_numeric_formatting():
    assert outputs_match("1.0  2.00", "1 2")


def test_wrong_answer():
    assert not outputs_match("2023", "2024")


def test_different_line_counts():
    assert not outputs_match("1\n2", "1 2")


def test_different_text():
    assert not outputs_match("YES", "NO")


def test_decimal_values():
    assert outputs_match("0.50", "0.5")
