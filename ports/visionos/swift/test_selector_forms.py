import unittest

from selector_forms import renamed


class ImportedAliases(unittest.TestCase):
    def test_ambiguous_subclass_factory_must_retain_its_exact_declaration(self):
        from selector_forms import unavailable_imports
        owner = 'c:objc(cs)AVFragmentedAsset'
        key = owner + '(cm)fragmentedAssetWithURL:options:::SYNTHESIZED::' + owner
        decl = 'convenience init(URL: URL, options: [String : Any]? = nil)'
        row = dict(id=key, declaration=decl)
        self.assertEqual(unavailable_imports('AVFoundation', [row]), {key: 'ambiguous-swift-import'})
        with self.assertRaises(ValueError):
            unavailable_imports('AVFoundation', [dict(row, declaration=decl.replace('URL:', 'url:'))])


    def test_keep_current_spelling_and_unrelated_synthesized_apis(self):
        owner = "c:objc(cs)Example"
        selector = owner + "(im)initWithURL:"
        current = dict(id=selector, name="Example.init(url:)", path=["Example", "init(url:)"],
                       kind="init", status="available", parameters=["URL"])
        legacy = dict(current, id=selector + "::SYNTHESIZED::" + owner, name="Example.init(URL:)")
        factory = dict(legacy, id=owner + "(cm)exampleWithURL:::SYNTHESIZED::" + owner)
        inherited = dict(legacy, id=selector + "::SYNTHESIZED::c:objc(cs)Other")
        self.assertEqual(renamed([legacy, inherited, factory, current]),
                         {legacy["id"]: selector, factory["id"]: selector})
        self.assertFalse(renamed([legacy, dict(current, status="unavailable")]))
        self.assertFalse(renamed([current, dict(legacy, name=current["name"])]))
        self.assertFalse(renamed([current, dict(factory, parameters=["String"])]))
        another = dict(current, id=owner + "(im)initWithLocation:", name="Example.init(location:)")
        self.assertFalse(renamed([current, factory, another]))

    def test_legacy_url_constructors_are_checked_individually(self):
        from selector_forms import obsolete_factories
        rows = []
        for owner, factory in [('NSMutableArray', 'array'), ('NSMutableDictionary', 'dictionary')]:
            rows.append(dict(id=f'c:objc(cs){owner}(cm){factory}WithContentsOfURL:::SYNTHESIZED::c:objc(cs){owner}',
                             name=owner+'.init(contentsOfURL:)', kind='init', parameters=['URL']))
        self.assertEqual(obsolete_factories(rows), {r['id'] for r in rows})
        for replacement in ([], [rows[1], rows[1]], [dict(rows[1], parameters=['String'])],
                            [dict(rows[1], name='NSMutableDictionary.init(contentsOf:)')]):
            with self.assertRaisesRegex(ValueError, 'NSMutableDictionary'):
                obsolete_factories([rows[0]] + replacement)

    def test_inout_date_uses_swift_value_storage(self):
        from emit import qualify_platform_types
        row = dict(parameters=['Date', 'Double'], name='Date.+=(_:_:)', result='Void')
        self.assertEqual(qualify_platform_types(row, 'Foundation')['parameters'], ['Date', 'Double'])
        self.assertEqual(qualify_platform_types(row, 'UIKit')['parameters'], ['Foundation.Date', 'Double'])

    def test_foundation_method_after_argument_label_expansion(self):
        from emit import projected_method
        props = {('Date', 'TimeZoneSeparator')}
        self.assertEqual(projected_method('Date', 'TimeZoneSeparator', props), 'WithTimeZoneSeparator')
        self.assertEqual(projected_method('Other', 'TimeZoneSeparator', props), 'TimeZoneSeparator')
        self.assertEqual(projected_method('NSProxy', 'Finalize', props), 'FinalizeNative')
        self.assertEqual(projected_method('OutputFilter', 'Finalize', ()), 'FinalizeNative')
