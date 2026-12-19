"""Exercise bundle staging without a signing identity or a NativeAOT compiler."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apple'))
import bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.app = self.root / 'Test.app'
        self.app.mkdir()
        self.ipa = self.root / 'Test.ipa'

    def test_late_archive_failure_restores_existing_outputs(self):
        stage = self.root / 'stage'
        stage.mkdir()
        candidate = stage / self.app.name
        candidate.mkdir()
        (self.app / 'Test').write_bytes(b'old executable')
        (candidate / 'Test').write_bytes(b'new executable')
        self.ipa.write_bytes(b'old archive')
        symbols = self.root / 'Test.app.dSYM'
        debug = stage / symbols.name
        debug.mkdir()
        with self.assertRaises(FileNotFoundError):
            bundle.commit_outputs([(candidate, self.app), (debug, symbols), (stage / 'missing', self.ipa)])
        self.assertEqual((self.app / 'Test').read_bytes(), b'old executable')
        self.assertEqual(self.ipa.read_bytes(), b'old archive')
        self.assertFalse(symbols.exists())
        self.assertEqual((candidate / 'Test').read_bytes(), b'new executable')

    def test_profile_signing_arguments_and_package_contents(self):
        profile = self.root / 'Test.mobileprovision'
        profile.write_bytes(b'profile fixture')
        entitlements = self.root / 'Test.plist'
        entitlements.write_bytes(b'entitlements fixture')
        (self.app / 'Test').write_bytes(b'executable')
        with patch.object(bundle, 'run') as run:
            bundle.sign_bundle(self.app, 'test identity', profile, entitlements)
            self.assertEqual(run.call_args_list[0].args, (
                'codesign', '--force', '--sign', 'test identity', '--entitlements', entitlements, self.app))
            self.assertEqual(run.call_args_list[1].args, ('codesign', '--verify', '--strict', self.app))
        signature = self.app / '_CodeSignature' / 'CodeResources'
        signature.parent.mkdir()
        signature.write_bytes(b'signature fixture')
        bundle.write_ipa(self.app, self.ipa, None)
        with ZipFile(self.ipa) as archive:
            self.assertEqual(archive.read('Payload/Test.app/embedded.mobileprovision'), profile.read_bytes())
            self.assertEqual(archive.read('Payload/Test.app/_CodeSignature/CodeResources'), signature.read_bytes())
            self.assertNotIn('Test.plist', archive.namelist())


if __name__ == '__main__':
    unittest.main()
