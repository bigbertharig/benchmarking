"""Request Orchestration-managed model placement for endpoint experiments."""
from __future__ import annotations

import argparse
import json

from orchestration_client import managed_model


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("fit", "load", "unload"))
    parser.add_argument("model", help="model ID for fit/load; returned profile ID for unload")
    parser.add_argument("--gpu-ids", help="optional Orchestration card IDs, comma separated")
    parser.add_argument("--cards", type=int, help="optional card count with Orchestration choosing cards")
    parser.add_argument("--ctx", type=int, help="exact context size")
    parser.add_argument("--use", choices=("benchmark", "chat", "worker"), default="benchmark")
    parser.add_argument("--profile", help="model registry profile")
    parser.add_argument("--placement-policy", choices=("smallest_fit", "fastest_fit"))
    args = parser.parse_args(argv)
    ids = [int(v) for v in args.gpu_ids.split(",")] if args.gpu_ids is not None else None
    result = managed_model(args.operation, args.model, gpu_ids=ids, cards=args.cards,
                           ctx=args.ctx, use=args.use, profile=args.profile,
                           placement_policy=args.placement_policy)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
