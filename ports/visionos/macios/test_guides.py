from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from check_guides import archive_guides, examples


class GuideTests(unittest.TestCase):
    def test_only_marked_programs_publish(self):
        code = '```csharp\nConsole.WriteLine("示例");\n```\n'
        text = code + '<!-- visionos-guide Reading -->\n' + code + code
        self.assertEqual(examples(text), {'Reading': 'Console.WriteLine("示例");\n'})

    def test_invalid_or_ambiguous_guide_fails(self):
        sample = '<!-- visionos-guide Test -->\n```csharp\nreturn 0;\n```\n'
        for text in ('', sample.replace('Test', '../Test'), sample.replace('csharp', 'swift'),
                     sample.rstrip('`\n'), sample + sample.replace('Test', 'TEST')):
            with self.assertRaises(ValueError):
                examples(text)

    def test_archive_only_contains_rebuildable_inputs_and_rejects_stale_sources(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            project = root / 'Reader'
            project.mkdir()
            code = 'Console.WriteLine("上海");\n'
            snippets = {'Reader': code}
            (project / 'Program.cs').write_text(code)
            (project / 'Welcome.txt').write_text('资源')
            (project / 'Reader.csproj').write_text('<TargetFramework>netX-visionos</TargetFramework>')
            (project / 'unrelated').write_text('ignored')
            (project / 'bin').mkdir()
            (project / 'bin/program.dll').write_bytes(b'build product')
            out = root / 'out/example.zip'

            def write(tfm='netX-visionos'):
                archive_guides(root, snippets, out, tfm, ['test-device', 'test-simulator'])

            write()
            first = out.read_bytes()
            with ZipFile(out) as archive:
                self.assertEqual(set(archive.namelist()), {
                    'README.md', 'Reader/Program.cs', 'Reader/Reader.csproj', 'Reader/Welcome.txt'})
                self.assertEqual(archive.read('Reader/Program.cs'), code.encode())
                self.assertIn(b'dotnet publish Reader -c Release -r test-simulator', archive.read('README.md'))
            write()
            self.assertEqual(first, out.read_bytes())
            with self.assertRaisesRegex(ValueError, 'target framework'):
                write('other')
            (project / 'Program.cs').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'Guide changed'):
                write()
            self.assertEqual(first, out.read_bytes())
