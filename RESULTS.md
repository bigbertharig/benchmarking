# Pi GPU results

[Five-layout portability campaign](campaigns/20261213-portability/README.md) passed across five models and ten placements. [Timing data](campaigns/20261213-portability/comparison.csv) and [controller receipt](campaigns/20261213-portability/terminal.json) cover the short-context screen. Both services returned ready. See the [consolidated report](REPORT-20261213.md) for parking and priority results. See [32K replay and HTTP concurrency](campaigns/20261213-depth/README.md) and [device discovery](campaigns/20261213-discovery/README.md). The tables below cover the earlier paired and Bolt runs.

2026-12-13T19:54:17.636574+00:00

Short greedy token parity. Rates divide output length by median decode duration. Attach includes prefill. Each main reference was measured once with the same resident model set.

## 20261213-paired

Controller exit 1, restoration held, 2026-12-13T19:24:17.669599+00:00.

| Case | Result | Mode | Model | Prompt | Attach s | Decode t/s | Main t/s | Samples |
|---|---|---|---|---:|---:|---:|---:|---:|
| pair64 | pass | host CPU | q27 | 64 | 0.90 | 12.53 | 41.94 | 2 |
| pair64 | pass | spare CUDA1 | q27 | 64 | 8.81 | 1.02 | 41.94 | 2 |
| pair64 | pass | host CPU | q4 | 64 | 4.81 | 1.98 | 23.53 | 2 |
| pair64 | pass | spare CUDA1 | q4 | 64 | 7.76 | 1.19 | 23.53 | 2 |
| pair2048 | pass | host CPU | q27 | 2048 | 23.09 | 10.54 | 44.88 | 1 |
| pair2048 | pass | host CPU | q4 | 2048 | 163.35 | 1.63 | 23.78 | 1 |
| pair256 | pass | host CPU | q27 | 256 | 3.02 | 11.56 | 43.61 | 2 |
| pair256 | pass | mixed CPU | q27 | 256 | 2.74 | 12.73 | 43.61 | 2 |
| pair256 | pass | spare CUDA1 | q27 | 256 | 34.70 | 1.02 | 43.61 | 2 |
| pair256 | pass | host CPU | q4 | 256 | 19.17 | 1.92 | 24.26 | 2 |
| pair256 | pass | mixed CUDA1 | q4 | 256 | 24.69 | 1.57 | 24.26 | 2 |
| pair256 | pass | spare CUDA1 | q4 | 256 | 30.43 | 1.19 | 24.26 | 2 |

- pair64 max absolute card change after exit 0 MiB. Minimum available system memory 26688 MiB.
- pair2048 max absolute card change after exit 0 MiB. Minimum available system memory 26636 MiB.
- pair256 max absolute card change after exit 0 MiB. Minimum available system memory 26659 MiB.

## 20261213-bolt

Controller exit 0, restoration restored, 2026-12-13T19:53:44.304310+00:00.

| Case | Result | Mode | Model | Prompt | Attach s | Decode t/s | Main t/s | Samples |
|---|---|---|---|---:|---:|---:|---:|---:|
| bolt64 | pass | spare CUDA5 | bolt | 64 | 13.59 | 0.67 | 24.46 | 1 |
| bolt256 | pass | spare CUDA5 | bolt | 256 | 53.77 | 0.67 | 25.59 | 1 |
| bolt1024 | pass | spare CUDA5 | bolt | 1024 | 214.41 | 0.67 | 25.37 | 1 |
| bolt2048 | pass | spare CUDA5 | bolt | 2048 | 428.90 | 0.67 | 25.42 | 1 |

- bolt64 layer counts [54, 17, 8, 5, 5], planned [54, 17, 8, 5, 5].
- bolt64 max absolute card change after exit 0 MiB. Minimum available system memory 27626 MiB.
- bolt256 layer counts [54, 17, 8, 5, 5], planned [54, 17, 8, 5, 5].
- bolt256 max absolute card change after exit 0 MiB. Minimum available system memory 27558 MiB.
- bolt1024 layer counts [54, 17, 8, 5, 5], planned [54, 17, 8, 5, 5].
- bolt1024 max absolute card change after exit 0 MiB. Minimum available system memory 27594 MiB.
- bolt2048 layer counts [54, 17, 8, 5, 5], planned [54, 17, 8, 5, 5].
- bolt2048 max absolute card change after exit 0 MiB. Minimum available system memory 27455 MiB.
