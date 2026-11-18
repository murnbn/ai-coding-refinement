
import json
from pathlib import Path
from huggingface_hub import hf_hub_download

DATASET = "livecodebench/code_generation_lite"
REVISION = "0fe84c3912ea0c4d4a78037083943e8f0c4dd505"
VERSION = "v6"
FILENAME = "test6.jsonl"

print("Loading LiveCodeBench dataset...")
print("Dataset:", DATASET)
print("Version:", VERSION)
print("Revision:", REVISION)

# Download the dataset file to Hugging Face's local cache.
# It will be reused on subsequent runs.
file_path = hf_hub_download(
    repo_id=DATASET,
    filename=FILENAME,
    repo_type="dataset",
    revision=REVISION,
)

print("\nDataset downloaded successfully!")
print("File size:", round(
    Path(file_path).stat().st_size / (1024 * 1024), 1
), "MB")

# Read the first problem from the JSONL file.
with open(file_path, "r", encoding="utf-8") as f:
    problem = json.loads(next(f))

print("\n--- Problem Information ---")
print("ID:", problem.get("question_id"))
print("Title:", problem.get("question_title"))
print("Difficulty:", problem.get("difficulty"))
print("Date:", problem.get("contest_date"))
print("Platform:", problem.get("platform"))

print("\n--- Problem Statement ---")
print(problem.get("question_content", "")[:1500])

print("\n--- Available Fields ---")
print(list(problem.keys()))

print("\nDataset inspection successful!")
