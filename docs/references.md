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
| Outlines | https://github.com/dottxt-ai/outlines | `src/prereq/llm/constrained.py` |
| llguidance (Outlines' grammar backend) | https://github.com/guidance-ai/llguidance | `src/prereq/llm/constrained.py` |
| PyYAML | https://pyyaml.org | `src/prereq/llm/config.py` |
| Lark | https://github.com/lark-parser/lark | `src/prereq/dsl.py` |
| Streamlit | https://streamlit.io | `app/demo.py` |
| Requests, Beautiful Soup | https://requests.readthedocs.io, https://www.crummy.com/software/BeautifulSoup/ | `src/prereq/data/scrape.py`, `src/prereq/data/extract.py` |
| PEFT, TRL, Transformers, Accelerate, Datasets | https://huggingface.co | `src/prereq/llm/` |

## Papers

| What | Source | Cited in |
| --- | --- | --- |
| Hu et al., 2022. LoRA: Low-Rank Adaptation of Large Language Models. ICLR | https://arxiv.org/abs/2106.09685 | Section 6 |
| Hui et al., 2024. Qwen2.5-Coder Technical Report | https://arxiv.org/abs/2409.12186 | Section 6 |
| Qwen Team, 2024. Qwen2.5 Technical Report | https://arxiv.org/abs/2412.15115 | Section 6 |
| Grattafiori et al., 2024. The Llama 3 Herd of Models | https://arxiv.org/abs/2407.21783 | Section 6 |
| Willard and Louf, 2023. Efficient Guided Generation for Large Language Models | https://arxiv.org/abs/2307.09702 | Section 6 |
| Meurer et al., 2017. SymPy: symbolic computing in Python. PeerJ Computer Science 3:e103 | https://doi.org/10.7717/peerj-cs.103 | Section 7 |
| Wilson, 1927. Probable inference, the law of succession, and statistical inference. Journal of the American Statistical Association 22(158):209-212 | https://doi.org/10.1080/01621459.1927.10502953 | Section 7 |
| Brown, Cai and DasGupta, 2001. Interval estimation for a binomial proportion. Statistical Science 16(2):101-133 | https://doi.org/10.1214/ss/1009213286 | Section 7 |

## Code and text copied or adapted

Nothing yet.
