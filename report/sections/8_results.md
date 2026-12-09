## 8 Results

Every number here is on the 200 test sentences, scored once per run (Section 7). Intervals are 95% Wilson intervals over those sentences. Table 3 lists the four systems, and Table 4 splits the same runs by difficulty bucket and by whether the sentence's department appears in training.

**Main result.** The rule parser gets 170 of 200 equivalent to the gold formula (85.0%, interval 79.4 to 89.3). All its outputs are valid, and its answers agree with the gold on 95.5% of random transcripts. Section 9 looks at the 30 it gets wrong. [TBD after the runs: one paragraph on the other three systems in Table 3, saying whether any of them is above 85.0%, whether the intervals separate them from the rule parser and from each other, how many outputs of each were invalid, and how much the grammar changes the invalid count and the equivalence rate on the same adapters.]

**Table 3.** Main results on the test set. Learned systems use the main model at N = 259; rows for the other two models are added after the runs. Equivalent is the headline metric; SD is over seeds 0, 1 and 2.

| System | Model | Train n | Seeds | Valid % | Exact % | Equivalent % (95% CI) | SD over seeds | Agreement % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rule parser | rules_v1 | 0 | 1 | 100.0 | 85.0 | 85.0 (79.4, 89.3) | | 95.5 |
| Few-shot, k = 8 | [TBD] | | | | | | | |
| LoRA | [TBD] | 259 | 3 | | | | | |
| LoRA + grammar | [TBD] | 259 | 3 | | | | | |

**Learning curve.** [TBD after the runs: Figure 2, equivalence against training size for N = 50, 100, 200 and 259, mean over three seeds with the standard deviation, and the rule parser's 85.0% as a flat line. One paragraph on whether the curve is still rising at 259, which is as far as it can go (Section 4).]

**Difficulty and held-out departments.** For the rule parser, equivalence is 86.4% on the 22 easy test sentences, 87.5% on the 104 medium ones and 81.1% on the 74 hard ones. The intervals overlap heavily (the easy interval alone runs from 66.7 to 95.3), so we read this as no clear difference. The same holds for the 120 sentences from seen departments (83.3%, interval 75.7 to 88.9) and the 80 from held-out ones (87.5%, 78.5 to 93.1). The split does not test generalisation for this system. No test sentence comes from the five departments the rules were written on, so both groups are new to it. [TBD after the runs: the same comparison for the learned systems, where seen and held-out do mean different things, and a sentence on whether the held-out gap, if there is one, is larger than the intervals.]

**Table 4.** Equivalence (%) by difficulty bucket and department group. Learned-system columns are added after the runs.

| Group | Value | n | Rule parser (rules_v1) |
| --- | --- | --- | --- |
| bucket | easy | 22 | 86.4 |
| bucket | medium | 104 | 87.5 |
| bucket | hard | 74 | 81.1 |
| heldout | seen | 120 | 83.3 |
| heldout | held out | 80 | 87.5 |
