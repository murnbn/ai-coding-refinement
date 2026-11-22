
import os
import ast
import json
import re
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

config = json.loads(
    (ROOT / "config/experiment.json").read_text()
)

MODEL = os.getenv("TEST_MODEL", config["model"])
API_KEY = os.environ["OPENROUTER_API_KEY"]

broken_code = """
def count_items():
    count = 0
    for i in range(10):
        count += 1return count

print(count_items())
"""

prompt = (
    "Fix the syntax error in the following Python code.\n"
    "Return only complete, valid Python code.\n"
    "Do not include explanations or Markdown.\n\n"
    + broken_code
)

response = requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    },
    json={
        "model": MODEL,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0,
        "max_completion_tokens": 500,
    },
    timeout=120,
)

response.raise_for_status()
data = response.json()

choice = data["choices"][0]
raw = choice["message"]["content"]

if not isinstance(raw, str) or not raw.strip():
    raise ValueError("Empty model response")

match = re.search(
    r"```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```",
    raw,
    flags=re.DOTALL | re.IGNORECASE,
)

code = match.group(1).strip() if match else raw.strip()

print("Model:", data.get("model"))
print("\n--- Model Response ---")
print(raw)

print("\n--- Syntax Validation ---")

try:
    ast.parse(code)
    print("VALID PYTHON")
except SyntaxError as error:
    print("INVALID PYTHON")
    print("Error:", error)

print("\nFinish reason:", choice.get("finish_reason"))
print("Token usage:", data.get("usage"))

output_dir = ROOT / "results" / "diagnostics"
output_dir.mkdir(parents=True, exist_ok=True)

model_name = MODEL.replace("/", "__").replace(":", "_")

(output_dir / f"syntax_probe_{model_name}.json").write_text(
    json.dumps(data, indent=2),
    encoding="utf-8",
)
