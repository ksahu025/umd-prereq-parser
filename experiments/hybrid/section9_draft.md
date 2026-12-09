**Combining the rule parser and LoRA.** The two systems fail on different sentences. At seed 0 they get the same 151 test sentences right and the same 10 wrong. Only the rule parser is right on 19, and only LoRA on 20. So we tried a router that sends each sentence to one system using only signals available without gold, chosen on dev and then scored once on test (`prereq.eval.hybrid`, Table 6). The best dev router uses agreement across LoRA's three seeds as a confidence check. When the three N = 259 adapters give equivalent formulas, it keeps LoRA's answer, and otherwise it falls back to the rule parser. On dev it scores 88.7% against the rule parser's 86.3%. On test it scores 89.0% (95% interval 83.9 to 92.6) against 85.0%, and the grammar version scores 89.5%. Choosing per sentence with gold, which no real system can do, would give 93.7%, the mean over seeds.

The gain is small and we do not report it as a result. On test the router fixes 11 of the rule parser's errors and introduces 3 new ones (exact McNemar p = 0.057, and 0.022 for the grammar version), and on dev it fixes 3 and introduces 1. It also needs three adapters per sentence. Simpler routers did not help. Switching to LoRA when the rule output contains OTHER(MISC) gave 86.7% on test, and routing on sentence length or "one of" phrasing did no better than the rule parser alone. The more useful finding is agreement. The rule parser and LoRA give equivalent formulas on 72 to 76% of test sentences, depending on the seed, and 99.5% of those are right (all 151 at seed 0). On dev the figures are 76 to 78% and 97.8%. A catalog tool could accept those sentences automatically and send the remaining quarter to a person, and almost all of both systems' errors would be in that quarter. One caveat applies to both results. Some gold labels were drafted with the rule output in view (Section 3), which may favour the rule parser and make agreement look more reliable than it is.

**Table 6.** Rule parser + LoRA routing (main model, N = 259; logical equivalence, mean of three seeds). The router was chosen on dev. Oracle = the better of the two systems per sentence.

| System | Dev (80) | Test (200) | Test sentences sent to LoRA |
| --- | --- | --- | --- |
| Rule parser (`rules_v1`) | 86.3 | 85.0 | 0% |
| LoRA | 82.1 | 82.2 | 100% |
| LoRA if rule output has OTHER(MISC), else rules | 86.2 | 86.7 | 28% |
| LoRA if its 3 seeds agree, else rules | 88.7 | 89.0 | 76% |
| Same, LoRA + grammar | 87.5 | 89.5 | 76% |
| Oracle (needs gold) | 92.9 | 93.7 | n/a |
