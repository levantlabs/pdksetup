#!/usr/bin/env python3
"""Refuse to publish anything that carries a secret, a personal identity or a private name.

Scans every tracked file (contents, file names, PNG/JPEG text metadata) and,
with --history, every commit, file version and annotated tag reachable from
HEAD and the tags -- i.e. what is or will be published. Run it on the repo
(`python3 scripts/scan_release.py . --history`) or on an unpacked sdist/wheel
(`python3 scripts/scan_release.py DIR`).

Exit 0: clean; 1: findings; 2: invalid configuration; 3: UNARMED.

Private configuration (never committed): RELEASE_PRIVATE_NAMES (names that
must never appear) and RELEASE_IDENTITIES (allowed `Name <email>` commit
identities, separated by ';' or newlines). Each is read from the environment,
else from a gitignored, untracked `.release-remote` file in the repo. Without
a private-name list the scan refuses to run (UNARMED); an explicitly empty
RELEASE_PRIVATE_NAMES arms an empty list. Findings never print the matched
text, so a failing run doesn't reveal what it found or what it looked for.

Adapted from an MIT-licensed release scanner, copyright Levant Labs.
"""
import argparse
import getpass
import os
import re
import socket
import struct
import subprocess
import zlib
from pathlib import Path

CONFIG_BASENAME = '.release-remote'
CONFIG_VARS = ('RELEASE_PRIVATE_NAMES', 'RELEASE_IDENTITIES')

# Commits reachable from this one (v0.3.0) predate the no-AI-attribution rule;
# their Co-Authored-By trailers are already public and accepted as history.
HISTORICAL_CUTOFF = 'ea99348af60e30d36678a867479d7317a2ca8da2'
HISTORICAL_RULES = {'ai-attribution', 'email'}
HISTORICAL_EMAIL = re.compile(r'^noreply@anthropic\.com$', re.I)

# GitHub's committer for merges made in the web UI.
GITHUB_COMMITTER = 'GitHub <noreply@github.com>'

GENERIC = {'admin', 'build', 'builder', 'ci', 'dev', 'docker', 'git', 'guest',
           'home', 'me', 'node', 'root', 'runner', 'test', 'ubuntu', 'user',
           'users', 'vagrant', 'you', 'localhost'}

# Each exception applies to the matched text only and carries an auditable reason.
ALLOWLIST = [
    ('email', r'@example\.(?:com|net|org)$', 'Reserved documentation domains.'),
    ('email', r'@(?:[A-Za-z0-9-]+\.)*(?:invalid|test|example|localhost)$',
     'Reserved test domains, not deliverable mailboxes.'),
    ('email', r'^git@github\.com$', 'Generic SSH clone syntax, not a person.'),
    ('email', r'^info@levant-labs\.com$', 'Public company contact (LICENSE, package metadata).'),
    ('email', r'^noreply@github\.com$', 'GitHub system address.'),
    ('email', r'^[0-9]+\+[A-Za-z0-9-]+@users\.noreply\.github\.com$',
     "GitHub's privacy-preserving address, used in squash-merge co-author lines."),
    ('home-path', r'^/(?:home|Users)/(?:user|you)$', 'Generic documented account placeholder.'),
    ('derived-identity', r'^levantlabs$',
     "Public GitHub org name, which is also the maintainer's hostname."),
]

PATTERNS = [
    ('private-key', r'-----BEGIN(?: [A-Z0-9]+)* PRIVATE KEY-----'),
    ('api-key', r'\bsk-[A-Za-z0-9_-]{20,}'),
    ('access-token', r'\bgh[pousr]_[A-Za-z0-9]{20,}'),
    ('fine-grained-token', r'\bgithub_pat_[A-Za-z0-9_]{20,}'),
    ('pypi-token', r'\bpypi-[A-Za-z0-9_-]{20,}'),
    ('cloud-key', r'\bAKIA[0-9A-Z]{16}\b'),
    ('service-token', r'\bxox[baprs]-[A-Za-z0-9-]{10,}'),
    ('bearer-token', r'\bBearer\s+[A-Za-z0-9._~+/=-]{16,}'),
    ('secret-assignment', r'''\b(?:api[-_]?key|secret|passwd|password|access[-_]?key|auth[-_]?token|client[-_]?secret|private[-_]?key)\b\s*["']?\s*[:=]\s*["'][^"'\s]{8,}["']'''),
    ('home-path', r'/(?:home|Users)/[A-Za-z0-9._][A-Za-z0-9._-]*'),
    ('email', r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
    ('private-ipv4', r'(?<![\d.])(?:10\.(?:25[0-5]|2[0-4]\d|1?\d?\d)|172\.(?:1[6-9]|2\d|3[01])|192\.168)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){2}(?!\.?\d)'),
    # AI-assistant attribution: trailers, footers, session links. The pieces are
    # split so this file doesn't match its own rule.
    ('ai-attribution', r'co-authored' r'-by:[^\n]*(?:claude|anthropic)'
                       r'|generated with \[?claude|claude' r'\.ai/code'),
]


def git(root, *args):
    proc = subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=False)
    if proc.returncode:
        raise ValueError('Git operation failed: ' + args[0])
    return proc.stdout


