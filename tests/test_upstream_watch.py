"""Exercise the upstream register offline with disposable source trees."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/integration'))
import upstream_watch as watch


def test_head_follows_default_branch(monkeypatch):
    sha = 'a' * 40
    monkeypatch.setattr(watch.subprocess, 'check_output',
                        lambda *a, **k: f'ref: refs/heads/trunk\tHEAD\n{sha}\tHEAD\n')
    assert watch.head('a/b') == f'[trunk {sha[:12]}](https://github.com/a/b/commit/{sha})'
    monkeypatch.setattr(watch.subprocess, 'check_output', lambda *a, **k: 'malformed')
    assert watch.head('a/b') is None


def test_refresh_preserves_pins_and_reports_uncovered_sources(tmp_path, monkeypatch):
    subprocess.run(['git','init','-q',str(tmp_path)], check=True)
    p = tmp_path/'EXTERNAL_REPOS.md'
    p.write_text('Reviewed abcdef1\n## Upstream watch\n'
                 '| [A/b](https://github.com/A/b) | design | old | ? |\n')
    note = tmp_path/'README.md'
    note.write_text('https://github.com/a/b.git')
    subprocess.run(['git','-C',str(tmp_path),'add','README.md','EXTERNAL_REPOS.md'], check=True)
    def run(*args):
        monkeypatch.setattr(sys,'argv',['watch',str(tmp_path),*args])
        return watch.main()
    original = p.read_text()
    monkeypatch.setattr(watch,'head',lambda name: None)
    assert run('--refresh') == 1 and p.read_text() == original
    monkeypatch.setattr(watch,'head',lambda name: 'new')
    assert run() == 1 and p.read_text() == original
    assert run('--refresh') == 0 and 'design | new |' in p.read_text()
    assert 'Reviewed abcdef1' in p.read_text()
    assert run() == 0
    note.write_text('https://github.com/a/unlisted/issues/1')
    assert run('--offline') == 1
