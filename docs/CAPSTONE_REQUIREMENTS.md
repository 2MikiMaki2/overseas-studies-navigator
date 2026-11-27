# Capstone requirements (condensed from the course brief)

Reference only; don't edit. The full brief is in the instructor's materials. Graded in a live one-on-one interview; the memo supports it.

## The product must
1. Work end to end: meaningful input → useful AI work → inspectable result. One core journey must work live, possibly with an input the interviewer chooses.
2. Use at least two meaningful AI capabilities (ours: grounded retrieval + orchestrated verification loop). Evaluation and observability are mandatory and don't count toward the two.
3. Be more than a chatbot wrapper; a themed prompt and polished chat screen aren't enough.
4. Be explainable: how input moves through instructions, context, tools, models, checks and output.
5. Use only free tools. No credentials or personal data in shared materials.

## The investigation
1. **Evals:** save the initial working version first (e.g., a tagged commit). Run ≥8 distinct cases on it: normal, edge, and ≥2 intentional failure probes. Define success before scoring. Record input, expected behavior, actual outcome, pass/fail (or rubric score), and evidence. A perfect score suggests the tests were too easy.
2. **One run, investigated:** reconstruct a meaningful failed or surprising run (instructions and context given to the model, retrieved passages, tool calls, state, intermediate steps, checks, retries, final output). Go beyond "it hallucinated": say whether the cause was the prompt, the available context, tools and verification (harness), or retry/stop behavior (loop).
3. **Two experiments:** each with observation, hypothesis, exact change, retest of relevant baseline cases with the same scoring (include an earlier passing case for regressions), result with before/after evidence, and a keep/revise/revert decision. Failed experiments still count when honestly analyzed. A single comparison table is fine.
4. **What you learned:** what's reliable vs fragile, what the run inspection revealed, which changes helped or regressed, which safeguard matters most.

## Product reflection
Desirability (observed value vs remaining assumptions), feasibility (what was harder than expected), viability (what costs money at scale; pricing/sustainability to investigate), and one meaningful outcome metric.

## Engineering memo (one PDF)
1. **The product:** user, problem, one working journey, system diagram, two capabilities, working links (repo/app), setup instructions, known limitations.
2. **The engineering investigation:** baseline and failure probes; what happened inside (annotated trace); experiments and outcomes.
3. **The product reflection.**
4. **Next steps:** the single most important improvement, why, and how to test it.
Every important claim needs real evidence (screenshots, traces, test tables, commits, AI working conversations). Never write a fictional testing story after the fact. If the project pivots, describe the original plan and why it changed.

## Interview rubric (100)
User problem & value 5 · Live demo 15 · Two capabilities 10 · System design & judgment 10 · Baseline testing & evaluation 15 · Failure probes & safeguards 10 · Run reconstruction & diagnosis 10 · Experiments & iteration 20 · Product metrics 5.
