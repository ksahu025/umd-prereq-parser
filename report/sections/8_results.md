## 8 Results

Every number here is on the 200 test sentences, scored once per run (Section 7). Intervals are 95% Wilson intervals over those sentences. Table 3 lists the four systems, and Table 4 splits the same runs by difficulty bucket and by whether the sentence's department appears in training. The main model is Qwen2.5-Coder-1.5B. The other two models have one run each at N = 259 (Section 6).

**Main result.** The rule parser (`rules_v1`) gets 170 of 200 equivalent to the gold formula (85.0%, interval 79.4 to 89.3). All its outputs are valid, and its answers agree with the gold on 95.5% of random transcripts. Section 9 looks at the 30 it gets wrong.

**The rule parser after one fix.** Coding those errors turned up one bug, and `rules_v2` fixes it and nothing else (Section 9 has the details). It gets 173 of 200 (86.5%, interval 81.1 to 90.6, agreement 96.0%). The three extra sentences are S0029, S0261 and S0524, and no sentence gets worse. We found the bug by reading test errors, so the baseline we report is `rules_v1`, the version scored first, and `rules_v2` has its own row in Table 3. The 1.5 points are not an estimate of what the fix would do on new text, because the sentences that showed the bug are the ones it helps. The comparison below does not change: no learned system is above either version on average, and at seed 0 (85.5 for both LoRA and the grammar) they are half a point above `rules_v1` and a point below `rules_v2`.

No learned system is above it on average. LoRA on the main model reaches 82.2% (76.1 to 86.7) over three seeds, and LoRA decoded under the grammar 81.5% (75.5 to 86.3). Both intervals contain 85.0 and the gap is about three points on 200 sentences, so we cannot tell either system from the rule parser. We cannot tell them from each other either: they are 0.7 points apart and the seed standard deviations are 2.9 and 3.5. Few-shot prompting is far behind at 56.0% (49.1 to 62.7), and its interval touches none of the other three.

The seeds need care. At N = 259 the three LoRA seeds score 85.5, 80.5 and 80.5, and the three grammar seeds 85.5, 79.5 and 79.5. Seed 0 is half a point above the rule parser in both cases, and seeds 1 and 2 are 4.5 to 5.5 points below it. A report that showed only seed 0 would say the learned systems match the rule parser, so Table 3 shows the mean. Section 9 codes the seed 0 run and the demo (Section 10) loads its adapter, so those two describe the best of the three seeds.

Invalid output separates the systems that decode freely. Of the 200 few-shot outputs, 28 (14.0%) do not parse, and LoRA averages 12 (6.0%; 10, 14 and 12 over the three seeds). The grammar removes all of them by construction, but it does not turn them into right answers. At seed 0, LoRA writes 10 invalid outputs and the grammar gets one of those ten sentences right. Equivalence on the same three adapters moves from 82.2 to 81.5. On transcript agreement the grammar system is highest, at 96.1% against 95.5% for the rule parser and 91.4% for LoRA. Agreement gives a wrong but valid formula partial credit and an invalid one none (Section 7), so it follows the valid rate. We put no interval on it and do not read the 0.6 points over the rule parser as a difference.

**Table 3.** Main results on the test set, N = 259 training sentences. Equivalent is the headline metric. Few-shot uses all 259 sentences as its example pool and shows 8 per prompt. Rows with 3 seeds show the mean over seeds 0, 1 and 2; their interval is a Wilson interval at the mean count rounded to a whole sentence, so it reflects which sentences we drew, and the SD column reflects training variance. Rows with 1 seed are seed 0. The `rules_v2` row is the rule parser after the one post-hoc fix described above.

| System | Model | Train n | Seeds | Valid % | Exact % | Equivalent % (95% CI) | SD over seeds | Agreement % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Rule parser | rules_v1 | 0 | 1 | 100.0 | 85.0 | 85.0 (79.4, 89.3) | | 95.5 |
| Rule parser | rules_v2 | 0 | 1 | 100.0 | 86.5 | 86.5 (81.1, 90.6) | | 96.0 |
| Few-shot, k = 8 | qwen2.5-coder-1.5b | 259 | 1 | 86.0 | 54.5 | 56.0 (49.1, 62.7) | | 77.9 |
| Few-shot, k = 8 | llama-3.2-1b | 259 | 1 | 87.5 | 41.5 | 41.5 (34.9, 48.4) | | 75.5 |
| Few-shot, k = 8 | qwen2.5-0.5b | 259 | 1 | 72.0 | 30.5 | 31.0 (25.0, 37.7) | | 61.7 |
| LoRA | qwen2.5-coder-1.5b | 259 | 3 | 94.0 | 81.8 | 82.2 (76.1, 86.7) | 2.9 | 91.4 |
| LoRA | llama-3.2-1b | 259 | 1 | 93.5 | 73.5 | 74.0 (67.5, 79.6) | | 88.5 |
| LoRA | qwen2.5-0.5b | 259 | 1 | 91.0 | 71.5 | 71.5 (64.9, 77.3) | | 86.2 |
| LoRA + grammar | qwen2.5-coder-1.5b | 259 | 3 | 100.0 | 80.8 | 81.5 (75.5, 86.3) | 3.5 | 96.1 |
| LoRA + grammar | llama-3.2-1b | 259 | 1 | 100.0 | 35.5 | 36.0 (29.7, 42.9) | | 85.4 |
| LoRA + grammar | qwen2.5-0.5b | 259 | 1 | 100.0 | 72.0 | 72.0 (65.4, 77.8) | | 92.2 |

