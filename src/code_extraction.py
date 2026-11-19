
import re


def extract_python_code(raw: str) -> str:
    """
    Extract Python code from an LLM response.

    If a fenced code block exists, use its contents.
    Otherwise, preserve the original response.

    Do not automatically fix syntax errors.
    """

    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Empty model response")

    # Prefer an explicitly labeled Python code block.
    python_block = re.search(
        r"```(?:python|py)[ \t]*\r?\n(.*?)\r?\n```",
        raw,
        flags=re.DOTALL | re.IGNORECASE,
    )

    if python_block:
        return python_block.group(1).strip()

    # Allow an unlabeled code block.
    generic_block = re.search(
        r"```[ \t]*\r?\n(.*?)\r?\n```",
        raw,
        flags=re.DOTALL,
    )

    if generic_block:
        return generic_block.group(1).strip()

    # Code-only response or malformed response.
    # Preserve it without attempting to repair it.
    return raw.strip()

