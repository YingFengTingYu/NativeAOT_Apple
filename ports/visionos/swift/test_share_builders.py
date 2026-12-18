import unittest

from share_builders import plan


class ShareOverloads(unittest.TestCase):
    def test_collection_element_is_not_in_the_display_signature(self):
        args = 'ShareLink.init(items:subject:message:)', 'nonisolated init(items: Data)', ['Data', 'Text?', 'Text?']
        self.assertIsNone(plan(*args, 'unknown'))
        self.assertIsNone(plan(*args, 'SS7ElementRtz10Foundation3URLV7ElementRtz'))
        for marker, value in [('SS7ElementRtz', 'String'), ('10Foundation3URLV7ElementRtz', 'URL')]:
            self.assertEqual(plan(*args, marker)[1], {'Data': '[' + value + ']'})

    def test_image_and_icon_keep_distinct_generic_slots(self):
        for part in ('icon', 'image'):
            label = 'SharePreview.init(_:' + part + ':)'
            result = plan(label, '', ['Text', part.title()], '')
            self.assertEqual(result[1][part.title()], 'SwiftUI.Image')
            self.assertIn('Never', result[1].values())
            self.assertIsNone(plan(label, '', ['Text', 'Icon' if part == 'image' else 'Image'], ''))

    def test_preview_collection_requires_escaping_factory(self):
        preview = '(Data.Element) -> SharePreview<PreviewImage, PreviewIcon>'
        label = 'ShareLink.init(items:subject:message:preview:)'
        args = ['Data', 'Text?', 'Text?', preview]
        self.assertIsNone(plan(label, 'preview: ' + preview, args, ''))
        recipe = plan(label, 'preview: @escaping ' + preview, args, '')
        self.assertEqual(recipe[1]['Data'], '[String]')
        self.assertIsNone(plan(label, 'preview: @escaping ' + preview, args + ['() -> Label'], ''))
