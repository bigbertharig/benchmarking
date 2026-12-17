"""Contract and failure cases for the model-placement evidence handoff."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/active"))
import export_model_library as exporter
import placement_evidence as evidence


class PlacementTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.name = 'results/runtime_experiments/matched/placement.json'
        self.path = self.root / self.name
        self.path.parent.mkdir(parents=True)
        self.path.with_name('README.md').write_text('Reviewed matched trial')
        self.manifest = self.root / 'placement_evidence.json'
        self.registry = dict(runtime_image='b1', models={'example': {'status': 'active'}})
        profile = dict(gguf_path='/test/model.gguf', runtime=dict(parallel=1))
        self.resolved = {'example': {'interactive': profile}}
        self.trial = {
            'schema': 'placement-trials/1', 'model': 'example', 'profile': 'interactive',
            'profile_sha256': hashlib.sha256(exporter.canonical_bytes(profile)).hexdigest(),
            'runtime_image': 'b1', 'gguf': 'model.gguf',
            'inventory_generation': 'sha256:' + 'a'*64, 'comparison_id': 'test1',
            'workload': 'interactive', 'ctx': 8192, 'ubatch': 64, 'parallel': 1,
            'layouts': [dict(backend='cuda', device_uids=devices, tensor_split=split,
                             samples=[dict(input_sha256=str(i)*64, output_sha256=str(i+3)*64,
                                           quality=True, cleanup=True, elapsed_ms=scale*i)
                                      for i in (3, 1, 2)])
                        for devices, split, scale in [
                            (['sha256:' + 'a'*64], None, 1),
                            (['sha256:' + 'b'*64, 'sha256:' + 'c'*64], '20,14', 3)]]}
        self.pin()

    def pin(self):
        self.path.write_text(json.dumps(self.trial))
        self.manifest.write_text(json.dumps(dict(schema='placement-review/1', receipts=[
            dict(path=self.name, sha256=evidence.digest(self.path.read_bytes()))])))

    def read(self):
        return evidence.reviewed(self.root, self.registry, self.resolved)

    def test_verified_medians_and_independent_order(self):
        self.trial['layouts'][1]['samples'].reverse()
        self.pin()
        a, b = self.read()
        self.assertEqual((a['best_ms'], a['median_ms'], a['worst_ms']), (1, 2, 3))
        self.assertEqual(b['median_ms'], 6)
        self.assertEqual(b['device_uids'], ['sha256:' + 'b'*64, 'sha256:' + 'c'*64])
        self.assertEqual(a['source_receipt_sha256'], evidence.digest(self.path.read_bytes()))
        self.assertEqual(a['status'], 'validated')

    def test_no_implicit_publication_or_registry_bypass(self):
        self.manifest.unlink()
        self.assertEqual(self.read(), [])
        self.registry['placement_evidence'] = self.trial['layouts']
        with self.assertRaisesRegex(ValueError, 'bypass'):
            self.read()

    def test_pins_and_profile_are_checked(self):
        self.path.write_text(self.path.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'digest'):
            self.read()
        self.pin()
        self.resolved['example']['interactive']['runtime']['parallel'] = 2
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.read()

    def test_malformed_samples_block_the_whole_comparison(self):
        samples = self.trial['layouts'][1]['samples']
        for change in [dict(quality=1), dict(cleanup=False), dict(input_sha256='2'*64),
                       dict(input_sha256='9'*64), dict(output_sha256='a'*64),
                       dict(elapsed_ms=True), dict(elapsed_ms=float('inf')),
                       dict(elapsed_ms=-1), dict(elapsed_ms=0)]:
            with self.subTest(change=change), patch.dict(samples[0], change):
                self.pin()
                with self.assertRaises(ValueError):
                    self.read()
        samples.pop()
        self.pin()
        with self.assertRaisesRegex(ValueError, 'three'):
            self.read()

    def test_invalid_layouts(self):
        layouts = self.trial['layouts']
        for change in [dict(tensor_split='1,0'), dict(tensor_split='1'),
                       dict(device_uids=['legacy:2', 'nvidia:GPU-4']),
                       dict(device_uids=['sha256:' + 'b'*64]*2),
                       dict(device_uids=['nvidia:GPU-a', 'nvidia:GPU-b']),
                       dict(device_uids=['sha256:ffff', 'sha256:aaaa']), layouts[0]]:
            with self.subTest(change=change), patch.dict(layouts[1], change):
                self.pin()
                with self.assertRaises(ValueError):
                    self.read()

    def test_missing_readme_and_path_escape(self):
        self.path.with_name('README.md').unlink()
        with self.assertRaisesRegex(ValueError, 'README'):
            self.read()
        for name in ('/tmp/foo.json', 'results/runtime_experiments/../../foo.json'):
            with self.assertRaises(ValueError):
                evidence.receipt_path(self.root, name)

    def test_model_library_handoff_and_digest(self):
        rows = self.read()
        with patch.object(evidence, 'reviewed', return_value=rows):
            artifact = exporter.build()
        self.assertEqual(artifact['registry']['placement_evidence'], rows)
        digest = artifact.pop('source_sha256')
        self.assertEqual(digest, evidence.digest(exporter.canonical_bytes(artifact)))
        artifact['registry']['placement_evidence'][0]['median_ms'] += 1
        self.assertNotEqual(digest, evidence.digest(exporter.canonical_bytes(artifact)))

    def test_ambiguous_or_disabled_approvals_are_never_published(self):
        valid = self.manifest.read_text()
        for doc in ['null', '{"schema":"placement-review/1","receipts":[null]}',
                    valid.replace('{', '{"receipts":[],', 1),
                    valid.replace('"path":', '"approved": false, "path":'),
                    valid.replace('"schema":', '"active": false, "schema":')]:
            with self.subTest(doc=doc):
                self.manifest.write_text(doc)
                with self.assertRaises(ValueError):
                    self.read()

    def test_linked_approvals_including_dangling_links_are_rejected(self):
        other = self.root / 'other.json'
        self.manifest.rename(other)
        self.manifest.symlink_to(other)
        with self.assertRaisesRegex(ValueError, 'link'):
            self.read()
        other.unlink()
        with self.assertRaisesRegex(ValueError, 'link'):
            self.read()

    def test_unknown_or_conflicting_trial_fields_block_review(self):
        first = self.trial['layouts'][0]
        for obj in (self.trial, first, first['samples'][0]):
            with patch.dict(obj, {'failed': True}):
                self.pin()
                with self.assertRaisesRegex(ValueError, 'fields'):
                    self.read()
        self.pin()
        self.path.write_text(self.path.read_text().replace('"quality":', '"quality":false,"quality":', 1))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            evidence.qualify(self.root, self.name, self.registry, self.resolved)

    def test_nonportable_receipt_names_rejected_even_if_present(self):
        for name in ('bad\\path.json', 'bad:stream.json', 'bad\npath.json', 'bad?.json'):
            with self.subTest(name=name):
                path = self.path.with_name(name)
                path.write_bytes(self.path.read_bytes())
                with self.assertRaisesRegex(ValueError, 'relative'):
                    evidence.receipt_path(self.root, path.relative_to(self.root).as_posix())
