"""Turn every help article into a vector (an embedding) with Gemini Embedding 2.

    GEMINI_API_KEY=... python3 build_vectors.py

Progress is saved after every request. If the program stops, for example at a rate
limit, run the same command again and it continues.
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx
import numpy as np
from google import genai
from google.genai import errors, types

HERE = Path(__file__).parent
MODEL = "gemini-embedding-2"
SIZE = 768                  # numbers per vector
MAX_CHARS = 30000           # the model reads up to 8,192 tokens; longer articles are cut
TOKENS_PER_REQUEST = 12000  # estimated as characters / 4
TOKENS_PER_MINUTE = int(os.environ.get("TOKENS_PER_MINUTE", 25000))  # change this to match your rate limit
VECTORS = HERE / "article-vectors.npy"


def document_text(article):
    text = article["contents"].removeprefix(article["title"]).strip()
    return f"title: {article['title']} | text: {text[:MAX_CHARS]}"


def embed(client, texts):
    """Return one normalized vector for each text."""
    result = client.models.embed_content(
        model=MODEL,
        contents=[types.Content(parts=[types.Part(text=t)]) for t in texts],
        config=types.EmbedContentConfig(output_dimensionality=SIZE))
    vectors = np.array([e.values for e in result.embeddings], dtype=np.float32)
    if vectors.shape != (len(texts), SIZE):
        raise ValueError(f"Expected {len(texts)} vectors, got {vectors.shape}")
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def main(limit=None):
    with open(HERE / "wixqa-help-articles.jsonl", encoding="utf-8") as f:
        texts = [document_text(json.loads(line)) for line in f][:limit]
    path = VECTORS if limit is None else HERE / "trial-vectors.npy"
    vectors = np.load(path) if path.exists() else np.zeros((len(texts), SIZE), dtype=np.float32)
    client = genai.Client(http_options=types.HttpOptions(timeout=120000))
    todo = [i for i in range(len(texts)) if not vectors[i].any()]
    print(f"{len(todo)} of {len(texts)} articles to do", flush=True)

    failures = 0
    while todo:
        batch, tokens = [], 0
        for i in todo[:100]:
            size = len(texts[i]) / 4
            if batch and tokens + size > TOKENS_PER_REQUEST:
                break
            batch.append(i)
            tokens += size
        started = time.time()
        try:
            vectors[batch] = embed(client, [texts[i] for i in batch])
        except (errors.APIError, httpx.TransportError) as error:
            failures += 1
            message = str(error)
            daily = "PerDay" in message
            temporary = isinstance(error, httpx.TransportError) or error.code in (429, 500, 502, 503, 504)
            if daily or not temporary or failures == 6:
                sys.exit(f"Stopped with {len(todo)} articles left: {message[:1500]}")
            print(f"Waiting after an error: {message[:200]}", flush=True)
            time.sleep(60)
            continue
        failures = 0
        np.save(path, vectors)
        todo = todo[len(batch):]
        print(f"{len(texts) - len(todo)} done", flush=True)
        if todo:
            time.sleep(max(0, tokens / TOKENS_PER_MINUTE * 60 - (time.time() - started)))
    print("Finished")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
