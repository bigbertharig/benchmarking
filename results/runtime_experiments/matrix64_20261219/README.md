# Eight-model qualification campaign, December 19

The rig runs the frozen review64_20261219 adapters in separate working
directories under `/data/bench-staging/matrix64-1219`. The 3090 Ti runs
Qwen4, Qwen3.8 27B, Inkling, Gemma 31B and Gemma 26B. Gemma 12B uses
GPU 3 (1070) and GPUs 4 and 5 (1060). Flash Next and Ornith already have
full Harness results. Inspect primary.log and secondary.log for progress.

finish.py waits for the secondary lane, then runs campaigns/cohort_quality.json
with a verified portable package on GPUs 1,3,4,5,6. The public follow-ups
are GSM8K, DROP and MMLU-Pro for Qwen3.8, and MMLU-Pro for Ornith. After
both lanes, it attempts missing fixed speed and two-slot capacity checks
on GPU 0. See finish.log, hardware/ and the campaign history directory
`cohort_quality/matrix-quality-1219`. Rejected fits, unsupported runtime
endpoints and failed cleanup remain unqualified. No timed review enters
the throughput table. The runners stage evidence for review.

Qwen4 historical recovery uses recover_qwen4.py with the shared benchmark
log root as argument. It reads the completed December 4 campaign, rescoring
five reasoning tasks with the repository extractor and both EvalPlus tasks
with base and plus required. The December 15 Inkling and K2 ledger uses
import_quality.py. K2 remains archived. Neither recovery runs model code.

## Reviewed 64K receipts

Qwen4 on GPU 0 returned 23 accepted finals. It answered 21/24 correctly,
found the required evidence on 17 and earned 15/24 with complete citations.
No output cutoffs were observed. Load and cleanup passed. The earlier
expanded-retrieval trial remains a separate comparison.

## Qwen4 retrieval comparison

The [paired audit](retrieval.json) checks the question text and IDs for
each of the 24 claims. Both runs reserved 64K. The older search allowed
19,200 characters per claim round for up to five rounds. The current
Harness allows 19,200 per round and 49,152 total, with a separate final
answer and one repair. Tool behavior, prompting and grading also differ.

| Outcome | Older wide search | Current Harness |
|---|---:|---:|
| Sum of distinct lines seen per question | 3,575 | 2,872 |
| All required evidence found | 22 | 17 |
| Correct verdict | 24 | 21 |
| Correct with required citations | 20 | 15 |

Six questions lost credit and S05 gained it. G02, G07, G08 and G09 had
correct verdicts but missed required evidence. Each stopped after one or
two tool batches with unused budget. S07 found the evidence and reached
the wrong conclusion. S12 still had invalid line references after repair.
The local check validates visible citations. It cannot tell if the model
missed another required source. No output cutoff occurred.

For the next controlled test, keep this benchmark frozen. Compare the
current stop rule against one additional independent search before an
early final. Hold the model, placement, scorer, budget and questions fixed.
Track the changes in evidence found, correct answers, grounded answers,
repair failures and cost. Use all 24 questions for the score and report
losses as well as gains. Never expose the answer key to the model.
