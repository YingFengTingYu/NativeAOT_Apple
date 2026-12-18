"""Small synthetic SDK graphs, independent of an Xcode install."""
from pathlib import Path
import tempfile
import unittest
from sdk_index import discover, index


def symbol(key, path, kind='swift.method', availability=(), **kwargs):
    return dict(identifier={'precise': key}, pathComponents=path.split('.'),
                kind={'identifier': kind}, availability=availability, accessLevel='public', **kwargs)


class IndexTests(unittest.TestCase):
    def test_public_mps_headers_include_reexports_without_hidden_peers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mps = root / 'System/Library/Frameworks/MetalPerformanceShaders.framework'
            public = mps / 'Headers/MetalPerformanceShaders.h'
            public.parent.mkdir(parents=True)
            public.write_text('#import <MPSCore/MPSCore.h>\\n')
            for name in ('MPSCore', 'MPSHidden'):
                folder = mps / 'Frameworks' / (name + '.framework') / 'Headers'
                folder.mkdir(parents=True)
                (folder / (name + '.h')).touch()
                (folder / (name + 'Types.h')).touch()
            names = [h.name for h in discover(root)['clang', 'MetalPerformanceShaders']]
            self.assertEqual(names, ['MetalPerformanceShaders.h', 'MPSCore.h', 'MPSCoreTypes.h'])

    def test_parent_versions_and_domains(self):
        base = symbol('type', 'Scene', 'swift.class', [
            dict(domain='iOS', isUnconditionallyUnavailable=True),
            dict(domain='visionOS', introduced=dict(major=2, minor=4))])
        call = symbol('method', 'Scene.open()')
        old = symbol('old', 'Scene.old()', availability=[dict(domain='xros', deprecated=dict(major=2))])
        unavailable = symbol('no', 'Scene.absent()', availability=[dict(isUnconditionallyUnavailable=True)])
        rows = index([call, old, unavailable, base], '1.0')
        self.assertEqual('introduced-later', rows['method']['status'])
        self.assertEqual('2.4.0', rows['method']['introduced'])
        self.assertEqual('deprecated', rows['old']['status'])
        self.assertEqual('unavailable', rows['no']['status'])
        self.assertEqual('available', index([base, call], '2.4')['method']['status'])

    def test_same_name_overloads_and_extensions(self):
        a = symbol('a', 'Scene.run()', swiftGenerics={'parameters': ['T']})
        b = symbol('b', 'Scene.run()')
        shared = symbol('a', 'View.run()')
        rows = index([a, b, shared, a, shared], '1')
        self.assertEqual({'a', 'b'}, set(rows))
        self.assertTrue(rows['a']['generic'])
        self.assertEqual(['View.run()'], [r['name'] for r in rows['a']['alternatives']])

    def test_sdk_discovery_includes_reexports(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in ['System/Library/Frameworks/Kit.framework/Modules/_Kit_X.swiftmodule',
                         'System/Library/SubFrameworks/Part.framework/Headers/Child',
                         'usr/lib/swift/Overlay.swiftmodule']:
                (root / name).mkdir(parents=True)
            header = root / 'System/Library/SubFrameworks/Part.framework/Headers/Child/Public.h'
            header.touch()
            self.assertEqual({('clang', 'Part'): [header], ('swift', '_Kit_X'): [],
                              ('swift', 'Overlay'): []}, discover(root))


if __name__ == '__main__':
    unittest.main()