**Other models.** Each has one run, so we have no seed spread for them. LoRA gets 74.0% (67.5 to 79.6) on Llama-3.2-1B and 71.5% (64.9 to 77.3) on Qwen2.5-0.5B, below the main model's 82.2. The intervals overlap, but all three seeds of the main model (80.5 to 85.5) are above both single runs. Few-shot gives the same order: 56.0, 41.5 and 31.0. The grammar moves Qwen2.5-0.5B by half a point (71.5 to 72.0) and Llama-3.2-1B by 38 (74.0 to 36.0). Every Llama output parses under the grammar, but 31 sentences that never mention concurrent enrollment get a CONC flag, and the test set has 114 CONC flags against 52 in the gold. The same adapter decoded freely writes 43, none of them on those sentences. We did not find the cause and report the number as measured.

**Learning curve.** Figure 2 plots equivalence against training size for the main model, with `rules_v1`, the rule parser scored first, as the dashed line at 85.0%. LoRA climbs from 51.3% at N = 50 to 63.7 at 100, 77.0 at 200 and 82.2 at 259. The grammar stays within 2.5 points of it at every size (50.5, 61.3, 76.2, 81.5). Few-shot gains less: 42.7, 49.3, 50.7 and 56.0, the last a single run.

![Figure 2](../figs/learning_curve.png)

**Figure 2.** Equivalence to the gold formula against training sentences, on the 200 test sentences. Points with bars are means over three seeds with one standard deviation; points without bars are one run (seed 0). The two smaller models have a single run each at N = 259. The dashed line is `rules_v1`. We left `rules_v2` (86.5%) out because two dashed lines 1.5 points apart cannot be told apart; it is in Table 3.

The LoRA curve is still rising at 259, but more slowly. The 100 sentences from N = 100 to 200 add 13.3 points and the last 59 add 5.2. That 5.2 is smaller than the seed standard deviation at N = 200 (6.3; the three seeds score 77.5, 70.5 and 83.0), so we do not call the curve flat. We have no sentences past 259 (Section 4). We cannot say where it stops or whether it reaches 85.0, and we do not extrapolate from four points.

**Difficulty and held-out departments.** For `rules_v1`, equivalence is 86.4% on the 22 easy test sentences, 87.5% on the 104 medium ones and 81.1% on the 74 hard ones. The intervals overlap heavily (the easy interval alone runs from 66.7 to 95.3), so we read this as no clear difference. The same holds for the 120 sentences from seen departments (83.3%, interval 75.7 to 88.9) and the 80 from held-out ones (87.5%, 78.5 to 93.1). The split does not test generalisation for this system. No test sentence comes from the five departments the rules were written on, so both groups are new to it.

For the learned systems the split does mean something, because CHEM, BIOE, ENAE and ECON are absent from the training sentences. LoRA on the main model shows no gap: 82.8% on the seen sentences (74.7 to 88.3) and 81.2% on the held-out ones (71.3 to 88.3). Under the grammar the gap is 8.8 points (85.0 against 76.2), but the intervals (77.5 to 90.3 and 65.9 to 84.2) overlap, and with 80 held-out sentences we do not call it a gap. Few-shot shows none (56.7 and 55.0). For LoRA, a model that never saw those four departments does about as well on them as on the others, which is what we would expect if it learns the phrasing of the text and not the departments. We did not test that further.

The buckets do not order the learned systems the way their names suggest. LoRA gets 69.7% on the 22 easy sentences and 86.2% on the 104 medium ones. The easy interval runs from 47.3 to 83.6, and one sentence is worth 4.5 points in a single run, so we do not read the dip as real. On the 74 hard sentences LoRA (80.2%), the grammar (78.4%) and the rule parser (81.1%) are not apart.

**Table 4.** Equivalence (%) by difficulty bucket and department group, for `rules_v1` and the main model at N = 259. LoRA and LoRA + grammar are means over three seeds. The other two models are in `experiments/results/table4_groups.md`, written by `make eval`, which also has a `rules_v2` column.

| Group | Value | n | Rule parser | Few-shot | LoRA | LoRA + grammar |
| --- | --- | --- | --- | --- | --- | --- |
| bucket | easy | 22 | 86.4 | 59.1 | 69.7 | 75.8 |
| bucket | medium | 104 | 87.5 | 57.7 | 86.2 | 84.9 |
| bucket | hard | 74 | 81.1 | 52.7 | 80.2 | 78.4 |
| heldout | seen | 120 | 83.3 | 56.7 | 82.8 | 85.0 |
| heldout | held out | 80 | 87.5 | 55.0 | 81.2 | 76.2 |
