# Three Q4 candidates through Phase 8

On December 14, 2026 the controller used the
[onboarding playbook](../../../NEW_MODEL_INTEGRATION.md) with llama.cpp
b12977. Each link below contains the publisher, pinned revision, original
benchmark evidence, quant and digest. The matching JSON in this directory
contains the local measurements. Run `python3 -B verify.py` here to check
consistency and recalculate the recall and syntax counts offline.
This check uses the recorded measurements. Reproducing the performance
requires the exact weights and hardware.

## Scope

Weights went to the shared archive first, as requested. We verified the
publisher SHA-256 on both archive and local NVMe. The public research
review preceded transfer, but we ran the formal Phase R validator after
the Inkling transfer started and before any file entered service. Profiles
are testing candidates. No Phase 9A suites, 9B capacity sweep or 9C
placement research were run. Splits here establish basic load bounds.

GPU 0 was a 24 GiB RTX 3090 Ti, GPU 2 an 8 GiB GTX 1070 and GPUs 1, 3,
4 and 5 were 6 GiB GTX 1060 cards. The compact and ceiling groups are
measured examples. No trained maximum is established when the GGUF
advertises more than the highest successful trial. The smoke runs used
one 16,384-token slot and the registered worker prompt. The Q4 variants
differ across publishers. The short sustained decode rate is separate
from the end-to-end time to process a long prompt.

The onboarding smoke includes six pipeline tasks, the first 50 HumanEval
problems and ten examples per reasoning task or subtask. A successful
suite exit means a score was recorded. Scores, sample counts and unreadable
responses remain separate. BBH and MMLU-Pro cover 270 and 140 examples.
These smoke results are too small to settle production routing.

Phase 8 used the managed capacity runner separately at fractions 0.1 and
0.9, with EOS allowed, a concise instruction and 1,024 output tokens.
Only a code in the final response counts. The measured prompt length
varies with tokenization. Each trial is a single retrieval check.

## Inkling 2 Mini

[Research and source](../../../research/candidates/inkling-2-mini.json).
Use the mainline loop layout, with the publisher's .gguf_file suffix
renamed to .gguf. The original planner incorrectly treated packed NVFP4
as FP32. It now counts 24 physical layers and 48 cache visits. After the
minimum load calibrated overhead, the measured maximum rose from the first
estimate of 280,576 to 349,440. The bounds report now uses the actual load.
The original smoke launch could not write its ledger and was stopped.
The replacement run used a scoped writable result mount.

- All three litmus checks passed. The short decode measured 88.95 tokens/s.
- HumanEval base and plus passed 21 and 20 of 50. Half of the code outputs
  were empty. DROP had eight unreadable answers in ten. Strict JSON
  schema scored 6/13, despite passing a simple JSON litmus.
- The optional Phase 7 replay used five HumanEval prompts, temperature
  zero and the same 768-token cap. With the default template effort one
  response parsed and defined the requested function. With reasoning_effort
  set to none, four did. No replayed code was executed or graded. The
  original scores stand. Prefer testing a larger output allowance and
  explicit template controls before judging coding ability.
- GPU 0 recalled the code at 34,164 and 317,167 input tokens. First-token
  latency was 36.4 and 781.2 seconds respectively.

## K2 Horizon MoVA 36B

[Research and source](../../../research/candidates/k2-horizon-mova-36b-a4b.json).
The three litmus checks passed and short decode reached 111.33 tokens/s.
HumanEval base and plus both passed 47/50, with zero empty code answers.
Strict JSON schema scored 12/13. The lane did not flag an optional settings
experiment. We retained 23 unreadable MMLU-Pro answers out of 140. A raw
IFM closing delimiter appeared in one litmus answer. The depth scorer
now separates these delimiters from final text.

- GPU 0 loaded 23,040 tokens and recalled at 1,998 and 20,179 prompt tokens.
- GPUs 0 and 2 loaded 83,456 tokens and recalled at 7,938 and 74,090 prompt
  tokens. The deeper prompt took 228.5 seconds to first token, versus
  12.2 seconds for the shorter single-card deep probe. The input sizes
  differ, so these times do not isolate a split penalty.

## Ripple 65B Preview

[Research and source](../../../research/candidates/ripple-65b-preview.json).
The five-card split passed all three litmus checks and reached 5.43 tokens/s
on short decode. The original lane stopped during MMLU-Pro. We kept the
completed pipeline, code, GSM8K, BBH and DROP checkpoints. The MMLU-Pro
and IFEval runs used separate suffixes `_mmlu_restart` and `_ifeval` on
the same smoke tag. We discarded the incomplete MMLU-Pro attempt and
verified all 21 recorded metrics before continuing. No unattended downtime
is included in the reported decode rates.

- Strict JSON scored 13/13. HumanEval base and plus both scored 26/50,
  with 21 empty solutions. In a separate zero-temperature replay, task 2
  exhausted both 768 and 1,536 tokens with no final text. Task 7 already
  had a nonempty baseline and returned a syntactically valid function in
  570 tokens at both limits. These checks did not execute the generated
  code or change the scores. More tokens alone did not resolve task 2.
- GSM8K scored 8/10. BBH scored 68.1% using the primary extractor and
  85.9% using flexible extraction on 270 examples. Strict IFEval passed
  5/10 prompts. MMLU-Pro flexible extraction scored 40/140, with 93
  extraction failures. Every recorded DROP response consisted only of
  the opening `<think>` tag. DROP scored zero even though its extraction
  failure counter was zero. Check newline stopping and template handling
  before using these results to compare reasoning quality.

- Five cards (0 through 4) offloaded all 81 layers at 95,488 configured
  tokens. Final-answer recall passed at 9,136 and 85,124 input tokens,
  taking 91.6 and 1,207.5 seconds to first token.
- Six cards offloaded all 81 layers at 126,976 configured tokens. Recall
  passed at 12,256 and 113,891 input tokens, taking 143.7 and 2,117.6
  seconds to first token. Different prompt sizes prevent a direct speed
  comparison. This placement extends tested capacity.
