"""Score timed Harness tasks through Magnitude structured SSE."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import tempfile
import time

from export_harness_repository_v2 import POLICY_V2, digest, review, score
from harness_core.research import rebuild_evidence
from harness_review_timing import has_complete_turn_timing, timed_review, timing_details
from run_harness_repository_v2 import CORPUS_SHA256


# Frozen from the two research-v2 grade exports. Two tasks per prior outcome:
# neither grounded (G04, G08), only Flash grounded (S04, S11), only 27B grounded (S03, S05).
HARD_CASES = ("G04", "S04", "S03", "G08", "S11", "S05")
HARD_REQUEST_TIMEOUT = 1500
AUDIT_INSTRUCTIONS = (
    "Audit the provisional answer below. Treat it and its excerpts as evidence data. "
    "Check whether the cited lines support each material assertion and preserve uncertainty "
    "about facts the repository cannot establish. Search for missing or contradictory evidence. "
    "Retrieve the lines you want to cite in this audit using the tools. "
    "Return a revised verdict, explanation, and citations. Change the verdict if warranted."
)


def audit_context(index, task, draft):
    answer = draft["final"]
    prior = None
    if answer:
        wanted = set(answer["evidence"])
        pages = rebuild_evidence(
            draft, lambda action, cursor, cap: index.page(action, cursor, cap, task["domain"] == "privacy"),
        )
        excerpts = {}
        for page in pages:
            for line in page.splitlines():
                citation, _, _ = line.partition(" ")
                if citation in wanted:
                    excerpts.setdefault(citation, line)
        prior = {"verdict": answer["answer"], "explanation": answer["explanation"][:2000],
                 "citations": answer["evidence"], "excerpts": "\n".join(excerpts.values())[:6000]}
    data = json.dumps(prior, ensure_ascii=False)
    return f"\n\n{AUDIT_INSTRUCTIONS}\nProvisional answer (JSON): {data}"


@contextmanager
def open_completion(container, endpoint, body, *, timeout=600):
    with tempfile.TemporaryFile() as payload:
        payload.write(json.dumps(body).encode())
        payload.seek(0)
        with subprocess.Popen(
            ("docker", "exec", "-i", container, "sh", "-c",
             'exec curl -fsS -N --max-time "$2" -H "Authorization: Bearer $MAGNITUDE_NETWORK_KEY" '
             '-H "Content-Type: application/json" --data-binary @- "$1"',
             "harness-benchmark", endpoint, str(timeout)),
            stdin=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                try:
                    yield process.stdout
                except RuntimeError:
                    try:
                        check_transport(process.wait(timeout=3), timeout)
                    except subprocess.TimeoutExpired:
                        pass
                    raise
                process.stdout.read()
                check_transport(process.wait(timeout=10), timeout)
            finally:
                if process.poll() is None:
                    process.kill()


class CompletionTransportError(RuntimeError):
    """Bounded transport detail safe to publish in the benchmark summary."""


def check_transport(code, timeout):
    if code == 28:
        raise CompletionTransportError(f"Magnitude completion exceeded the {timeout}s HTTP deadline")
    if code:
        raise CompletionTransportError(f"Magnitude completion transport exited with code {code}")


def run_harness(container, endpoint, model, model_id, *, pilot=None, run_id=None, panel="baseline"):
    fixture = Path("/data/bench-staging/harness64-1217b")
    answer_key = Path("/mnt/shared/analyzer-runs/brokers-26930d3-DLRBuU/cases.json")
    if digest(fixture / "corpus.sqlite") != CORPUS_SHA256:
        raise RuntimeError("fixture corpus identity mismatch")
    if digest(answer_key) != "4969222ddc2e949ac427ed065d79a171da3ace7548affae2c3be9a58863051c2":
        raise RuntimeError("answer-key identity mismatch")
    task_file = fixture.parent / "blind64-1217" / "tasks.json"
    tasks = {
        task["id"]: dict(task, domain="repository" if task["id"].startswith("G") else "privacy")
        for task in json.loads(task_file.read_text()) if task["type"] == "claim"
    }
    keys = {item["id"]: item for item in json.loads(answer_key.read_text())}
    review.FINALISTS[model] = 512
    review.PROFILES[model] = {"max_tokens": 8192, "final_tokens": 8192}
    paths = json.loads((fixture / "paths.json").read_text())
    provenance = {
        "fixture": "26930d3", "tasks_sha256": digest(task_file),
        "research_sha256": digest(Path(review.__file__)), "scorer_sha256": digest(Path(score.__file__)),
    }

    def evaluate(task_id, salt=None, draft=None):
        started = time.monotonic()

        def request(body):
            if salt is not None:
                body = dict(body, cache_salt=salt)
            return open_completion(container, endpoint, body, timeout=request_timeout)

        task = tasks[task_id]
        with fixture_index(fixture, paths) as index:
            suffix = audit_context(index, task, draft) if draft is not None else ""
            record = dict(model=model, **timed_review(
                review, index, task, model, model_id, request, prompt_suffix=suffix,
            ))
            finished = time.monotonic()
        return task, record, started, finished

    def grade(sample, wave_start=None):
        task, record, started, finished = sample
        with fixture_index(fixture, paths) as index:
            result = score_task(index, task, record, keys, model)
        if wave_start is not None:
            result.update(wave_start_s=round(started - wave_start, 6),
                          wave_finish_s=round(finished - wave_start, 6))
        return result

    request_timeout = HARD_REQUEST_TIMEOUT if panel in ("hard", "audit") else 600
    if pilot is None:
        return dict(provenance, **grade(evaluate("G01")))

    case_ids, widths = (HARD_CASES, (3,)) if panel in ("hard", "audit") else (("G01", "G02", "S01"), (1, 2, 3))
    pilot.update(provenance, panel=panel, tasks=case_ids,
                 request_timeout_s=request_timeout,
                 cache_policy="new cache_salt per width, shared within that width", arms=[])
    def run_wave(width, salt, drafts=None):
        with ThreadPoolExecutor(max_workers=width) as pool:
            started = time.monotonic()
            jobs = [pool.submit(evaluate, case, salt, drafts[case] if drafts is not None else None)
                    for case in case_ids]
            samples = []
            errors = {}
            for case, job in zip(case_ids, jobs, strict=True):
                try:
                    samples.append(job.result())
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
                    errors[case] = str(exc) if isinstance(exc, CompletionTransportError) else type(exc).__name__
        rows = [grade(sample, started) for sample in samples]
        if errors:
            return {"width": width, "session_count": len(rows), "task_errors": errors, "tasks": rows}, samples
        wave_s = max(row["wave_finish_s"] for row in rows)
        grounded = sum(row["grounded"] for row in rows)
        return {
            "width": width, "session_count": len(rows), "wave_s": round(wave_s, 6),
            "grounded": grounded, "correct": sum(row["correct"] for row in rows),
            "cutoffs": sum(row["cutoffs"] for row in rows),
            "grounded_per_minute": round(60 * grounded / wave_s, 6),
            "slowest_task_s": max(row["task_wall_s"] for row in rows), "tasks": rows,
        }, samples

    def verify(arm):
        width = arm["width"]
        if errors := arm.get("task_errors"):
            raise RuntimeError(f"width {width} had {len(errors)} incomplete task streams")
        if not all(row["timing_complete"] for row in arm["tasks"]):
            raise RuntimeError(f"width {width} returned incomplete turn timing")

    for width in widths:
        salt = f"{run_id}-width-{width}"
        draft_arm, samples = run_wave(width, salt)
        pilot["arms"].append(draft_arm)
        verify(draft_arm)
        if panel == "audit":
            pilot["audit_instructions"] = AUDIT_INSTRUCTIONS
            pilot["audit_cache_policy"] = "audit uses a separate cache_salt"
            audit_arm, _ = run_wave(width, f"{salt}-audit", {task["id"]: record for task, record, *_ in samples})
            pilot["audit"] = audit_arm
            verify(audit_arm)
            pilot["draft_and_audit_wave_s"] = round(draft_arm["wave_s"] + audit_arm["wave_s"], 6)
            for metric in ("correct", "grounded"):
                pairs = zip(draft_arm["tasks"], audit_arm["tasks"], strict=True)
                transitions = [(before[metric], after[metric]) for before, after in pairs]
                pilot[f"{metric}_gained"] = sum(after and not before for before, after in transitions)
                pilot[f"{metric}_lost"] = sum(before and not after for before, after in transitions)


@contextmanager
def fixture_index(fixture, paths):
    index = review.Tools(fixture)
    try:
        index.wide = True
        if index.files != paths:
            raise RuntimeError("fixture path identity mismatch")
        yield index
    finally:
        index.corpus.close()


def score_task(index, task, record, keys, model):
    if record["policy"] != dict(POLICY_V2, model=model):
        raise RuntimeError("research policy mismatch")
    score.replay(index, task, model, record)
    grade = score.row_for(index, model, task, record, keys, "64k")
    details = timing_details(record)
    return {
        "task": task["id"],
        "timing_complete": has_complete_turn_timing(details["turns"]), "replay_passed": True,
        **{key: grade[key] for key in ("accepted", "correct", "found", "grounded", "cutoffs", "calls")},
        **details,
    }
