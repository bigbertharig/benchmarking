"""Check portable onboarding records offline against the pinned research manifest."""
import json
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[2]


def verify(path):
    data = json.loads(path.read_text())
    source = json.loads((root / "research/candidates" / path.name).read_text())
    assert source["model_id"] == data["model"]
    assert source["quant_file"] == data["quant"]
    assert source["quant_sha256"] == data["sha256"]
    assert round(data["bytes"] / 1e9, 4) == source["quant_size_gb"]
    assert source["native_context_tokens"] == data["trained_context"]
    assert set(data["litmus"]) == {"reasoning", "json", "code"}
    assert data["decode"]["generation_tokens_per_second"] > 0
    required = {"humaneval_base", "humaneval_plus", "gsm8k_flexible", "drop_flexible",
                "bbh_flexible", "mmlu_pro_flexible", "ifeval_prompt_level_strict_acc_none"}
    assert required <= data["scores"].keys()
    assert len([k for k in data["scores"] if k.startswith("custom_")]) == 6
    for score in data["scores"].values():
        assert score["status"] == "success" and 0 <= score["score"] <= 1 and score["sample_count"] > 0
    assert data["scores"]["humaneval_base"]["sample_count"] == 50
    assert 0 <= data["empty_code"] <= 50
    assert data["load_tests"]
    for trial in data["load_tests"]:
        assert 0 < trial["min"]["ctx"] <= trial["max"]["ctx"] <= data["trained_context"]
        for edge in ("min", "max"):
            assert trial[edge]["gpu_layers"] > 0
            assert len(trial[edge]["card_mb"]) == len(trial["gpus"])
        checks = [p for p in data["depth"] if p["ctx"] == trial["max"]["ctx"] and p["cards"] == trial["gpus"]]
        assert sorted(p["target_fraction"] for p in checks) == [0.1, 0.9]
        assert all(0 < p["prompt_tokens"] <= p["ctx"] and p["time_to_first_token_seconds"] > 0 for p in checks)
        print(data["model"], trial["gpus"], trial["max"]["ctx"], "recall", sum(p["final_recall_ok"] for p in checks), "/ 2")


if __name__ == "__main__":
    for filename in ("inkling-2-mini.json", "k2-horizon-mova-36b-a4b.json", "ripple-65b-preview.json"):
        verify(here / filename)
    rows = [json.loads(x) for x in (here / "inkling-effort.jsonl").read_text().splitlines()]
    for setting in ("default", "none"):
        group = [r for r in rows if r["setting"] == setting]
        assert sorted(r["task"] for r in group) == list(range(5))
        print("Inkling syntax", setting, sum(r["syntax"] for r in group), "/ 5")
    budget = [json.loads(x) for x in (here / "ripple-budget.jsonl").read_text().splitlines()]
    assert sorted((r["task"], r["setting"]) for r in budget) == [(2, 768), (2, 1536), (7, 768), (7, 1536)]
    assert all(0 < r["tokens"] <= r["setting"] for r in budget)
    assert all(r["finish"] == "length" and r["final_chars"] == 0 for r in budget if r["task"] == 2)
    assert all(r["finish"] == "stop" and r["syntax"] for r in budget if r["task"] == 7)
    print("Ripple budget replay", len(budget), "responses")
