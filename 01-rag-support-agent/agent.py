"""A small customer support agent, version 1.

The model decides what to search for. This code runs the search in the Wix help
articles (WixQA, MIT license), gives the results back, and records every step.

Ask one question:
    GEMINI_API_KEY=... python3 agent.py "How can I restore some deleted products?"
"""
import json
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from google import genai
from google.genai import errors, types

MODEL = "gemini-3.5-flash-lite"
MAX_SEARCHES = 4          # stops the agent from searching forever
ARTICLES_PER_SEARCH = 3
MAX_ARTICLE_CHARS = 15000  # very long articles are cut here
SECONDS_BETWEEN_REQUESTS = 4.2  # stays under 15 requests a minute
TIMEOUT_MS = 60000         # give up on a request after a minute and try again

INSTRUCTIONS = """You are a customer support assistant for Wix, a website builder.
Answer the customer's question using only the Wix help articles you find with the search_articles tool.
Always search before you answer.
If the articles do not contain the answer, say that you could not find it.
Keep the answer short and clear."""

# Version 3 adds one instruction and changes nothing else.
ACCOUNT_INSTRUCTION = """
You cannot see the customer's account, site or data. If the question is about them, say that you cannot see them."""

SEARCH_TOOL = types.Tool(function_declarations=[types.FunctionDeclaration(
    name="search_articles",
    description=f"Search the Wix help articles by keywords. Returns the {ARTICLES_PER_SEARCH} best matches.",
    parameters_json_schema={
        "type": "object",
        "properties": {"query": {"type": "string", "description": "The words to search for"}},
        "required": ["query"],
    },
)])


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


class ArticleSearch:
    """Keyword search with BM25: rare words count more, and long articles get no unfair advantage."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.articles = [json.loads(line) for line in f]
        self.lengths = []
        self.index = {}  # word -> list of (article number, how often the word appears)
        for number, article in enumerate(self.articles):
            counts = Counter(words(article["contents"]))  # contents start with the title
            self.lengths.append(sum(counts.values()))
            for word, count in counts.items():
                self.index.setdefault(word, []).append((number, count))
        self.average_length = sum(self.lengths) / len(self.lengths)

    def search(self, query, limit=ARTICLES_PER_SEARCH, k1=1.5, b=0.75):
        scores = Counter()
        for word in set(words(query)):
            matches = self.index.get(word, [])
            rarity = math.log(1 + (len(self.articles) - len(matches) + 0.5) / (len(matches) + 0.5))
            for number, count in matches:
                length = 1 - b + b * self.lengths[number] / self.average_length
                scores[number] += rarity * count * (k1 + 1) / (count + k1 * length)
        return [self.articles[number] for number, _ in scores.most_common(limit)]


class Agent:
    def __init__(self, articles_path, model=MODEL, search=None, instructions=INSTRUCTIONS):
        # The key is read from GEMINI_API_KEY.
        self.client = genai.Client(http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        self.model = model
        self.instructions = instructions
        self.search = search or ArticleSearch(articles_path)  # version 1: BM25
        self.last_request = 0.0

    def _ask_model(self, conversation, can_search):
        """Send one request. Wait to respect the rate limit, and retry temporary errors."""
        config = types.GenerateContentConfig(
            system_instruction=self.instructions,
            tools=[SEARCH_TOOL],
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode="AUTO" if can_search else "NONE")),
        )
        for attempt in range(4):
            time.sleep(max(0, self.last_request + SECONDS_BETWEEN_REQUESTS - time.time()))
            self.last_request = time.time()
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=conversation, config=config)
            except errors.APIError as error:
                if error.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise
            except httpx.TransportError:  # the connection dropped or timed out
                if attempt == 3:
                    raise
            time.sleep(20 * (attempt + 1))

    def answer(self, question):
        """The agent loop: the model searches and reads until it answers."""
        conversation = [types.Content(role="user", parts=[types.Part(text=question)])]
        record = {"question": question, "model": self.model, "searches": [], "answer": "",
                  "requests": 0, "input_tokens": 0, "output_tokens": 0, "stopped_because": ""}

        while True:
            can_search = len(record["searches"]) < MAX_SEARCHES
            response = self._ask_model(conversation, can_search)
            record["requests"] += 1
            usage = response.usage_metadata
            if usage:
                record["input_tokens"] += usage.prompt_token_count or 0
                record["output_tokens"] += (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)

            candidate = response.candidates[0] if response.candidates else None
            parts = (candidate.content.parts if candidate and candidate.content else None) or []
            calls = [part.function_call for part in parts if part.function_call]

            if not calls or not can_search:
                record["answer"] = "".join(p.text for p in parts if p.text and not p.thought).strip()
                reason = candidate.finish_reason if candidate else None
                record["stopped_because"] = reason.name if reason else "NO_RESPONSE"
                return record

            conversation.append(candidate.content)
            results = []
            for call in calls:
                query = str((call.args or {}).get("query", ""))
                found = self.search.search(query)
                record["searches"].append({
                    "query": query,
                    "found": [{"id": a["id"], "title": a["title"]} for a in found]})
                results.append(types.Part(function_response=types.FunctionResponse(
                    id=call.id, name=call.name,
                    response={"articles": [{"title": a["title"], "text": a["contents"][:MAX_ARTICLE_CHARS]}
                                           for a in found]})))
            conversation.append(types.Content(role="user", parts=results))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 agent.py "your question"')
    agent = Agent(Path(__file__).parent / "wixqa-help-articles.jsonl")
    print(json.dumps(agent.answer(sys.argv[1]), indent=2, ensure_ascii=False))
