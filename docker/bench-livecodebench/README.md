# bench-livecodebench

Official LiveCodeBench `code_generation_lite` newest v6 slice (`test6.jsonl`, 175 questions). Uses the upstream OpenAIChat prompt template, fenced-code extractor, and per-problem checker. The primary metric is pass@1. Bounded `--limit N` uses a fixed nested panel balanced across platform and difficulty: smoke10 spans all six strata, and real100 approximately follows the full 175-question mix. The exact IDs and stratum counts are in status and score receipts. A run name with different selected IDs fails on resume. No-limit retains all 175 questions in official source order. A repeated run skips completed per-question receipts.

Build on the rig after `bench-code`: `docker build -t bench-livecodebench docker/bench-livecodebench`.

Debug with a managed model already served: `docker run --rm --network host -v /mnt/shared:/mnt/shared -v /mnt/shared/logs/benchmarks/bench-livecodebench/history:/results -v /mnt/shared/plans/shoulders/benchmarking:/benchmark-scripts:ro bench-livecodebench --model MODEL --runtime-base http://localhost:PORT --run-name lcb_debug --run-class smoke --limit 1`.

Outputs are under `/results/bench-livecodebench_<model>_<run-name>/`. Generated code is executed by the official checker inside the nonroot suite container; run it only on the trusted benchmark rig. The downloaded 2025 question slice is not fresh to 2026 models.

Methodology v1.1.0 separates these panels from historical first-N scores. Both platforms and easy/medium/hard problems are present in the real100 panel; this does not make the 2025 question slice current to 2026.
