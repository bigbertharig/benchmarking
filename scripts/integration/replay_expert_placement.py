#!/usr/bin/env python3
"""Compare equal-size expert caches on held-out Strata Flash Next decode traces."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_strata(path):
    spec = importlib.util.spec_from_file_location('strata_replay', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_windows(strata, path):
    raw = np.fromfile(path, dtype='<i4')
    if path.stat().st_size != raw.nbytes or len(raw) < 2:
        raise ValueError(f'{path}: empty or truncated routing trace')
    top_k = int(raw[1])
    if not 0 < top_k <= strata.NE or len(raw) % (2 + 2 * top_k):
        raise ValueError(f'{path}: invalid routing record size')
    records = raw.reshape(-1, 2 + 2 * top_k)
    ids = records[:, 2:2 + top_k]
    if (records[:, 1] != top_k).any() or (ids < 0).any() or (ids >= strata.NE).any():
        raise ValueError(f'{path}: inconsistent top-k or invalid expert ID')
    windows, _ = strata.load_trace(path)
    if not windows or sum(len(rows) for window in windows for _, rows in window) != len(records):
        raise ValueError(f'{path}: incomplete decode windows')
    for window in windows:
        if [layer for layer, _ in window] != list(range(strata.NL)):
            raise ValueError(f'{path}: invalid layer sequence')
    return windows


def prior_from_training(training, shape):
    counts = np.zeros(shape)
    for windows in training:
        for window in windows:
            for layer, rows in window:
                counts[layer, np.unique(rows)] += 1
    return counts / sum(map(len, training))


def replay(windows, initial, prior, fills_per_window, history_weight, decay):
    """Predict from past windows. Launch bounded fills in next-use layer order."""
    resident = np.zeros(prior.shape, dtype=bool)
    resident[initial[:, 0], initial[:, 1]] = True
    pending_use = set()
    local = prior.copy()
    metrics = dict(entries=0, miss_entries=0, demand_reads=0, fills=0,
                   useful_fills=0, evicted_unused=0)
    for index, window in enumerate(windows):
        local *= decay
        for layer, rows in window:
            flat = rows.ravel()
            unique = np.unique(flat)
            cached = resident[layer, flat]
            metrics['entries'] += len(flat)
            metrics['miss_entries'] += int((~cached).sum())
            metrics['demand_reads'] += int((~resident[layer, unique]).sum())
            local[layer, unique] += 1 - decay
            for expert in unique:
                key = (layer, expert)
                if key in pending_use:
                    pending_use.remove(key)
                    metrics['useful_fills'] += 1
        if index == len(windows) - 1:
            break
        # Each layer keeps its original slot count. Earlier layers have an
        # earlier deadline. Admit only when estimated reuse beats the victim.
        remaining = fills_per_window
        scores = history_weight * local + (1 - history_weight) * prior
        for layer, score in enumerate(scores):
            held = np.flatnonzero(resident[layer])
            missing = np.flatnonzero(~resident[layer])
            victims = held[np.argsort(score[held], kind='stable')][:remaining]
            arrivals = missing[np.argsort(-score[missing], kind='stable')][:remaining]
            for arrival, victim in zip(arrivals, victims):
                if score[arrival] <= score[victim]:
                    break
                resident[layer, victim] = False
                resident[layer, arrival] = True
                if (layer, victim) in pending_use:
                    pending_use.remove((layer, victim))
                    metrics['evicted_unused'] += 1
                pending_use.add((layer, arrival))
                metrics['fills'] += 1
                remaining -= 1
            if not remaining:
                break
    return dict(metrics, unused_at_end=len(pending_use), windows=len(windows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--strata-replay', type=Path, required=True)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--train', type=Path, nargs='+', required=True)
    parser.add_argument('--held-out', type=Path, nargs='+', required=True)
    parser.add_argument('--slots', type=int, required=True)
    parser.add_argument('--fills-per-window', type=int, required=True)
    parser.add_argument('--history-weight', type=float, default=0.75)
    parser.add_argument('--decay', type=float, default=0.8)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if min(args.slots, args.fills_per_window) < 1:
        parser.error('slots and fills per window must be positive')
    if not 0 <= args.history_weight <= 1 or not 0 < args.decay < 1:
        parser.error('history weight must be in [0, 1] and decay in (0, 1)')

    strata = load_strata(args.strata_replay)
    shape = (strata.NL, strata.NE)
    try:
        initial = strata.load_profile(args.profile, args.slots)
        if (len(initial) != args.slots or len(np.unique(initial, axis=0)) != args.slots
                or (initial >= shape).any()):
            raise ValueError('profile must supply the requested number of distinct in-range expert slots')
        train_ids = {str(path): file_digest(path) for path in args.train}
        held_ids = {str(path): file_digest(path) for path in args.held_out}
        hashes = [*train_ids.values(), *held_ids.values()]
        if len(hashes) != len(args.train) + len(args.held_out) or len(set(hashes)) != len(hashes):
            raise ValueError('training and held-out traces must all be distinct')
        prior = prior_from_training([load_windows(strata, path) for path in args.train], shape)
        results = []
        for path in args.held_out:
            windows = load_windows(strata, path)
            baseline = strata.simulate(windows, initial, strata.Policy())
            # Strata's helper adapts even after the last window. Count only
            # changes that could affect a scored request in this trace.
            scored_baseline = dict(entries=baseline['entries'], miss_entries=baseline['miss_ent'],
                                   demand_reads=baseline['miss_dist'], windows=baseline['windows'],
                                   fills=strata.simulate(windows[:-1], initial, strata.Policy())['swaps'])
            candidate = replay(windows, initial, prior, args.fills_per_window, args.history_weight, args.decay)
            results.append(dict(trace=str(path), strata=scored_baseline, candidate=candidate))
        if args.output.resolve() in {path.resolve() for path in
                                     [args.profile, args.strata_replay, *args.train, *args.held_out]}:
            raise ValueError('output must be separate from the inputs')
    except (AssertionError, ValueError, OSError) as exc:
        parser.error(str(exc) or 'invalid Strata profile')

    with args.output.open('x') as stream:
        json.dump(dict(schema='expert-placement-replay/1', profile_sha256=file_digest(args.profile),
                       strata_replay_sha256=file_digest(args.strata_replay), slots=args.slots,
                       fills_per_window=args.fills_per_window, history_weight=args.history_weight,
                       decay=args.decay, training=train_ids, held_out=held_ids, results=results,
                       scope='One logical cache; fills assumed complete before the next window. '
                             'Counts are simulated, with no physical I/O timing or runtime prefetch.'),
                  stream, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    main()
