# Scenario evidence recovered December 17

[Blind grades](blind-scores-20261216.csv) retain the six grading columns
from the December 16 independent review of
[gary23w/f-ck_data_brokers](https://github.com/gary23w/f-ck_data_brokers/tree/26930d3a5a6e4f106cdb40789b8dee218d26d287).
Each model independently retrieved evidence for 12 general questions and
12 privacy and security questions. Grounded credit requires both a correct
verdict and coverage of the reference spans. Missing answers count as
zero. The comparison group includes exactly these 24 questions per model.
No prompts, excerpts or user workspace paths are required.

| Model | Correct with coverage |
|---|---:|
| Qwen3.8 27B | 19/24 |
| Qwen4 35B A3B | 17/24 |
| Inkling 2 Mini | 13/24 |
| K2 Horizon | 8/24 |

These scores describe focused claims on one repository. Qwen3.8 did not
finish its open-ended general report. The scores do not establish which
model writes the best report, how much input it read, or whether it can
serve a given number of agents.

[Eight-slot receipt](qwen4-depth-20261204.json) is the original December 4
Qwen4 depth_receipt.json referenced by NEW_MODEL_INTEGRATION.md at d84b771.
All eight markers were present at 14,055 input tokens, with 579 MiB free
afterward. The receipt lacks the exact model profile. Keep it incomplete
for automated selection.

The [Phase 9B](../phase9bc_20261215/README.md) and
[Qwen4 churn](../context_tiers_20261217/README.md) receipts separately
describe recall and capacity. Capacity rows report the minimum prompt
depth among the successful replies. Inkling failed with a 32-token output
cap and passed with 512. K2 used 256. The output budget appears in their
evidence IDs. Ripple used a specific five-card split and requires an
independent review of device identities before deployment.
