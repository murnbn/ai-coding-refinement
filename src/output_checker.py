
from decimal import Decimal, InvalidOperation


def outputs_match(actual: str, expected: str) -> bool:
    """Compare stdin-program outputs using LiveCodeBench-style rules."""

    actual_lines = [
        line.strip()
        for line in actual.strip().split("\n")
    ]

    expected_lines = [
        line.strip()
        for line in expected.strip().split("\n")
    ]

    if len(actual_lines) != len(expected_lines):
        return False

    for actual_line, expected_line in zip(
        actual_lines, expected_lines
    ):
        # Exact line match
        if actual_line == expected_line:
            continue

        # Numeric-token comparison
        try:
            actual_numbers = [
                Decimal(token)
                for token in actual_line.split()
            ]
            expected_numbers = [
                Decimal(token)
                for token in expected_line.split()
            ]
        except InvalidOperation:
            return False

        if actual_numbers != expected_numbers:
            return False

    return True
