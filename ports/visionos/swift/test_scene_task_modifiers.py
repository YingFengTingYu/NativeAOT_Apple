import unittest

from emit import Emitter
import scene_task_modifiers as tasks


class SceneTasks(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(kind='method', name=name, id='s:' + token, declaration=signature, status='available')
                     for name, (signature, token, _) in tasks.METHODS.items()]

    def test_scene_and_view_projection(self):
        emitter = Emitter('Bridge', {})
        tasks.append(emitter, self.rows)
        self.assertEqual({item['managed'] for item in emitter.report}, {
            'SwiftBindings.SwiftUI.SceneConfiguration.BackgroundTask',
            'SwiftBindings.SwiftUI.AnyView.AccessibilityChartDescriptor'})
        swift = '\n'.join(emitter.swift)
        self.assertIn('scene.backgroundTask(registration.task)', swift)
        self.assertIn('await action.run()', swift)
        self.assertIn('view.accessibilityChartDescriptor(model)', swift)
        self.assertIn('func updateChartDescriptor(', swift)
        self.assertIn('descriptor.series = next.series', swift)

    def test_require_async_cancellation_contract_and_chart_protocol(self):
        for old, new in [('async -> R', '-> R'), ('@Sendable ', ''), ('AXChartDescriptorRepresentable', 'View')]:
            rows = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one SwiftUI modifier'):
                tasks.append(Emitter('Bridge', {}), rows)
