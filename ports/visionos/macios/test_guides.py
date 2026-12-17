from pathlib import Path
from tempfile import TemporaryDirectory
import plistlib
import unittest
from zipfile import ZipFile

from check_guides import archive_guides, configure_project, examples, guide_projects, verify_volume
from check_toolbar import verify_interaction, verify_press, verify_scroll, write_test


class GuideTests(unittest.TestCase):
    def test_toggle_checks_native_state_and_both_callbacks(self):
        marker = 'SwiftUI switch 0 -> 1 -> 0 PASS'
        log = 'Show details=True\nShow details=False\n'
        self.assertTrue(verify_interaction('ToggleGuide', marker, log))
        self.assertFalse(verify_interaction('ToggleGuide', '', log))
        self.assertFalse(verify_interaction('ToggleGuide', marker, log * 2))
        self.assertFalse(verify_interaction('ToggleGuide', marker, 'Show details=True'))

    def test_uikit_counts_must_come_from_native_button_assertions(self):
        marker = 'UIKit C# template counter 0 -> 1 -> 2 PASS'
        self.assertTrue(verify_interaction('HelloVision', marker, ''))
        self.assertFalse(verify_interaction('HelloVision', 'Tapped Archive', marker))
        self.assertFalse(verify_interaction('ScrollGuide', marker, ''))
        self.assertFalse(verify_interaction('ToolbarGuide', marker, ''))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            write_test(root, 'org.example.counter', '1.0', 'HelloVision')
            source = (root / 'GuideTests.swift').read_text()
            self.assertIn('XCUIApplication(bundleIdentifier: "org.example.counter")', source)
            self.assertEqual(2, source.count('.tap()'))
            for label in ('Tap to count', 'Count 1', 'Count 2'):
                self.assertIn(f'app.buttons["{label}"]', source)
            self.assertLess(source.index('Count 2'), source.index(marker))

    def test_press_requires_a_full_cycle_and_exactly_one_action(self):
        idle = "Archive pressed=False\n"
        press = "Archive pressed=True\n"
        action = "Archive requested\n"
        self.assertTrue(verify_press(idle + idle + press + press + action + idle))
        for invalid in (idle + action + idle, press + action + idle, idle + press + action,
                        idle + press + idle, idle + press + action + action + idle):
            self.assertFalse(verify_press(invalid))

    def test_scroll_requires_an_initial_and_changed_range(self):
        start = 'Visible IDs 海松 · 青瓷 · 碧波\n'
        end = 'Visible IDs 朱砂 · 琥珀 · 金茶\n'
        self.assertTrue(verify_scroll(start + start + end))
        for invalid in (start, end, end + start, start + start, start + 'Visible IDs 海松 · 朱砂'):
            self.assertFalse(verify_scroll(invalid))

    def test_volumetric_guide_configures_swiftui_host_and_launch_role(self):
        code = 'return 0;\n'
        marker = '<!-- visionos-guide Knot Volumetric -->\n```csharp\n' + code + '```\n'
        self.assertEqual(examples(marker), {'Knot': code})
        _, role = guide_projects(marker)['Knot']
        with TemporaryDirectory() as work:
            project = Path(work) / 'Knot.csproj'
            source = '<Project><PropertyGroup><OutputType>Exe</OutputType></PropertyGroup></Project>'
            project.write_text(source)
            configure_project(project, None)
            self.assertEqual(project.read_text(), source)
            configure_project(project, role)
            self.assertIn('<VisionOSAppHost>SwiftUI</VisionOSAppHost>', project.read_text())
            self.assertIn('<VisionOSDefaultSceneRole>Volumetric</VisionOSDefaultSceneRole>', project.read_text())
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                configure_project(project, role)
        with self.assertRaises(ValueError):
            examples(marker.replace('Volumetric', 'Unknown'))

    def test_volume_requires_the_right_scene_and_temporary_identifier(self):
        with TemporaryDirectory() as work:
            app = Path(work)
            path = app / 'Info.plist'
            info = dict(CFBundleIdentifier='test')
            path.write_bytes(plistlib.dumps(info))
            with self.assertRaisesRegex(ValueError, 'launch role'):
                verify_volume(app)
            info['UIApplicationSceneManifest'] = {
                'UIApplicationPreferredDefaultSceneSessionRole': 'UIWindowSceneSessionRoleVolumetricApplication'}
            path.write_bytes(plistlib.dumps(info))
            verify_volume(app, 'test')
            with self.assertRaisesRegex(ValueError, 'temporary identifier'):
                verify_volume(app, 'other')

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
