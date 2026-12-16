#!/usr/bin/env python3
"""Reproduce the macios experiment on its .NET 11 base without publishing an upstream fork."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PATCH = HERE / 'visionos.patch'
RECORD = HERE / 'source.json'


def git(repo, *args, index=None, data=None):
    env = os.environ.copy()
    if index is not None:
        env['GIT_INDEX_FILE'] = str(index)
    return subprocess.run(['git', '-C', repo, *args], env=env, input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def revision(repo, ref):
    return git(repo, 'rev-parse', '--verify', ref).decode().strip()


def check(repo, record, patch):
    if hashlib.sha256(patch).hexdigest() != record['sha256']:
        raise ValueError('Patch checksum mismatch')
    # Compare the entire reconstructed tree, including modes and unchanged
    # upstream files. Leave the caller's index, worktree and refs untouched.
    with tempfile.TemporaryDirectory() as folder:
        index = Path(folder) / 'index'
        git(repo, 'read-tree', record['base'], index=index)
        git(repo, 'apply', '--cached', '--whitespace=error', '-', data=patch, index=index)
        tree = git(repo, 'write-tree', index=index).decode().strip()
        if tree != record['tree']:
            raise ValueError('Reconstructed tree disagrees with the tested source')
        manifest = json.loads(git(repo, 'show', ':visionos/manifest.json', index=index))
        if manifest['maciosCommit'] != record['base']:
            raise ValueError('The SDK build configuration uses a different macios base')
        print('Verified macios tree', tree)


def export(repo):
    head = revision(repo, 'HEAD')
    base = json.loads(git(repo, 'show', head + ':visionos/manifest.json'))['maciosCommit']
    git(repo, 'merge-base', '--is-ancestor', base, head)
    patch = git(repo, '-c', 'diff.suppressBlankEmpty=true', 'diff', '--binary', '--full-index',
                '--no-ext-diff', '--no-textconv', '--no-renames', '--no-color', base, head, '--')
    record = dict(base=base, revision=head, tree=revision(repo, head + '^{tree}'),
                  sha256=hashlib.sha256(patch).hexdigest())
    check(repo, record, patch)
    PATCH.write_bytes(patch)
    RECORD.write_text(json.dumps(record, indent=2) + '\n')
    notice = git(repo, 'show', head + ':LICENSE').decode().splitlines()
    (HERE / 'LICENSE.macios').write_text('\n'.join(line.rstrip() for line in notice) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['verify', 'export', 'restore'])
    parser.add_argument('repo', type=Path, help='macios checkout or a new directory for restore')
    args = parser.parse_args()
    repo = args.repo.resolve()
    if args.action == 'export':
        export(repo)
        return
    record, patch = json.loads(RECORD.read_text()), PATCH.read_bytes()
    if args.action == 'restore':
        if repo.exists():
            raise SystemExit('Choose a new directory for the macios source.')
        repo.mkdir(parents=True)
        git(repo, 'init', '-q', '-b', 'codex/visionos')
        git(repo, 'remote', 'add', 'upstream', 'https://github.com/dotnet/macios.git')
        git(repo, 'fetch', '--depth=1', '--no-tags', 'upstream', record['base'])
        git(repo, 'switch', '-c', 'codex/visionos', 'FETCH_HEAD')
    check(repo, record, patch)
    if args.action == 'restore':
        git(repo, 'apply', '--index', '--whitespace=error', '-', data=patch)
        if git(repo, 'write-tree').decode().strip() != record['tree']:
            raise ValueError('Unexpected index after applying the SDK changes')
        print('Ready to build', repo / 'visionos')


if __name__ == '__main__':
    main()
