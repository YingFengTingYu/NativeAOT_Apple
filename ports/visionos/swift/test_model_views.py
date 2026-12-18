import unittest
import model_views


class ModelTests(unittest.TestCase):
    def test_model_placeholder_shapes(self):
        name = 'Model3D.init(url:content:placeholder:)'
        decl = ('nonisolated init<Model, Placeholder>(url: URL, @ViewBuilder content: @escaping (ResolvedModel3D) -> Model, '
                '@ViewBuilder placeholder: @escaping () -> Placeholder) where Content == '
                'Model3DPlaceholderContent<Model, Placeholder>, Model : View, Placeholder : View')
        args = ['URL', '(ResolvedModel3D) -> Model', '() -> Placeholder']
        method, spec, _, _ = model_views.plan(name, decl, args)
        self.assertEqual((method, spec), ('FromUrlContent', {'Model': 'AnyView', 'Placeholder': 'AnyView'}))
        for changed in (decl.replace('@escaping ', ''), decl.replace('ViewBuilder', 'UnknownBuilder'),
                        decl.replace('ResolvedModel3D', 'Model3DPhase'), decl.replace('URL', 'String')):
            self.assertIsNone(model_views.plan(name, changed, args))
        self.assertIsNone(model_views.plan(name, decl, args[::-1]))
        self.assertIsNone(model_views.plan(name.replace('url', 'named'), decl, args))

    def test_catalog_phase_preserves_dictionary_and_transaction(self):
        name = 'Model3D.init(from:configurations:transaction:content:)'
        decl = ('nonisolated init(from catalog: Entity.ConfigurationCatalog, configurations: [String : String]? = nil, '
                'transaction: Transaction = Transaction(), @ViewBuilder content: @escaping (Model3DPhase) -> Content)')
        args = ['Entity.ConfigurationCatalog', '[String : String]?', 'Transaction', '(Model3DPhase) -> Content']
        method, spec, _, _ = model_views.plan(name, decl, args)
        self.assertEqual((method, spec), ('FromCatalogPhase', {'Content': 'AnyView'}))
        self.assertIsNone(model_views.plan(name, decl.replace('String]?', 'String]'), args))
        self.assertIsNone(model_views.plan(name, decl, args[:-1]))

    def test_asset_is_already_loaded(self):
        name = 'Model3D.init(asset:content:)'
        decl = ('nonisolated init<Model>(asset: Model3DAsset, @ViewBuilder content: @escaping (ResolvedModel3D) -> Model)'
                ' where Content == Model3DPlaceholderContent<Model, EmptyView>, Model : View')
        args = ['Model3DAsset', '(ResolvedModel3D) -> Model']
        self.assertEqual(model_views.plan(name, decl, args)[1], {'Model': 'AnyView'})
        self.assertIsNone(model_views.plan(name, decl.replace('EmptyView', 'AnyView'), args))

    def test_catalog_binary_keeps_full_signature(self):
        name = 'Model3D.init(from:configurations:)'
        usr = ('s:19_RealityKit_SwiftUI7Model3DV4from14configurationsACyAA08ResolvedE1DVG'
               '0A10Foundation6EntityC20ConfigurationCatalogV_SDyS2SGSgtcAGRszrlufc')
        abi = ('$s19_RealityKit_SwiftUI7Model3DV4from14configurationsACyAA08ResolvedE1DVG'
               '0aB06EntityC0A10FoundationE20ConfigurationCatalogV_SDyS2SGSgtcAGRszrlufC')
        targets = model_views.constructor_targets(name, usr)
        self.assertIn(abi, targets)
        self.assertNotIn(abi.replace('SDyS2SGSg', 'SDyS2SG'), targets)
        self.assertNotIn(abi, model_views.constructor_targets('Model3D.init(url:)', usr))
        with self.assertRaises(ValueError):
            model_views.constructor_targets(name, usr[:-1])
