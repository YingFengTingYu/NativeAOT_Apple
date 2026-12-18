import unittest

from entity_lists import PREFIX, select, verify_lists


class EntityListTests(unittest.TestCase):
    def test_default_and_protocol_are_distinct(self):
        req = dict(name='EntityCollection.append(_:)', id=PREFIX + '6appendyyAA0C0CF',
                   declaration='mutating func append(_ entity: Entity)', status='available', kind='method')
        default = dict(req, id=PREFIX + 'AAE6appendyyAA0C0CF')
        for mode, expected in [(False, req), (True, default)]:
            self.assertEqual(select([req, default], mode, 'append(_:)', 'append(_ entity: Entity)'), expected)
            with self.assertRaisesRegex(ValueError, 'declaration'):
                select([dict(expected, status='unavailable')], mode, 'append(_:)', 'append(_ entity: Entity)')

    def test_wrong_witness_and_unlinked_wrapper(self):
        record = dict(module='RealityKit', name='EntityCollection.remove(at:)', status='swift-wrapper',
                      id=PREFIX + '6remove2atySi_tF', imports={'call': {'entryPoint': 'test'}})
        sil = ' = witness_method $T, #EntityCollection.remove : <Self where Self : EntityCollection> (inout Self) -> (Int) -> (), %1'
        verify_lists({'test': sil}, {'test'}, [record])
        with self.assertRaisesRegex(ValueError, 'witness'):
            verify_lists({'test': sil.replace('Int', 'Entity')}, {'test'}, [record])
        with self.assertRaisesRegex(ValueError, 'Missing'):
            verify_lists({'test': sil}, {}, [record])

    def test_concrete_dispatch_requires_sdk_function(self):
        record = dict(module='RealityKit', name='EntityCollection.remove(_:)', status='swift-wrapper',
                      id=PREFIX + 'AAE6removeyyAA0C0CF', imports={'call': {'entryPoint': 'test'}})
        sil = ' = function_ref @$s17RealityFoundation16EntityCollectionPAAE6removeyy0A3Kit0C0CF : '
        verify_lists({'test': sil}, {'test'}, [record])
        with self.assertRaisesRegex(ValueError, 'implementation'):
            verify_lists({'test': sil.replace('remove', 'append')}, {'test'}, [record])
