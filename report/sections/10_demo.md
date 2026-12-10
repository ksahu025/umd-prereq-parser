## 10 Demo

`app/demo.py` is a Streamlit app for the question a student actually asks: can I take this course? The student picks a course, sees its catalog sentence and our formula for it, and marks the courses they have taken, with grades, plus any permission, class standing or exam condition the formula uses. The app says whether they are eligible and, if not, names each blocking clause in plain English, such as "You need a C- or better in CMSC351. You have a D." Each part of the formula, and each of its course codes in the sentence, is marked met, missing, one option among several, or not needed, by an icon as well as a colour (Figure 3).

The verdict and the blocking clauses come from the same executor that scores transcript agreement (Section 7). The app only builds the transcript and runs the executor on each subtree to colour the tree. Formulas come from `gold_v1.jsonl` or from a system's predictions file, so the app runs offline with no model loaded and no API calls. It does not parse new sentences live, and it is not an official eligibility check. A hosted copy of the same code runs at https://umd-prereq-parser-pfmtdpwbmnutuftrsdurfv.streamlit.app/?src=model, and it opens with formulas from the model's saved predictions.

![Figure 3](../figs/demo.png)

**Figure 3.** The demo for CMSC132 with only MATH140 taken. The first clause needs CMSC131, the Java AP exam or the placement exam, so the verdict names that clause and its three routes are marked as options.
