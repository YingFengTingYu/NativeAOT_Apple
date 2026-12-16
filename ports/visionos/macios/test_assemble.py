from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from assemble import read_files, sources, write_archive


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

    def test_unsafe_path_keeps_previous_archive(self):
        self.path.write_bytes(b'original')
        for name in ('', '../escape', '/tmp/other', 'a//b', '.\n', 'a\\b', 'SHA256SUMS'):
            with self.assertRaises(ValueError):
                write_archive(self.path, {name: b''})
            self.assertEqual(self.path.read_bytes(), b'original')
