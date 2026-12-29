"""Check public GitHub source credits without changing any reference checkout.

Checks this repository by default. Explicit paths allow read-only comparisons.
--offline checks coverage, default queries GitHub, --refresh updates only the
observed head columns on successful lookups. A review pin never moves here.
"""
import argparse
import concurrent.futures
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SLUG = r'[\w.-]+/[\w.-]+'
SOURCE = re.compile(r'(?:https?://|git@)github\.com[/:](' + SLUG + ')', re.I | re.ASCII)
ENTRY = re.compile(r'^\| \[(' + SLUG + r')\]\(https://github\.com/\1\) \| (.*?) \| (.*?) \| (.*?) \|$', re.ASCII)
IGNORE = {'example/project', 'en/code-security'}
MARKER = '## Upstream watch'


def discover(root):
    files = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    names = set()
    for f in files:
        path = root / f
        if not f or path.is_symlink() or not path.is_file():
            continue
        if path.suffix not in {'.md','.sh','.py','.toml','.yml','.yaml','.json','.rs','.cpp','.c','.txt'} and 'Dockerfile' not in path.name:
            continue
        if path.name.endswith('lock.json') or path.stat().st_size > 2_000_000:
            continue
        body = path.read_text(errors='replace')
        if f == 'EXTERNAL_REPOS.md':
            body = body.partition(MARKER)[0]
        for token in SOURCE.findall(body):
            name = token.rstrip('.').removesuffix('.git').lower()
            if name not in IGNORE and not name.startswith('bigbertharig/'):
                names.add(name)
    return names


def head(name):
    # Query only reviewed entries, never arbitrary URLs extracted from files.
    try:
        data = subprocess.check_output(['git', '-c', 'credential.interactive=false',
            'ls-remote', '--symref', f'https://github.com/{name}.git', 'HEAD'],
            text=True, timeout=15, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except (subprocess.SubprocessError, OSError):
        return None
    match = re.fullmatch(r'ref: refs/heads/([\w./-]+)\s+HEAD\s+([0-9a-f]{40})\s+HEAD\s*', data)
    if not match:
        return None
    branch, sha = match.groups()
    return f'[{branch} {sha[:12]}](https://github.com/{name}/commit/{sha})'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roots', nargs='*', type=Path)
    opts = parser.add_mutually_exclusive_group()
    opts.add_argument('--offline', action='store_true')
    opts.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    roots = args.roots or [ROOT]
    if args.refresh and any(root.resolve() != ROOT for root in roots):
        parser.error('--refresh only updates this repository')
    plans = {}
    names = set()
    status = 0
    for root in roots:
        path = root/'EXTERNAL_REPOS.md'
        body = path.read_text(encoding='utf-8')
        if body.count(MARKER) != 1:
            raise ValueError(f'expected one watch section in {path}')
        records = [m.groups() for line in body.partition(MARKER)[2].splitlines() if (m:=ENTRY.fullmatch(line))]
        keys = {r[0].lower() for r in records}
        if not keys or len(keys)!=len(records):
            raise ValueError(f'missing or duplicate entries in {path}')
        missing = sorted(discover(root)-keys)
        print(root.name,len(records),'tracked, uncovered',missing,flush=True)
        if missing:
            status = 1
        plans[path] = (body, records)
        names.update(r[0] for r in records)
    if args.offline:
        return status
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        ordered = sorted(names)
        heads = dict(zip(ordered, pool.map(head, ordered)))
    today = datetime.now(timezone.utc).date().isoformat()
    for path,(body,records) in plans.items():
        original = body
        for name,role,previous,stamp in records:
            latest = heads[name]
            if not latest:
                print('unresolved',name)
                status = 1
                continue
            if latest != previous:
                print(path.parent.name,name,previous.split(']')[0],'=>',latest.split(']')[0])
                if not args.refresh:
                    status = 1
            if args.refresh:
                prefix = f'| [{name}](https://github.com/{name}) | {role} | '
                body = body.replace(prefix+f'{previous} | {stamp} |', prefix+f'{latest} | {today} |')
        if body != original:
            if path.read_text(encoding='utf-8')!=original:
                raise RuntimeError(f'concurrent edit: {path}')
            path.write_text(body, encoding='utf-8')
    print(len(names),'distinct sources,',sum(v is None for v in heads.values()),'unresolved')
    return status


if __name__ == '__main__':
    raise SystemExit(main())
