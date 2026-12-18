import unittest
from types import SimpleNamespace

from content_builders import append, shape
from modifier_audit import constructor_targets


class ContentBuilders(unittest.TestCase):
    def setUp(self):
        self.button = dict(name='Button.init(action:label:)', kind='init', status='available',
                           id='s:7SwiftUI6ButtonV6action5labelACyxGyyc_xyXEtcfc',
                           declaration='init(action: @escaping () -> Void, @ContentBuilder label: () -> Label)',
                           parameters=['() -> Void', '() -> Label'])
        self.emitter = SimpleNamespace(swift=[], managed=[], wrappers={}, report=[])

    def test_depth_stack_sil_preserves_the_content_constraint(self):
        symbol = ('s:7SwiftUI6ZStackVAAE9alignment7spacing7contentACyAA0C9Content3DVyqd__GGAA9AlignmentV_'
                  '14CoreFoundation7CGFloatVSgqd__yXEtcAIRszAA4ViewRd__lufc')
        actual = ('$s7SwiftUI6ZStackV9alignment7spacing7contentACyAA0C9Content3DVyqd__GGAA9AlignmentV_'
                  '12CoreGraphics7CGFloatVSgqd__yXEtcAIRszAA4ViewRd__lufC')
        targets = constructor_targets('ZStack.init(alignment:spacing:content:)', symbol)
        self.assertIn(actual, targets)
        self.assertNotIn(actual.replace('Content3D', 'Content2D'), targets)
        self.assertNotIn(actual, constructor_targets('ZStack.init(alignment:content:)', symbol))

    def test_grid_item_array_and_optional_spacing_are_distinct(self):
        row = dict(self.button, name='LazyVGrid.init(columns:alignment:spacing:pinnedViews:content:)',
                   parameters=['[GridItem]', 'HorizontalAlignment', 'CGFloat?', 'PinnedScrollableViews', '() -> Content'],
                   declaration='nonisolated init(columns: [GridItem], alignment: HorizontalAlignment = .center, '
                               'spacing: CGFloat? = nil, pinnedViews: PinnedScrollableViews = .init(), '
                               '@ContentBuilder content: () -> Content)')
        append(self.emitter, [row], ['LazyVGrid'])
        self.assertIn('vsbUnpackArray(raw0, SwiftUI.GridItem.self)', self.emitter.swift[0])
        self.assertIn('CGFloat? = has2 != 0 ? CGFloat(raw2) : nil', self.emitter.swift[0])
        self.assertIn('using var item0 = SwiftHandle.Pack(columns', self.emitter.managed[1])
        self.assertIn('spacing.HasValue', self.emitter.managed[1])
        for i, value in enumerate(['[Any]', 'VerticalAlignment', 'Double', 'String', '() -> Void']):
            types = row['parameters'].copy()
            types[i] = value
            self.assertIsNone(shape(dict(row, parameters=types), ['LazyVGrid']))

    def test_view_that_fits_uses_swift_axis_set(self):
        row = dict(self.button, name='ViewThatFits.init(in:content:)', parameters=['Axis.Set', '() -> Content'],
                   declaration='nonisolated init(in axes: Axis.Set, @ContentBuilder content: () -> Content)')
        append(self.emitter, [row], ['ViewThatFits'])
        self.assertIn('AxisSet axes', self.emitter.managed[1])
        self.assertIn('ViewThatFits(in: item0, content:', self.emitter.swift[0])

    def test_action_and_content_have_distinct_lifetimes(self):
        append(self.emitter, [self.button] * 2, ['Button'])
        self.assertEqual(len(self.emitter.report), 1)
        self.assertIn('item0.perform()', self.emitter.swift[0])
        self.assertIn('item1.build()', self.emitter.swift[0])
        cs = self.emitter.managed[1]
        self.assertIn('ViewAction.Retain(action)', cs)
        self.assertIn('PresentationFactory.Retain(label)', cs)
        self.assertIn('VerifyAccess()', cs)

    def test_string_protocol_and_availability(self):
        row = dict(name='Menu.init(_:content:)', kind='init', status='introduced-later',
                   introduced='27.1', id='menu', parameters=['S', '() -> Content'],
                   declaration='init<S>(_ title: S, @ContentBuilder content: () -> Content) where S : StringProtocol')
        append(self.emitter, [row], ['Menu'])
        self.assertEqual(self.emitter.wrappers[0][2], '27.1')
        self.assertIn('UTF8.GetBytes(title)', self.emitter.managed[1])
        self.assertIn('vsbString(raw0, n0)', self.emitter.swift[0])
        self.assertIsNone(shape(dict(row, declaration=row['declaration'].replace('StringProtocol', 'Hashable')), ['Menu']))

    def test_bound_controls_copy_values_before_observation(self):
        row = dict(name='TextField.init(_:text:prompt:)', kind='init', status='available',
                   id='field', parameters=['S', 'Binding<String>', 'Text?'],
                   declaration='init<S>(_ title: S, text: Binding<String>, prompt: Text?) where S : StringProtocol')
        append(self.emitter, [row], ['TextField'])
        body = self.emitter.swift[0]
        setup, invoke = body.split('VSBBoundContent')
        self.assertIn('vsbString(raw0, n0)', setup)
        self.assertIn('VSBStringState.self', setup)
        self.assertIn('raw2.map', setup)
        self.assertIn('TextField(item0, text: binding, prompt: item2)', invoke)
        self.assertNotIn('raw', invoke)
        self.assertIn('prompt?.Handle ?? SwiftHandle.Nil', self.emitter.managed[1])
        self.assertIsNone(shape(dict(row, parameters=['S', 'Binding<Date>', 'Text?']), ['TextField']))

    def test_progress_view_specializes_only_binary_floating_point(self):
        row = dict(name='ProgressView.init(value:total:)', kind='init', id='value',
                   status='available', parameters=['V?', 'V'],
                   declaration='init<V>(value: V?, total: V = 1) where V : BinaryFloatingPoint')
        append(self.emitter, [row], ['ProgressView'])
        self.assertEqual({'V': 'Double'}, self.emitter.report[0]['builderSpecialization'])
        self.assertIn('value.HasValue', self.emitter.managed[1])
        self.assertIn('value.GetValueOrDefault()', self.emitter.managed[1])
        self.assertIn('let item0: Double? = has0 != 0 ? raw0 : nil', self.emitter.swift[0])
        self.assertIsNone(shape(dict(row, declaration=row['declaration'].replace('BinaryFloatingPoint', 'Numeric')),
                                ['ProgressView']))

    def test_progress_dates_validate_before_entering_swift(self):
        row = dict(name='ProgressView.init(timerInterval:countsDown:)', kind='init', id='dates',
                   status='available', parameters=['ClosedRange<Date>', 'Bool'],
                   declaration='init(timerInterval: ClosedRange<Date>, countsDown: Bool = true)')
        append(self.emitter, [row], ['ProgressView'])
        self.assertIn('if (end < start)', self.emitter.managed[1])
        self.assertIn('DateTimeOffset.UnixEpoch', self.emitter.managed[1])
        self.assertIn('countsDown: raw1 != 0', self.emitter.swift[0])

    def test_optional_roles_and_text_are_typed(self):
        row = dict(self.button, name='Button.init(role:action:label:)',
                   parameters=['ButtonRole?', '@MainActor () -> Void', '() -> Label'],
                   declaration='init(role: ButtonRole?, action: @escaping @MainActor () -> Void, @ContentBuilder label: () -> Label)')
        append(self.emitter, [row], ['Button'])
        self.assertIn('SwiftUI.ButtonRole.self', self.emitter.swift[0])
        self.assertIn('role?.Handle ?? SwiftHandle.Nil', self.emitter.managed[1])
        self.assertIsNone(shape(dict(row, parameters=['Text?', '@MainActor () -> Void', '() -> Label']), ['Button']))

    def test_reference_document_requires_throwing_optional_snapshot_and_protocol(self):
        row = dict(name='NewDocumentButton.init(_:for:contentType:prepareDocument:)', kind='init', id='ref',
                   status='introduced-later', introduced='2.0.0',
                   parameters=['Text?', 'D.Type', 'UTType?', '() async throws -> D?'],
                   declaration='nonisolated init<D>(_ label: Text? = nil, for documentType: D.Type = D.self, '
                               'contentType: UTType? = nil, prepareDocument: @escaping () async throws -> D? = { nil }) '
                               'where D : ReferenceFileDocument')
        append(self.emitter, [row], ['NewDocumentButton'])
        self.assertIn('for: VSBReferenceDataDocument.self', self.emitter.swift[0])
        self.assertIn('prepareDocument: { try await item3.document() }', self.emitter.swift[0])
        self.assertIn('DocumentDataProvider prepareDocument', self.emitter.managed[1])
        self.assertEqual(self.emitter.report[0]['builderSpecialization'], {'D': 'VSBReferenceDataDocument'})
        for old, new in [('ReferenceFileDocument', 'FileDocument'), ('@escaping ', ''),
                         ('async throws', 'async'), ('-> D?', '-> D')]:
            change = dict(row, declaration=row['declaration'].replace(old, new))
            self.assertIsNone(shape(change, ['NewDocumentButton']))

    def test_document_button_copies_provider_before_async_closure(self):
        row = dict(name='NewDocumentButton.init(_:contentType:source:_:)', kind='init', id='doc',
                   status='introduced-later', introduced='27.0',
                   parameters=['Text?', 'UTType', 'DocumentCreationSource', '() async throws -> URL?'],
                   declaration='init(_ title: Text?, contentType: UTType, source: DocumentCreationSource, '
                               '_ prepareDocumentURL: @escaping () async throws -> URL?)')
        append(self.emitter, [row], ['NewDocumentButton'])
        self.assertIn('vsbBorrow(raw3, VSBDocumentURLProvider.self).value', self.emitter.swift[0])
        self.assertIn('source: item2, { try await item3.prepare() }', self.emitter.swift[0])
        self.assertIn('DocumentUrlProvider prepareDocumentUrl', self.emitter.managed[1])
        self.assertEqual('27.0', self.emitter.wrappers[0][2])
        for change in [dict(parameters=['Text?', 'D.Type', 'UTType?', '() async throws -> D?']),
                       dict(declaration=row['declaration'].replace('@escaping ', '')),
                       dict(parameters=['Text?', 'UTType', 'DocumentCreationSource', '() async -> URL?'])]:
            self.assertIsNone(shape(dict(row, **change), ['NewDocumentButton']))

    def test_document_button_nil_content_type(self):
        row = dict(name='NewDocumentButton.init(_:contentType:)', kind='init', id='empty',
                   status='available', parameters=['some StringProtocol', 'UTType?'],
                   declaration='init(_ title: some StringProtocol, contentType: UTType? = nil)')
        append(self.emitter, [row], ['NewDocumentButton'])
        self.assertIn('UTType? contentType', self.emitter.managed[1])
        self.assertIn('raw1.map', self.emitter.swift[0])

    def test_section_export_is_tied_to_one_signature(self):
        from modifier_audit import SECTION_ID, SECTION_ENTRY, verify_section_interface
        name = 'Section.init(isExpanded:content:header:)'
        self.assertIn(SECTION_ENTRY, constructor_targets(name, SECTION_ID))
        self.assertNotIn(SECTION_ENTRY, constructor_targets(name, self.button['id']))
        with self.assertRaises(ValueError):
            verify_section_interface('@_silgen_name("' + SECTION_ENTRY + '") public init(x: Int)')

    def test_unsupported_variants_stay_pending(self):
        self.assertIsNone(shape(self.button, ['Menu']))
        for change in [dict(status='deprecated'), dict(status='unavailable'),
                       dict(parameters=['() -> Void', '(Value) -> Label']),
                       dict(declaration=self.button['declaration'].replace('@ContentBuilder', '@SomeBuilder')),
                       dict(declaration=self.button['declaration'] + ' async'),
                       dict(declaration=self.button['declaration'] + ' rethrows')]:
            self.assertIsNone(shape(dict(self.button, **change), ['Button']))

    def test_extension_alias_preserves_signature(self):
        targets = constructor_targets('Group.init(content:)', 's:7SwiftUI5GroupV7contentACyxGxyXE_tcfc')
        self.assertEqual(targets, {'$s7SwiftUI5GroupV7contentACyxGxyXE_tcfC',
                                   '$s7SwiftUI5GroupVAAE7contentACyxGxyXE_tcfC'})
