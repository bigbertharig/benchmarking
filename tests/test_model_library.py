import copy
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("model_library", ROOT / "scripts" / "active" / "model_library.py")
ML = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = ML
SPEC.loader.exec_module(ML)
sys.path.insert(0, str(ROOT / "scripts" / "active"))
from model_profiles import resolve_profile  # noqa: E402


class ModelLibraryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ML.load_registry()

    def test_reject_unpromoted_context(self):
        self.registry["models"]["qwen3.6:27b"]["profiles"]["interactive"]["runtime"]["ctx_size"] = 65536
        self.assertTrue(any("exceeds promoted context" in msg for msg in ML.validate(self.registry)))

    def test_sources_validate(self):
        self.assertEqual(ML.validate(self.registry), [])

    def test_generated_files_match_registry(self):
        self.assertEqual(ML.generated_drift(self.registry), [])

    def test_every_id_and_alias_resolves_to_its_registry_profile(self):
        tuning = ML.export_tuning(self.registry)["models"]
        for mid, entry in self.registry["models"].items():
            for name in [mid, *entry.get("aliases", [])]:
                with self.subTest(name=name):
                    resolved = resolve_profile(tuning, name)
                    self.assertIsNotNone(resolved)
                    self.assertEqual(resolved[1]["system_prompt"], entry["profiles"]["default"]["system_prompt"])

    def test_named_profile_merges_runtime_over_default(self):
        r = ML.resolve("qwen3.6:27b", "interactive", self.registry)
        default = self.registry["models"]["qwen3.6:27b"]["profiles"]["default"]
        self.assertEqual(r["runtime"]["ctx_size"], 16384)
        self.assertEqual(r["runtime"]["n_gpu_layers"], default["runtime"]["n_gpu_layers"])
        self.assertEqual(r["system_prompt"], default["system_prompt"])
        self.assertEqual(r["tensor_split"], "4,1")

    def test_qwen_interactive_sampler_is_in_startup_profile_only(self):
        interactive = ML.resolve("qwen3.8:27b", "interactive", self.registry)
        baseline = ML.resolve("qwen3.8:27b", "default", self.registry)
        args = interactive["extra_args"]
        values = dict(zip(args[::2], args[1::2]))
        self.assertEqual(values["--reasoning"], "off")
        for field, flag in [("temperature", "--temp"), ("top_p", "--top-p"),
                            ("top_k", "--top-k"), ("min_p", "--min-p"),
                            ("presence_penalty", "--presence-penalty"),
                            ("repeat_penalty", "--repeat-penalty")]:
            self.assertEqual(float(values[flag]), interactive["inference"][field])
        self.assertEqual(baseline["inference"]["temperature"], 0.0)
        self.assertEqual(baseline["extra_args"], ["--reasoning", "on"])

    def test_alias_lookup_returns_canonical_model(self):
        self.assertEqual(ML.resolve("qwen2.5:14b", registry=self.registry)["model"], "qwen2.5-coder:14b")

    def test_superseded_by_must_exist(self):
        registry = copy.deepcopy(self.registry)
        registry["models"]["qwen3:8b"]["superseded_by"] = "qwen9:1t"
        self.assertTrue(any("superseded_by qwen9:1t" in e for e in ML.validate(registry)))

    def test_orchestration_profile_needs_ctx_size(self):
        registry = copy.deepcopy(self.registry)
        registry["models"]["qwen3.6:27b"]["profiles"]["orchestration"]["runtime"].pop("ctx_size")
        self.assertTrue(any("orchestration profile has no runtime.ctx_size" in e
                            for e in ML.validate(registry)))

    def test_profiles_cannot_pin_their_own_image(self):
        registry = copy.deepcopy(self.registry)
        registry["models"]["qwen3.6:27b"]["profiles"]["default"]["image"] = "llama-runtime:old"
        self.assertTrue(any("sets image" in e for e in ML.validate(registry)))

def test_application_profiles_need_registered_settings_and_evidence():
    registry = ML.load_registry()
    entry = registry["models"]["qwen3.6:27b"]
    choice = {"profile": "interactive", "evidence": "results/chat.json"}
    entry["application_profiles"] = {"chat": choice}
    assert not ML.validate(registry)
    for bad in [{"profile": "missing"}, {"evidence": ""}]:
        entry["application_profiles"]["chat"] = {**choice, **bad}
        assert any("application_profiles" in error for error in ML.validate(registry))


if __name__ == "__main__":
    unittest.main()
