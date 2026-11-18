
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("OPENROUTER_API_KEY")
MODEL = "qwen/qwen-2.5-coder-32b-instruct"

if not API_KEY:
    raise RuntimeError("OPENROUTER_API_KEY is missing from .env")

problem = """
Write a Python 3 program that reads two integers
from standard input and prints their sum.

Input:
3 5

Output:
8
"""

payload = {
    "model": MODEL,
    "messages": [
        {
            "role": "user",
            "content": (
                "Solve this programming problem. "
                "Return only executable Python 3 code.\n\n"
                + problem
            ),
        }
    ],
    "temperature": 0.7,
    "max_completion_tokens": 500,
}

print("Connecting to OpenRouter...")

response = requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    },
    json=payload,
    timeout=120,
)

response.raise_for_status()
data = response.json()

content = data["choices"][0]["message"]["content"]
if not isinstance(content, str) or not content.strip():
    raise RuntimeError("The model returned no code.")

# Remove a Markdown code fence if present.
code = content.strip()
lines = code.splitlines()
if (
    len(lines) >= 3
    and lines[0].startswith("```")
    and lines[-1].strip() == "```"
):
    code = "\n".join(lines[1:-1])

output_dir = Path("results")
output_dir.mkdir(exist_ok=True)

(output_dir / "first_solution.py").write_text(
    code + "\n", encoding="utf-8"
)
(output_dir / "first_response.json").write_text(
    json.dumps(data, indent=2), encoding="utf-8"
)

usage = data.get("usage") or {}

print("\nGenerated code:\n")
print(code)
print("\n--- Token Usage ---")
print("Input:", usage.get("prompt_tokens"))
print("Output:", usage.get("completion_tokens"))
print("Total:", usage.get("total_tokens"))
print("Returned model:", data.get("model"))
print("\nSaved to results/first_solution.py")
