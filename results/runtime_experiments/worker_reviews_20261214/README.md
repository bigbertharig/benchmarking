# Single worker, adaptive routing and independent review

Eight hand-scored implementation claims used pinned Orchestration and
Security Analyzer functions. Four were true. We specified the expected
verdict and accepted source lines before inference. Models received only
the claim, numbered source excerpt and response instructions. Strict
credit requires both the verdict and the decisive line. In the scope
case the rubric allowed the matching directory list or its return.
No target code was executed. These are narrow source-reading tasks with
preselected context. They do not measure autonomous search or editing.

## Results

| Queue | Median batch seconds | Correct model verdicts | Correct with citation | Qwen4 jobs |
|---|---:|---:|---:|---:|
| 27B alone | 10.841 | 28/32 | 28/32 | 0 |
| Adaptive | 8.666 | 28/32 | 27/32 | 8 |
| Static state check then 27B | 9.810 | 28/28 | 28/28 | 0 |
| Static state check then adaptive | 8.727 | 28/28 | 27/28 | 7 |

Each filtered batch also resolved one claim correctly in code. Including
that fact gives 32/32 and 31/32 strict scores. Timings exclude packet
preparation, the static check, grading and supervisor retries. The
filtered comparison saved 11.0% of the median batch duration with a
citation error. The unfiltered comparison saved 20.1%. These are four
rotations of eight claims with warm endpoints. Both models stayed loaded
even for the 27B-only queue. No conclusion about unloading the second
model, increasing slots on the first, or running three models follows.

The initial independent pass took 34.60 s for sixteen calls. Both
models got 7/8 verdicts right. With citations the 27B scored 7/8 and
Qwen4 scored 6/8. Qwen4 cited the filename branch for docs/tests/sample.py
instead of the directory branch. Both return the same value. Neither
model corrected a missed verdict from the other.

Both said the constructor assigned validated status while citing the
line assigning candidate. This repeated on all ten yes/no attempts
across the initial pass and unfiltered queues. All six requests for
literal extraction (three paraphrases per model) got the value and
line right. They repeat one example. A narrow AST check can answer
this particular question without a model. No votes promote findings.

## Method and replay

The Qwen 27B and Qwen4 35B A3B endpoints each had one 65,536-token slot.
The scheduler calibrated median service time per worker on the same
eight claims during independent review. It starts the queue head on
27B and sends a tail job to Qwen4 when the estimated remaining 27B
queue exceeds that job's predicted cost there. Each completion adjusts
that worker's cost estimate within the batch. The order rotates by two
positions. Policy order is counterbalanced. The filtered run reused the
original calibration and removed the constructor question before routing.
This measures warm dispatch on known tasks. Test unseen inputs and
actual correction costs before considering a production policy.

Run `python3 -B verify.py` here to rescore the archived responses offline.
Only digests, labels, scripts and compact model outputs are retained.
For a live rerun use an empty working directory with these Python files,
the adjacent mixed_workers_20261213/eta.py helper and Harness
tools/subagent_contract.py. Keep the raw packets local. Use authorized
idle benchmark endpoints on loopback ports 11434 and 11435 in that order.
Use Python 3.10+ and include both analyzer src directories on PYTHONPATH.
The source commits in prepare.py must be available locally. The
comparison and fact helpers were tested at GitHub Analyzer ebe2852 and
Security Analyzer 6b1fb4d. Copy manifest.json for the final source check.

```sh
python3 -B prepare.py "$ORCHESTRATION" "$SECURITY_ANALYZER"
python3 -B workers.py
python3 -B extract.py
python3 -B -c 'import filtered,json;print(json.dumps(filtered.decide(json.load(open("cases.json")))))' > fact.json
python3 -B filtered.py
python3 -B verify.py --sources
```

The source check binds citations to the supplied chunks and reports
differences using the GitHub Analyzer helper. It separately checks
the frozen human rubric. Generated prompts, repository text and
site-specific management steps are excluded from this archive.
