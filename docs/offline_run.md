# Offline run

Owner: Madhur. The course says no API calls, so before we submit we run the whole pipeline once with the network off and write down what happened. Do it on a fresh clone, by Tuesday, Dec 8, with the final code and the final adapter. Dhruv's machine is the best choice if it has the GPU, since the models are the part most likely to try to reach the internet.

## Before going offline

Everything that needs the network happens first.

1. Fresh clone of `main` into a new folder, then `uv venv --python 3.12`, activate it, and `uv pip install -e ".[dev,llm]"`.
2. Download the models and the best adapter into the folders the configs point at. Check the adapter folder is the one from the Drive `adapters/` folder, not a path on someone's laptop.
3. Run `make smoke` once online, so any first-run download or cache fill happens now.

## Going offline

1. Turn Wi-Fi off, or unplug the cable. Do not rely on a firewall rule.
2. Check it. `ping -c 1 1.1.1.1` and `curl -sI https://huggingface.co` must both fail. Paste the output below.
3. In the same shell, set `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and `WANDB_MODE=offline`, so a library that tries to phone home fails loudly instead of quietly retrying.

## What to run

| Step | Command | Pass if |
| --- | --- | --- |
| 1 | `make smoke` | Ends with the score table and no error. |
| 2 | Rule parser on 20 test sentences | A predictions file is written. |
| 3 | Few-shot on 20 test sentences | A predictions file is written. |
| 4 | LoRA adapter, free generation, on 20 test sentences | A predictions file is written. |
| 5 | LoRA adapter with the grammar on 20 test sentences | A predictions file is written, and every line parses. |
| 6 | `python -m prereq.eval.score` on each file with `--transcripts 500` | A table prints. |
| 7 | `streamlit run app/demo.py`, then open three courses and mark a few as taken | The demo shows each course's sentence and formula and names the clause that blocks the transcript. It reads saved formulas and does not parse new sentences. |

If a step fails, do not fix it and rerun silently. Write what failed, what the error said and what you changed, then rerun the whole table.

## Log

Fill in during the run.

| Field | Value |
| --- | --- |
| Date and time | |
| Who ran it | |
| Machine, OS, Python version | |
| Commit hash of `main` | |
| How the network was turned off | |
| Output of `ping -c 1 1.1.1.1` | |
| Output of `curl -sI https://huggingface.co` | |
| Step 1 result | |
| Step 2 result | |
| Step 3 result | |
| Step 4 result | |
| Step 5 result | |
| Step 6 result | |
| Step 7 result | |
| Anything that tried to reach the network | |
| Changes made after a failure | |
| Time for the whole run | |
