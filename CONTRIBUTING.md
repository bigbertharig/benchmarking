# Contributing benchmark evidence

Benchmarking accepts community evidence for models, hardware, runtimes, and
optimization experiments. Contributions arrive through pull requests from a
fork. Nothing submitted here is run, published, added to the model registry, or
made available to Gateway automatically.

The repository owner reviews and merges every pull request manually. A merged
community report is evidence from the named contributor and hardware, not an
automatic Big Bertha validation or recommendation. Promotion into authoritative
registries, generated references, load recipes, or another Big Bertha repository
is a separate owner action.

## Contribution types

### Model result

Use this for a model tested on specific hardware: quality scores, prompt and
decode speed, time to first token, context behavior, memory, power, thermals, or
runtime compatibility.

Copy [the model submission template](contributions/model-results/TEMPLATE.md) to:

```text
contributions/model-results/<github-user>/<yyyy-mm-dd>-<model-slug>/README.md
```

Keep one model/runtime/hardware configuration per pull request unless a matched
comparison requires several configurations. Report failures and negative results
as carefully as successes.

### Hardware or optimization experiment

Use this for a reproducible experiment or experimental build: multi-GPU
placement, Strata, expert/tensor placement, KV or context work, CPU swarms,
distributed inference, memory/storage tiers, PCIe or network transfer, power and
thermal policy, runtime builds, or new accelerator hardware.

Copy [the hardware experiment template](contributions/hardware-experiments/TEMPLATE.md) to:

```text
contributions/hardware-experiments/<github-user>/<yyyy-mm-dd>-<experiment-slug>/README.md
```

Submission-local scripts, patches, manifests, and small sanitized receipts may
live beside the report. They are untrusted candidate material and are never run
automatically. The owner may later promote a reviewed runner into `tools/`,
`scripts/`, `campaigns/`, or another owning repository.

### Methodology or repository code

Methodology corrections and ordinary code changes use a normal pull request.
Keep them separate from new performance claims unless the code change is required
to reproduce the submitted measurement. Cross-repository changes get separate
pull requests in Gateway, Orchestration, or Harness.

## Required evidence

Every performance or quality claim must identify:

- exact model source, revision, file, quantization and checksum;
- runtime/engine name, version or commit, backend, build options and invocation;
- CPU, accelerator, VRAM, RAM, storage, interconnect, operating system, kernel,
  driver and relevant firmware/runtime versions;
- context, batch, threads, GPU layers, split/placement, KV type, sampling settings,
  seed, concurrency and cache state as applicable;
- benchmark/task name and version, dataset revision, sample count, scoring method,
  warmup, repetition count, run order and aggregation method;
- individual measurements or a small machine-readable receipt behind every
  median, mean, percentile, ratio or score;
- failures, exclusions, retries, thermal stops and other deviations;
- enough commands and source references for another owner-approved machine to
  reproduce the run.

Do not compare results as if they were matched when the model revision,
quantization, runtime, prompt/token history, sampling, context, hardware state,
methodology, or timing boundary differs. State limitations directly.

## Repository boundaries

Community submissions do not directly edit these authoritative or generated
artifacts:

- `model_registry.json`;
- `load_recipes.json`;
- `model_roles.json`;
- `results/model_benchmark_records.jsonl`;
- `models.catalog.json`;
- `model_tuning_profiles.json`;
- `model_library_export.json`; or
- generated reference and scoreboard files.

The owner performs promotion after reviewing identity, methodology, receipts,
licensing, and reproducibility. A pull request may explain the proposed promotion
but must not mix it into the community submission.

## Security and privacy

Never commit:

- API keys, passwords, cookies, access tokens, private keys or `.env` files;
- model weights or licensed datasets;
- private repository contents;
- public or private IP addresses, MAC addresses, device serial numbers, SSH host
  keys, account names, personal hostnames, tailnet identities, or router details;
- absolute paths containing personal usernames;
- raw environment dumps, command histories, process environments, or logs that
  may contain credentials; or
- large raw artifacts, archives, database files, core dumps or generated images.

Use generic node labels such as `gpu-0`, `worker-a`, and `controller`. Replace
private roots with placeholders such as `/path/to/models`. Preserve hardware and
software facts needed for reproduction without publishing network identity.

Pull-request code is untrusted. Maintainers will inspect it before running it and
will not execute contributor code on the rig with credentials or unrestricted
network access. Do not add workflows that run benchmarks, use secrets, publish
results, modify registries, merge pull requests, or deploy services automatically.

## Pull-request process

1. Fork `bigbertharig/benchmarking`.
2. Create one descriptive branch from the current default branch.
3. Add one scoped submission or code change.
4. Review the complete diff and remove private or generated material.
5. Run only the relevant local tests and record the commands and outcome.
6. Push to the fork and open a pull request using the repository template.
7. Respond to review without rewriting or deleting original evidence silently.

Only the owner merges. Approval, merge, registry promotion, publication, and
deployment are separate manual decisions.

## Large evidence

Prefer compact JSON/CSV receipts and Markdown summaries. Do not commit model
files or full raw logs. If evidence is too large for ordinary Git, provide stable
checksums and discuss an appropriate release or archival location in the pull
request before uploading it.
