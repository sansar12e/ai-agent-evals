"""Download the two WixQA files (MIT license) that the test uses, at the exact version used here.

    python3 download_data.py
"""
import hashlib
import json
from pathlib import Path

import httpx

HERE = Path(__file__).parent
BASE = "https://huggingface.co/datasets/Wix/WixQA/resolve/d662dc42479c14e202eccd832f8c4b66a035c4cc/"
FILES = {  # file here: (file in the dataset, SHA-256 of the file here)
    "wixqa-help-articles.jsonl": ("wix_kb_corpus/wix_kb_corpus.jsonl",
                                  "46b852c60b85fb1828e7c6118bb56ba796eba99120a6b69c6b984c06e1c5e1fe"),
    "wixqa-expert-questions.json": ("wixqa_expertwritten/test.jsonl",
                                    "f625d621f1e6f1224caa8880b3b4929358ed4cadd886d910c0c02f816073fe07"),
}

for name, (source, expected) in FILES.items():
    if (HERE / name).exists():
        print(f"{name} is already here")
        continue
    data = httpx.get(BASE + source, follow_redirects=True, timeout=300).raise_for_status().content
    if name.endswith(".json"):  # one JSON list instead of one row per line
        rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
        data = json.dumps(rows, ensure_ascii=False).encode("utf-8")
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"{name} is not the version used in this test, so it was not saved")
    (HERE / name).write_bytes(data)
    print(f"{name} saved")
