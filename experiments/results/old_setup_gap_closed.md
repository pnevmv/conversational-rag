# Normalized score (gap closed), test split, old generator setup (current turn only)

No-docs and oracle are the runs of the final evaluation, which gave the generator the current user turn only (no dialogue history, no abstention decision from G0). The other systems are the old-setup answers of the same evaluation, so all rows below share one setup. Not comparable with the G2 + abstain(G0) runs of P, E and V1 (`experiments/results/test/step7/`).

gap closed = (system - no-docs) / (oracle - no-docs). 95% interval: paired bootstrap over questions, 10,000 resamples, seed 42, one resample for all systems.
Token F1 on 4334 questions (4093 answerable; one question is left out because the content filter blocked the no-docs answer). Judge (gpt-6-luna, correct 1 / partial 0.5 / incorrect 0) on 4333 questions (4092 answerable); two questions are left out there: the blocked no-docs answer and one question whose judge call the content filter blocked for oracle, passages, E and E-random. All six systems were judged.

## All questions

| System | F1 | Judge | Gap closed F1 [95% CI] | Gap closed judge [95% CI] |
| :--- | :---: | :---: | :---: | :---: |
| No docs (LLM only) | 15.1 | 26.2 | - | - |
| Oracle (gold sections) | 34.2 | 82.1 | - | - |
| Passages (Step 4 best) | 26.9 | 65.0 | 61.9 [59.4, 64.4] | 69.5 [67.5, 71.4] |
| Graph facts only (B) | 23.8 | 47.6 | 45.7 [43.0, 48.5] | 38.3 [36.4, 40.3] |
| E: passages + graph facts | 27.5 | 66.0 | 65.2 [62.7, 67.8] | 71.3 [69.4, 73.2] |
| E-random (control) | 27.3 | 64.1 | 64.0 [61.5, 66.7] | 67.9 [65.9, 69.9] |

Paired differences of gap closed (points):

| Difference | F1 [95% CI] | Judge [95% CI] |
| :--- | :---: | :---: |
| E - passages | 3.3 [1.1, 5.6] | 1.9 [0.3, 3.4] |
| E - E-random | 1.2 [-1.1, 3.4] | 3.4 [1.8, 5.0] |

## Answerable questions only

| System | F1 | Judge | Gap closed F1 [95% CI] | Gap closed judge [95% CI] |
| :--- | :---: | :---: | :---: | :---: |
| No docs (LLM only) | 15.0 | 26.9 | - | - |
| Oracle (gold sections) | 35.1 | 85.8 | - | - |
| Passages (Step 4 best) | 27.1 | 67.5 | 60.4 [58.3, 62.3] | 69.0 [67.1, 70.9] |
| Graph facts only (B) | 23.3 | 48.5 | 41.3 [39.1, 43.4] | 36.7 [34.8, 38.6] |
| E: passages + graph facts | 28.0 | 68.8 | 64.6 [62.6, 66.6] | 71.2 [69.3, 73.0] |
| E-random (control) | 27.1 | 66.2 | 60.3 [58.2, 62.3] | 66.7 [64.8, 68.6] |

Paired differences of gap closed (points):

| Difference | F1 [95% CI] | Judge [95% CI] |
| :--- | :---: | :---: |
| E - passages | 4.2 [2.7, 5.8] | 2.2 [0.7, 3.7] |
| E - E-random | 4.3 [2.7, 5.8] | 4.5 [3.0, 6.0] |
