
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from huggingface_hub import hf_hub_download
from src.code_extraction import extract_python_code

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

API_KEY = os.getenv("OPENROUTER_API_KEY")

if not API_KEY:
    raise RuntimeError("Missing OPENROUTER_API_KEY in .env")

config = json.loads(
    (ROOT / "config/experiment.json").read_text()
)

MODEL = os.getenv("TEST_MODEL", config["model"])
DATASET = config["dataset"]
REVISION = config["dataset_revision"]
PROBLEM_ID = os.getenv("TEST_PROBLEM_ID", "abc387_c")

# 1. Load the dataset from the fixed revision
print("Loading benchmark...")

file_path = hf_hub_download(
    repo_id=DATASET,
    filename="test6.jsonl",
    repo_type="dataset",
    revision=REVISION,
)

# 2. Find the selected coding problem
problem = None

with open(file_path, encoding="utf-8") as f:
    for line in f:
        item = json.loads(line)
        if item["question_id"] == PROBLEM_ID:
            problem = item
            break

if problem is None:
    raise ValueError(f"Problem {PROBLEM_ID} not found")

print("Problem:", problem["question_title"])
print("Difficulty:", problem["difficulty"])

# Only use the problem statement.
# Do not send hidden tests to the model.
statement = problem["question_content"]

prompt = (
    "Solve the following programming problem in Python 3.\n"
    "Read input from standard input.\n"
    "Write output to standard output.\n"
    "Return only executable Python code.\n\n"
    + statement
)

# 3. Request one AI-generated solution
print("\nGenerating solution...")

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
        "temperature": 0.7,
        "max_completion_tokens": 2048,
    },
    timeout=120,
)

response.raise_for_status()
data = response.json()

content = data["choices"][0]["message"]["content"]

if not isinstance(content, str) or not content.strip():
    raise RuntimeError("Model returned empty content")

# 4. Extract code
code = extract_python_code(content)
lines = code.splitlines()

if (
    len(lines) >= 3
    and lines[0].startswith("```")
    and lines[-1].strip() == "```"
):
    code = "\n".join(lines[1:-1])

# 5. Save generated code and metadata
safe_model = MODEL.replace("/", "__")

output_dir = (
    ROOT / "results"
    / "model_checks"
    / safe_model
    / PROBLEM_ID
)
output_dir.mkdir(parents=True, exist_ok=True)

(output_dir / "solution.py").write_text(
    code + "\n", encoding="utf-8"
)

(output_dir / "problem.txt").write_text(
    statement, encoding="utf-8"
)

usage = data.get("usage") or {}

metadata = {
    "problem_id": PROBLEM_ID,
    "title": problem["question_title"],
    "difficulty": problem["difficulty"],
    "dataset_revision": REVISION,
    "requested_model": MODEL,
    "returned_model": data.get("model"),
    "temperature": 0.7,
    "max_completion_tokens": 2048,
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "usage": usage,
}

(output_dir / "metadata.json").write_text(
    json.dumps(metadata, indent=2),
    encoding="utf-8",
)
(output_dir / "raw_response.txt").write_text(
    content,
    encoding="utf-8",
)

# 6. Display results
print("\n--- Generated Solution ---")
print(code)

print("\n--- Token Usage ---")
print("Input:", usage.get("prompt_tokens"))
print("Output:", usage.get("completion_tokens"))
print("Total:", usage.get("total_tokens"))

print("\nSaved successfully!")
print("Location:", output_dir)
