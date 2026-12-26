# Testing an AI judge against my own marks

This is the code and data behind my post [My AI judge caught every wrong answer, and some right ones too](https://lydiazhigmitova.substack.com/p/my-ai-judge-caught-every-wrong-answer).

In [the first test](../01-rag-support-agent), I marked 408 answers from a support agent by hand. Here I checked which of the wrong ones simple code can catch, and which an AI judge can catch.

The judge gets the question, the rule for a correct answer and the agent's answer. It never sees my mark.

## Results

| AI judge | First 36 questions | Final test, run 1 | Final test, run 2 | Final test, run 3 |
|---|---|---|---|---|
| Wrong answers caught | 55 of 57 | 17 of 17 | 17 of 17 | 17 of 17 |
| Good answers rejected | 3 of 267 | 9 of 64 | 7 of 64 | 8 of 64 |

- **The judge missed my target.** In the final test, it had to catch at least 15 of the 17 wrong answers and reject no more than 6 of the 64 good ones. I set both limits before it marked anything.
- **Most rejections came from unclear rules.** I read the nine good answers rejected in run 1. Six had an unclear rule. In the other three, I kept my mark.
- **Code caught 3 of the 74 wrong answers** and rejected none of the 331 good ones. It looks for very short answers and invented links.
- The final test used 14 questions the judge had never been tried on, with the same instructions.
- I marked three answers "Unsure". They count as neither good nor wrong.

## Check the numbers

This needs no API key:

```
pip install -r requirements.txt
python3 compare_judge.py v1 run-1      # the first 36 questions
python3 compare_judge.py v1 final-1    # the final test: also final-2 and final-3
```

The script also lists every disagreement in a spreadsheet. It never replaces a spreadsheet that already exists.

The code checks need the help articles:

```
python3 ../01-rag-support-agent/download_data.py
python3 code_checks.py ../01-rag-support-agent/wixqa-help-articles.jsonl
```

## Run the judge yourself

You need a [Gemini API key](https://aistudio.google.com/apikey). The second command sends requests that may cost money.

```
python3 run_judge.py v1 my-test --only v1-24-1 v1-49-1 --show    # see what the judge would get, send nothing
export GEMINI_API_KEY=...
python3 run_judge.py v1 my-test --only v1-24-1 v1-49-1           # mark two answers
```

Use a new name, such as `my-test`, for each run. The judge can mark the same answer differently each time, so your numbers may not match mine exactly.

## See the marks in Langfuse

This is optional. It needs a [Langfuse](https://langfuse.com) project and its keys in `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`.

```
python3 load_answers.py    # the 408 answers and my marks
python3 load_judge.py      # the judge's marks and reasons
```

To find the good answers the judge rejected in run 1, search for `scores.human_mark:Pass scores.judge_v1_final_1:Fail`.

## Files

| File | What it is |
|---|---|
| `judge-instructions-v1.txt` | The judge's instructions, the same in every run |
| `run_judge.py` | Sends answers to the judge and saves its marks |
| `compare_judge.py` | Compares the judge's marks with mine |
| `code_checks.py` | Looks for very short answers and invented links |
| `load_answers.py`, `load_judge.py` | Load the answers and marks into Langfuse |
| `results/judge-v1-*.jsonl` | The judge's marks and reasons. `trial` is a first try with five answers |
| `results/*-disagreements.xlsx` | Where the judge and I disagreed, and who I thought was right |
| `results/code-checks.csv` | The result of the code checks for every answer |

## Limits

- The final test is small: 14 questions and 17 wrong answers, all from the first version of the agent. The rejected good answers came from only four questions.
- I was the only person marking, and I decided who was right when the judge and I disagreed.
- I already knew about the three mistakes the code caught when I chose the checks, so I can't say how many new ones they would find.
- The judge sees only the rule. It can miss a wrong detail that the rule doesn't mention.
- I tested one judge. It and the agent are both Google models, so they may share blind spots.

## How it was made

The judge is Gemini 3.8 Flash, and the agent uses Gemini 3.5 Flash-Lite. AI tools wrote the code and helped with the judge's instructions and the review of the disagreements. I marked the answers and made the final decisions.

Most of the questions come from [WixQA](https://huggingface.co/datasets/Wix/WixQA) by Wix (MIT license). See [SOURCES.md](SOURCES.md).
