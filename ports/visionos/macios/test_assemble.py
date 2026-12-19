from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from assemble import check_links, quickstart, read_files, sources, write_archive


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'bundle.zip'

    def test_allowlist_requires_every_path_exactly_once(self):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('example', b'code')
        self.assertEqual(read_files(self.path, {'example'}), {'example': b'code'})
        for expected in (set(), {'example', 'missing'}):
            with self.assertRaises(ValueError):
                read_files(self.path, expected)
        with ZipFile(self.path, 'a') as archive, self.assertWarns(UserWarning):
            archive.writestr('example', b'other code')
        with self.assertRaises(ValueError):
            read_files(self.path, {'example'})

    def test_reject_outdated_guide_or_target_framework(self):
        with ZipFile(self.path, 'w') as archive:
            archive.writestr('README.md', b'')
            archive.writestr('Reader/Program.cs', b'return;')
            archive.writestr('Reader/Welcome.txt', b'')
            archive.writestr('Reader/Reader.csproj',
                             '<Project><PropertyGroup><TargetFramework>netX-visionos</TargetFramework>'
                             '</PropertyGroup></Project>')
        files = sources(self.path, {'Reader': 'return;'}, 'netX-visionos')
        self.assertEqual(len(files), 4)
        for code, tfm in [('return 1;', 'netX-visionos'), ('return;', 'netX')]:
            with self.assertRaisesRegex(ValueError, 'Reader'):
                sources(self.path, {'Reader': code}, tfm)

    def test_quickstart_counts_restrictions_from_symbols(self):
        doc = dict(total=3, members={
            'sample': dict(targets=dict(device=dict(status='pending'))),
            'group': dict(targets=dict(device=dict(status='swift-wrapper', access=dict(kind='no-public-collection')))),
            'text': dict(targets=dict(device=dict(status='swift-wrapper', access=dict(kind='localized-action-keys')))),
        })
        text = quickstart(doc, 'workload', 'dotnet', 'platform', 'netX-visionos', ['device', 'simulator']).decode()
        self.assertIn('netX-visionos', text)
        self.assertIn('写入参数受限 | 1 |', text)
        self.assertIn('尚需补充绑定 | 1 |', text)
        self.assertIn('平台禁止调用 | 0 |', text)
        self.assertIn('合计 | 3 |', text)
        self.assertIn('dotnet publish examples/TextTransfer -c Release -r device -p:EnableCodeSigning=false', text)
        self.assertIn('dotnet build examples/TextTransfer -c Release -r simulator', text)

    def test_deterministic_contents_and_checksums(self):
        files = {'api/index.html': b'catalog', 'SDK.nupkg': b'package'}
        write_archive(self.path, files)
        initial = self.path.read_bytes()
        write_archive(self.path, dict(reversed(list(files.items()))))
        self.assertEqual(initial, self.path.read_bytes())
        with ZipFile(self.path) as archive:
            lines = archive.read('bundle/SHA256SUMS').decode().splitlines()
            expected = {name: sha256(data).hexdigest() for name, data in files.items()}
            self.assertEqual([expected[name] + '  ' + name for name in sorted(files)], lines)
            for name, data in files.items():
                self.assertEqual(archive.read('bundle/' + name), data)

    def test_every_local_markdown_link_resolves_in_archive(self):
        files = {'api/host/report.md': b'[link](../index.html#coverage) [local](#notes) [web](https://example.org)',
                 'api/index.html': b'index'}
        check_links(files)
        del files['api/index.html']
        with self.assertRaisesRegex(ValueError, 'report.md'):
            check_links(files)

    def test_failed_install_keeps_previous_bundle(self):
        self.path.write_bytes(b'old package')

        def failed_install(path):
            with ZipFile(path) as package:
                self.assertEqual(package.read('bundle/test'), b'data')
            raise ValueError('Installation failed')

        with self.assertRaisesRegex(ValueError, 'Installation failed'):
            write_archive(self.path, {'test': b'data'}, failed_install)
        self.assertEqual(self.path.read_bytes(), b'old package')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_unsafe_path_keeps_previous_archive(self):
        self.path.write_bytes(b'original')
        for name in ('', '../escape', '/tmp/other', 'a//b', '.\n', 'a\\b', 'SHA256SUMS'):
            with self.assertRaises(ValueError):
                write_archive(self.path, {name: b''})
            self.assertEqual(self.path.read_bytes(), b'original')
