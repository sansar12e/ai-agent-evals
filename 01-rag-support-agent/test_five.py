"""Why did the agent answer only "5"? Send the exact input from the log again, many times, to two models.

The question, instructions, search and three articles come from version 3, question 44, run 2.
    GEMINI_API_KEY=... python3 test_five.py MODEL SECONDS_BETWEEN_REQUESTS [HOW_MANY]
"""
import json
import sys
import time
from pathlib import Path

import httpx
from google import genai
from google.genai import errors, types

from agent import ACCOUNT_INSTRUCTION, INSTRUCTIONS, MAX_ARTICLE_CHARS, SEARCH_TOOL, TIMEOUT_MS

HERE = Path(__file__).parent
model, pause, count = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 20
output = HERE / "results" / f"test-five-{model}.jsonl"

log = [json.loads(line) for line in (HERE / "results/v3-working.jsonl").open(encoding="utf-8")]
record = next(r for r in log if r["number"] == 44 and r["run"] == 2)
assert record["answer"] == "5" and len(record["searches"]) == 1
search = record["searches"][0]
with (HERE / "wixqa-help-articles.jsonl").open(encoding="utf-8") as f:
    articles = {a["id"]: a for a in map(json.loads, f)}
found = [articles[a["id"]] for a in search["found"]]

conversation = [
    types.Content(role="user", parts=[types.Part(text=record["question"])]),
    # The log has no thought signature, so Google's documented placeholder is used for both models.
    types.Content(role="model", parts=[types.Part(
        function_call=types.FunctionCall(name="search_articles", args={"query": search["query"]}),
        thought_signature=b"skip_thought_signature_validator")]),
    types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
        name="search_articles",
        response={"articles": [{"title": a["title"], "text": a["contents"][:MAX_ARTICLE_CHARS]} for a in found]}))]),
]
config = types.GenerateContentConfig(
    system_instruction=INSTRUCTIONS + ACCOUNT_INSTRUCTION, tools=[SEARCH_TOOL],
    tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="AUTO")))

client = genai.Client(http_options=types.HttpOptions(timeout=TIMEOUT_MS))
done = sum(1 for _ in output.open(encoding="utf-8")) if output.exists() else 0
problems = 0
while done < count:
    started = time.time()
    try:
        response = client.models.generate_content(model=model, contents=conversation, config=config)
    except (errors.APIError, httpx.TransportError) as error:
        problems += 1
        print(model, "problem:", str(error)[:600], flush=True)
        if problems == 3 or getattr(error, "code", None) in (400, 403, 404) or "PerDay" in str(error):
            sys.exit(f"{model}: stopped after {done} answers")
        time.sleep(25)
        continue
    candidate = response.candidates[0] if response.candidates else None
    parts = (candidate.content.parts if candidate and candidate.content else None) or []
    usage = response.usage_metadata
    row = {"model": model, "answer": "".join(p.text for p in parts if p.text and not p.thought).strip(),
           "searched_again": [p.function_call.args for p in parts if p.function_call],
           "stopped_because": candidate.finish_reason.name if candidate and candidate.finish_reason else "NO_RESPONSE",
           "input_tokens": usage.prompt_token_count, "output_tokens": usage.candidates_token_count,
           "thinking_tokens": usage.thoughts_token_count}
    with output.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    done += 1
    time.sleep(max(0, started + pause - time.time()))
print(f"{model}: {done} answers saved")
