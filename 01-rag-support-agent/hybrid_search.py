"""Hybrid search for version 2: BM25 (same words) + vectors (same meaning).

Both searches rank the articles. Reciprocal Rank Fusion combines the two lists: an article
gets 1 / (60 + its place) points from each list, and the articles with the most points win.
"""
import json
import time
from pathlib import Path

import httpx
import numpy as np
from google import genai
from google.genai import errors, types

from agent import ARTICLES_PER_SEARCH, ArticleSearch
from build_vectors import VECTORS, embed

HERE = Path(__file__).parent
CANDIDATES = 50  # how many articles each search puts forward
RRF_K = 60       # the usual value for this method


class HybridSearch(ArticleSearch):
    def __init__(self, articles_path, vectors_path=VECTORS, cache_path=HERE / "query-vectors.json",
                 embed_texts=None):
        super().__init__(articles_path)
        self.vectors = np.load(vectors_path)
        if len(self.vectors) != len(self.articles) or not self.vectors.any(axis=1).all():
            raise ValueError("Some articles have no vector yet. Run build_vectors.py first.")
        self.number_of = {article["id"]: number for number, article in enumerate(self.articles)}
        self.cache_path = Path(cache_path)
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self.embed_texts = embed_texts or self._embed_with_gemini
        self.client = None

    def _embed_with_gemini(self, texts):
        if self.client is None:
            self.client = genai.Client(http_options=types.HttpOptions(timeout=60000))
        for attempt in range(4):
            try:
                return embed(self.client, texts)
            except errors.APIError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
            except httpx.TransportError:
                if attempt == 3:
                    raise
            time.sleep(20 * (attempt + 1))

    def prepare(self, queries):
        """Embed the queries we haven't seen yet. They are saved, so a repeated search gives the same result."""
        new = [q for q in dict.fromkeys(queries) if q not in self.cache]
        for start in range(0, len(new), 50):
            batch = new[start:start + 50]
            vectors = self.embed_texts([f"task: search result | query: {q}" for q in batch])
            self.cache.update({q: [float(x) for x in v] for q, v in zip(batch, vectors)})
            self.cache_path.write_text(json.dumps(self.cache))

    def bm25_ranking(self, query, limit):
        return [self.number_of[a["id"]] for a in super().search(query, limit=limit)]

    def vector_ranking(self, query, limit):
        self.prepare([query])
        similarity = self.vectors @ np.array(self.cache[query], dtype=np.float32)
        return np.argsort(-similarity, kind="stable")[:limit].tolist()

    def hybrid_ranking(self, query, limit):
        points = {}
        for ranking in (self.bm25_ranking(query, CANDIDATES), self.vector_ranking(query, CANDIDATES)):
            for place, number in enumerate(ranking, start=1):
                points[number] = points.get(number, 0) + 1 / (RRF_K + place)
        return sorted(points, key=lambda number: (-points[number], number))[:limit]

    def search(self, query, limit=ARTICLES_PER_SEARCH):
        return [self.articles[number] for number in self.hybrid_ranking(query, limit)]


class VectorSearch(HybridSearch):
    """Version 2: vectors only. It did better than hybrid search in compare_search.py."""

    def search(self, query, limit=ARTICLES_PER_SEARCH):
        return [self.articles[number] for number in self.vector_ranking(query, limit)]
