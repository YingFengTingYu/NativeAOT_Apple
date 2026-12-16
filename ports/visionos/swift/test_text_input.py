"""Guards for SwiftUI modifiers specialized over SDK input and Equatable types."""
import unittest

from emit import Emitter, equatable_modifier, qualify_platform_types
from symbols import self_constraint
from text_input import append_content_types


class TextInputTests(unittest.TestCase):
    def test_factory_is_the_sdk_value_with_both_version_guards(self):
        emitter = Emitter('Bridge', set())
        row = dict(path=['UITextContentType', 'example'], declaration='static let example: UITextContentType',
                   kind='type.property', status='introduced-later', introduced='3.2.1')
        append_content_types(emitter, [row])
        native, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('@available(visionOS 3.2.1, *)', native)
        self.assertIn('UIKit.UITextContentType.`example`.rawValue', native)
        self.assertIn('SupportedOSPlatform("visionos3.2.1")', managed)
        self.assertIn('Platform.Require(3, 2, 1)', managed)
        for rows in ([row, row], [dict(row, status='unavailable')], [dict(row, declaration='var example: String')]):
            with self.assertRaises(ValueError):
                append_content_types(emitter, rows)

    def test_only_the_requested_swiftui_modifier_uses_the_typed_enum(self):
        row = dict(name='View.keyboardType(_:)', parameters=['UIKeyboardType'], result='some View')
        self.assertEqual(['UIKit.UIKeyboardType'], qualify_platform_types(row, 'SwiftUI')['parameters'])
        self.assertNotIn('keyboard_type', qualify_platform_types(row, 'RealityKit'))
        self.assertNotIn('keyboard_type', qualify_platform_types(dict(row, parameters=['Int']), 'SwiftUI'))
        row.update(name='View.textContentType(_:)', parameters=['UITextContentType?'])
        self.assertEqual(['String?'], qualify_platform_types(row, 'SwiftUI')['parameters'])
        self.assertNotIn('text_content_type', qualify_platform_types(dict(row, name='Other.textContentType(_:)'), 'SwiftUI'))

    def test_equatable_text_requires_only_self_conformance(self):
        required = dict(kind='conformance', lhs='Self', rhs='Equatable', rhsPrecise='s:SQ')
        extension = dict(typeKind='swift.protocol', constraints=[required])
        def constraint(*others):
            generics = dict(constraints=[required, *others])
            return self_constraint(dict(swiftExtension=extension, swiftGenerics=generics), 'conformance')
        row = dict(path=['View', 'equatable()'], declaration='nonisolated func equatable() -> EquatableView<Self>')
        self.assertTrue(equatable_modifier(dict(row, required_conformance=constraint())))
        self.assertFalse(equatable_modifier(dict(row, required_conformance=constraint(dict(required, lhs='T')))))
        self.assertFalse(equatable_modifier(dict(row, required_conformance='s:SH')))
        self.assertFalse(equatable_modifier(dict(row, required_conformance=constraint(), path=['Other', 'equatable()'])))
