# Testing a RAG support agent on 50 questions

This is the code and data behind my post [The same AI agent scored 80% on one set of questions and 55% on another](https://lydiazhigmitova.substack.com/p/the-same-ai-agent-scored-80-on-one).

A small agent answers questions about Wix, the website builder. It searches 6,221 help articles, reads the top three results of each search and writes an answer. I ran every question three times and marked every answer by hand.

## Results

| Correct answers | First 36 questions | 14 more questions | All 50 |
|---|---|---|---|
| Version 1: BM25 keyword search | 86 of 108 (80%) | 23 of 42 (55%) | 109 of 150 (73%) |
| Version 2: vector search | 88 of 108 (81%) | not run | |
| Version 3: vector search and one added instruction | 93 of 108 (86%) | 41 of 42 (98%) | 134 of 150 (89%) |

- In 29 of version 1's 39 wrong answers, the search had missed an article the Wix expert used.
- The 14 questions were set aside before the first test and used only to compare versions 1 and 3. While marking them, I couldn't see which version wrote each answer.
- "Unsure" marks (3 in the second set) count as not correct.

## Check the numbers

This needs no API key:

```
pip install -r requirements.txt
python3 count_results.py
```

## Run it yourself

You need a [Gemini API key](https://aistudio.google.com/apikey). Steps 2 and 3 send requests that may cost money.

```
python3 download_data.py                                  # 1. get the WixQA files
export GEMINI_API_KEY=...
python3 build_vectors.py                                  # 2. make a vector for each article
python3 agent.py "How can I restore deleted products?"    # 3. ask version 1 a question
```

`run_test.py` runs a whole set. It skips answers that are already saved, so move the files out of `results/` first if you want new ones. A model can answer differently each time, so your scores won't match mine exactly.

## Files

| File | What it is |
|---|---|
| `test-sheet.xlsx` | The 50 questions, the scoring rules and every rule change |
| `held-out.json` | Which questions were set aside, and how they were chosen |
| `results/*-marking.xlsx` | The answers with my marks and reasons |
| `results/*.jsonl` | Logs: each search, the articles it found and the answer |
| `agent.py` | The agent and its instructions |
| `hybrid_search.py`, `build_vectors.py` | Vector search and hybrid search |
| `compare_search.py` | Compares keyword, vector and hybrid search |
| `make_blind_sheet.py` | Mixes the versions' answers and hides which is which |
| `test_five.py` | Sends the input behind the strange answer "5" again |

## Limits

- Fifty questions is a small test, and I was the only person marking.
- I changed three scoring rules after reading answers from the first set, and none after that.
- Version 3 has two changes, so the second set can't show how much each one helped.
- The replay of the "5" stopped early, after 4 answers from the same model and 9 from a larger one. None of them was "5", and the cause is still unknown.

## How it was made

The agent uses Gemini 3.5 Flash-Lite. AI tools wrote the code and drafted the scoring rules. I wrote the 10 extra questions, reviewed the rules and marked the answers.

The other 40 questions come from [WixQA](https://huggingface.co/datasets/Wix/WixQA) by Wix (MIT license). See [SOURCES.md](SOURCES.md).
