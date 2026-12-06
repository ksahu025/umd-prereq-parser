# References

The course requires us to cite every resource, repo and piece of code we use. Add a line here in the same pull request that brings something in. Say what it is, where it came from (a link), which file uses it, and whether you copied it, adapted it or only used it as a library.

## Data

| What | Source | Used in |
| --- | --- | --- |
| UMD course catalog, `Prerequisite:` lines | https://academiccatalog.umd.edu/ | `data/catalog/`, scraped under `docs/scrape_policy.md` |

## Models

| What | Source | Used in |
| --- | --- | --- |
| Qwen2.5-Coder-1.5B-Instruct and 0.5B-Instruct | https://huggingface.co/Qwen | `src/prereq/llm/` |
| Llama-3.2-1B-Instruct (gated, needs a license acceptance on Hugging Face) | https://huggingface.co/meta-llama | `src/prereq/llm/` |

## Libraries

Used as libraries, not copied. Versions are pinned in `pyproject.toml`.

| What | Source | Used in |
| --- | --- | --- |
| SymPy | https://www.sympy.org | `src/prereq/eval/equiv.py` |
| Outlines | https://github.com/dottxt-ai/outlines | `src/prereq/llm/` |
| Lark | https://github.com/lark-parser/lark | `src/prereq/dsl.py` |
| Requests, Beautiful Soup | https://requests.readthedocs.io, https://www.crummy.com/software/BeautifulSoup/ | `src/prereq/data/scrape.py`, `src/prereq/data/extract.py` |
| PEFT, TRL, Transformers, Accelerate, Datasets | https://huggingface.co | `src/prereq/llm/` |

## Code and text copied or adapted

Nothing yet.
