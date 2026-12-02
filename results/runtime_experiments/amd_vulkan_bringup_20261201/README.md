# Endpoint checks for the 2026-12-01 accelerator bringup

These are two one-case smoke results from the existing provider-neutral `scripts/active/run_endpoint_suite.py`. Each case used the model's OpenAI-compatible loopback route supplied by an Orchestration hardware/runtime trial. Benchmarking neither selected nor launched a GPU.

| Result | Canonical model | Exact-match case | Outcome |
|---|---|---|---|
| `single-endpoint-result.json` | `qwen3:1.7b` | 2 + 2 -> 4 | 1/1 passed |
| `pair-endpoint-result.json` | `qwen2.5-coder:14b` | 12 x 13 -> 156 | 1/1 passed |

The `*-config.json` and `*-dataset.json` files are the exact runner inputs. `*-runtime.log` files preserve the runtime's observed device placement and build identity as provenance. This is a loading and endpoint smoke check, not a quality score or a comparable performance measurement. The hardware findings and managed-adapter work are recorded in Orchestration's [bringup note](../../../../llm_orchestration/docs/AMD_VULKAN_BRINGUP_20261201.md).