def config(root, key):
    try:
        return git(root, 'config', '--get', key).decode().strip()
    except ValueError:
        return ''


def main_worktree(root):
    try:
        raw = git(root, 'rev-parse', '--git-common-dir').decode().strip()
        return (root / raw).resolve().parent
    except ValueError:
        return None


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value.split('#', 1)[0].strip()


def load_config(root):
    """{var: value or None}: environment first, then a private .release-remote."""
    values = {var: os.environ.get(var) for var in CONFIG_VARS}
    if all(v is not None for v in values.values()):
        return values
    seen = set()
    for base in (root, Path(__file__).resolve().parents[1]):
        for directory in (base, main_worktree(base)):
            if directory is None or directory in seen:
                continue
            seen.add(directory)
            path = directory / CONFIG_BASENAME
            if not path.exists():
                continue
            if path.is_symlink():
                raise ValueError('private config must not be a symlink')
            # Refuse config that could enter a commit or an archive.
            tracked = git(directory, 'ls-files', '-z', '--', CONFIG_BASENAME)
            ignored = subprocess.run(['git', '-C', str(directory), 'check-ignore', '-q',
                                      CONFIG_BASENAME], check=False).returncode == 0
            if tracked or not ignored:
                raise ValueError('private config must be untracked and gitignored')
            text = path.read_text(encoding='utf-8')
            for var in CONFIG_VARS:
                found = re.findall(r'^\s*(?:export\s+)?' + var + r'\s*=\s*(.*?)\s*$', text, re.M)
                if values[var] is None and found:
                    values[var] = _unquote(found[-1])
            return values
    return values


def literal(term):
    return re.compile(r'(?<![A-Za-z0-9])' + re.escape(term) + r'(?![A-Za-z0-9])', re.I)


def rules(root, names):
    result = [(name, re.compile(pattern, re.I)) for name, pattern in PATTERNS]
    candidates = [getpass.getuser(), os.environ.get('USER', ''), Path.home().name]
    full_name = config(root, 'user.name')
    candidates.extend([full_name, config(root, 'user.email')])
    candidates.extend(p for p in re.split(r'[\s-]+', full_name)
                      if len(p) >= 5 and re.fullmatch(r"[A-Za-z][A-Za-z'-]+", p))
    host = socket.gethostname()
    candidates.extend([host, host.split('.')[0]])
    result.extend(('derived-identity', literal(p)) for p in sorted(set(candidates))
                  if len(p) >= 5 and p.casefold() not in GENERIC)
    result.extend(('private-name', literal(n)) for n in names if n)
    return result


def allowed(rule, text):
    return any(r == rule and reason.strip() and re.search(pattern, text, re.I)
               for r, pattern, reason in ALLOWLIST)


def check_text(label, text, patterns, historical=False):
    out = []
    for name, pattern in patterns:
        for match in pattern.finditer(text):
            value = match.group()
            if allowed(name, value):
                continue
            if historical and name in HISTORICAL_RULES and (
                    name == 'ai-attribution' or HISTORICAL_EMAIL.search(value)):
                continue
            # Never print the matched value: it may be a secret or a private name.
            line = text.count('\n', 0, match.start()) + 1
            out.append(f'{label}:{line}: {name}')
    return out


def image_metadata(data):
    """Decode compressed PNG text and EXIF strings as well as raw image bytes."""
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        offset = 8
        while offset < len(data):
            if offset + 12 > len(data):
                raise ValueError('truncated PNG metadata')
            length = struct.unpack('>I', data[offset:offset + 4])[0]
            kind = data[offset + 4:offset + 8]
            payload = data[offset + 8:offset + 8 + length]
            if offset + length + 12 > len(data):
                raise ValueError('truncated PNG chunk')
            if kind == b'zTXt':
                key, rest = payload.split(b'\0', 1)
                if rest[0] != 0:
                    raise ValueError('unsupported PNG compression')
                yield key + b'\0' + zlib.decompress(rest[1:])
            elif kind == b'iTXt':
                key, rest = payload.split(b'\0', 1)
                flag, method = rest[:2]
                language, translated, content = rest[2:].split(b'\0', 2)
                if method != 0 or flag not in (0, 1):
                    raise ValueError('unsupported PNG text encoding')
                yield key + b'\0' + language + b'\0' + translated + b'\0' + (
                    zlib.decompress(content) if flag else content)
            elif kind in (b'tEXt', b'eXIf'):
                yield payload
            offset += length + 12
    if data.startswith(b'\xff\xd8') or b'Exif\0\0' in data:
        # EXIF strings may be UTF-16. Decode both byte orders without guessing.
        for offset in (0, 1):
            for encoding in ('utf-16-le', 'utf-16-be'):
                yield data[offset:].decode(encoding, errors='replace').encode('utf-8')


def check_data(label, data, patterns):
    findings = check_text(label + ' [filename]', label, patterns)
    # Binary files are included: their printable strings are still scanned.
    findings.extend(check_text(label, data.decode('utf-8', errors='replace'), patterns))
    for meta in image_metadata(data):
        findings.extend(check_text(label + ' [metadata]', meta.decode('utf-8', errors='replace'), patterns))
        findings.extend(check_text(label + ' [metadata]', meta.decode('latin-1'), patterns))
    return findings


