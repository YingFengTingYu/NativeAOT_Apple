import unittest
import app_storage as storage


class PreferenceTests(unittest.TestCase):
    def test_raw_and_primitive_initializers_are_distinct(self):
        optional = '(_ key: String, store: UserDefaults? = nil) where Value == '
        self.assertEqual(storage.plan('init' + optional + 'Int?'), ('Int', True))
        self.assertEqual(storage.plan('init<R>' + optional + 'R?, R : RawRepresentable, R.RawValue == Int'),
                         ('RawInt', True))
        self.assertIsNone(storage.plan('init' + optional + 'Float?'))
        self.assertIsNone(storage.plan('init(_ key: String) where Value == Bool?'))

    def test_scene_initializers_cannot_select_a_preferences_store(self):
        declaration = 'init(_ key: String) where Value == Bool?'
        self.assertEqual(storage.plan(declaration, scene=True), ('Bool', True))
        self.assertIsNone(storage.plan(declaration.replace('String)', 'String, store: UserDefaults? = nil)'), scene=True))
        self.assertIsNone(storage.plan('init(_ key: String) where Value == Float?', scene=True))
        usr = 's:7SwiftUI12SceneStorageV12wrappedValuexvp'
        self.assertEqual(storage.target(usr, 'set'), '$s7SwiftUI12SceneStorageV12wrappedValuexvs')

    def test_exact_allocator_and_binary_evidence(self):
        usr = 's:7SwiftUI10AppStorageV12wrappedValue_5storeACySiGSi_SSSo14NSUserDefaultsCSgtcSiRszlufc'
        row = dict(id=usr, preference='StoredInt.Open', imports={'call': {'entryPoint': 'entry'}})
        body = '  %8 = function_ref @$s' + usr[2:-1] + 'C : $@convention(method)'
        self.assertEqual(len(storage.audit({'entry': body}, {'entry'}, [row])), 1)
        for wrong in ('', body.replace('SiG', 'SSG'), body + body):
            with self.assertRaises(ValueError):
                storage.audit({'entry': wrong}, {'entry'}, [row])
        with self.assertRaises(ValueError):
            storage.audit({'entry': body}, set(), [row])

    def test_property_requires_both_getter_and_setter(self):
        usr = 's:7SwiftUI10AppStorageV12wrappedValuexvp'
        key = 'SwiftUI:' + usr
        record = dict(name='AppStorage.wrappedValue', managed='SwiftBindings.SwiftUI.StoredBool.Value',
                      imports={role: dict(entryPoint=role) for role in ('get', 'set')})
        source = dict(declaration='var wrappedValue: Value { get nonmutating set }',
                      preferenceCalls={role: dict(entryPoint=role, target=storage.target(usr, role))
                                       for role in record['imports']})
        storage.verify({key: record}, {key: source})
        del source['preferenceCalls']['set']
        with self.assertRaises(ValueError):
            storage.verify({key: record}, {key: source})