def shipping_paths(root):
    """Tracked files of a repo root, or every file of a plain directory."""
    try:
        top = Path(git(root, 'rev-parse', '--show-toplevel').decode().strip()).resolve()
    except ValueError:
        top = None
    if top == root.resolve():
        return [p for p in git(root, 'ls-files', '-z').decode().split('\0') if p]
    walked = [p for p in root.rglob('*') if '.git' not in p.relative_to(root).parts]
    if any(p.is_symlink() for p in walked):
        raise ValueError('nonregular shipping entry')
    return [p.relative_to(root).as_posix() for p in walked if p.is_file()]


def scan(root, patterns):
    out = []
    for rel in sorted(shipping_paths(root)):
        path = root / rel
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing or nonregular shipping file')
        out.extend(check_data(rel, path.read_bytes(), patterns))
    return out


def split_identities(raw, fields):
    """Identity header lines of a commit or tag object, and the text to scan.

    Identities are read only from the header, which ends at the first blank
    line; every message line is scanned as text, whatever word it starts with.
    """
    header, separator, message = raw.partition('\n\n')
    identities, clean = [], []
    for line in header.splitlines():
        if line.startswith(fields):
            identities.append(line.split(' ', 1)[1].rsplit(' ', 2)[0])
        else:
            clean.append(line)
    return identities, clean + ([''] if separator else []) + message.splitlines()


def parse_identities(raw):
    return {i.strip() for i in re.split(r'[;\n]', raw or '') if i.strip()}


def historical_commits(root):
    try:
        return set(git(root, 'rev-list', HISTORICAL_CUTOFF).decode().split())
    except ValueError:
        return set()  # cutoff not in this clone: nothing is exempt


def scan_history(root, patterns, identities):
    if not identities:
        raise ValueError('history checks require RELEASE_IDENTITIES')
    historical = historical_commits(root)
    findings, seen = [], set()
    # What is or will be published: HEAD and the tags (not local-only branches).
    for commit in git(root, 'rev-list', 'HEAD', '--tags').decode().split():
        raw = git(root, 'cat-file', 'commit', commit).decode(errors='replace')
        found, clean = split_identities(raw, ('author ', 'committer '))
        for kind, identity in zip(('author', 'committer'), found):
            if identity not in identities and not (kind == 'committer' and identity == GITHUB_COMMITTER):
                findings.append(f'{commit[:12]}: {kind} outside allowlist')
        findings.extend(check_text(commit[:12] + ' [commit]', '\n'.join(clean), patterns,
                                   historical=commit in historical))
        for entry in git(root, 'ls-tree', '-rz', commit).split(b'\0'):
            if not entry:
                continue
            header, path = entry.split(b'\t', 1)
            mode, kind, oid = header.decode().split()
            rel = path.decode()
            findings.extend(check_text(commit[:12] + ' [filename]', rel, patterns))
            if kind != 'blob' or mode not in ('100644', '100755'):
                raise ValueError('nonregular history entry')
            if (oid, rel) not in seen:
                seen.add((oid, rel))
                findings.extend(check_data(commit[:12] + ':' + rel, git(root, 'cat-file', 'blob', oid), patterns))
    # Annotated tags carry their own messages and identities.
    for ref in git(root, 'for-each-ref', '--format=%(objecttype) %(objectname) %(refname)', 'refs/tags').decode().splitlines():
        kind, oid, refname = ref.split()
        findings.extend(check_text('[ref]', refname, patterns))
        if kind == 'tag':
            text = git(root, 'cat-file', 'tag', oid).decode(errors='replace')
            found, clean = split_identities(text, ('tagger ',))
            for identity in found:
                if identity not in identities:
                    findings.append(f'[tag] {refname}: tagger outside allowlist')
            findings.extend(check_text(f'[tag] {refname}', '\n'.join(clean), patterns))
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root', type=Path, nargs='?', default=Path.cwd())
    parser.add_argument('--history', action='store_true',
                        help='also scan commits, file versions and tags reachable from HEAD and the tags')
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error('root must be a directory')
    try:
        cfg = load_config(root)
        if cfg['RELEASE_PRIVATE_NAMES'] is None:
            print('UNARMED: no private-name configuration found '
                  '(set RELEASE_PRIVATE_NAMES or create a gitignored .release-remote)')
            return 3
        names = [n for n in re.split(r'[\s,]+', cfg['RELEASE_PRIVATE_NAMES'].strip()) if n]
        patterns = rules(root, names)
        findings = scan(root, patterns)
        if args.history:
            findings.extend(scan_history(root, patterns, parse_identities(cfg['RELEASE_IDENTITIES'])))
        for finding in sorted(set(findings)):
            print(finding)
        print(f'Release scan: {len(set(findings))} findings; '
              f'{len(names)} private names armed{"; history included" if args.history else ""}')
        return 1 if findings else 0
    except (OSError, ValueError, zlib.error, IndexError) as exc:
        print(f'Scan refused: {exc}')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
