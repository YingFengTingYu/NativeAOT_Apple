import unittest
import steppers
from types import SimpleNamespace


class StepperTests(unittest.TestCase):
    def setUp(self):
        self.name = 'Stepper.init(_:value:in:step:format:onEditingChanged:)'
        self.text = ('nonisolated init<S, F>(_ title: S, value: Binding<F.FormatInput>, '
                     'in bounds: ClosedRange<F.FormatInput>, step: F.FormatInput.Stride = 1, format: F, '
                     'onEditingChanged: @escaping (Bool) -> Void = { _ in }) where S : StringProtocol, '
                     'F : ParseableFormatStyle, F.FormatInput : BinaryFloatingPoint, F.FormatOutput == String')
        self.args = ['S', 'Binding<F.FormatInput>', 'ClosedRange<F.FormatInput>', 'F.FormatInput.Stride',
                     'F', '(Bool) -> Void']

    def test_bound_and_format_constraints_are_required(self):
        method, spec, title, labels = steppers.plan(self.name, self.text, self.args)
        self.assertEqual(method, 'CreateFormattedNumber')
        self.assertEqual(spec, {'Label': 'Text', 'S': 'String', 'F': 'FloatingPointFormatStyle<Double>'})
        self.assertEqual(title, 'S')
        self.assertIn('in', labels)
        for change in ('StringProtocol', 'BinaryFloatingPoint', 'ClosedRange', 'FormatOutput', '@escaping'):
            self.assertIsNone(steppers.plan(self.name, self.text.replace(change, 'X'), self.args))
        self.assertIsNone(steppers.plan(self.name, self.text, self.args[:-1]))

    def test_optional_increment_and_decrement_retain_independently(self):
        emitter = SimpleNamespace(swift=[], managed=[], wrappers={}, report=[])
        other = dict(name='Stepper.init(label:onIncrement:onDecrement:onEditingChanged:)',
                     declaration=('@export(implementation) nonisolated init(@ContentBuilder label: () -> Label, '
                                  'onIncrement: (() -> Void)?, onDecrement: (() -> Void)?, '
                                  'onEditingChanged: @escaping (Bool) -> Void = { _ in })'),
                     parameters=['() -> Label', '(() -> Void)?', '(() -> Void)?', '(Bool) -> Void'],
                     status='available', id='callbacks')
        entry = dict(name=self.name, declaration=self.text, parameters=self.args,
                     status='introduced-later', introduced='27.0.0', id='number')
        steppers.append(emitter, [other, entry, dict(other, status='unavailable')])
        self.assertEqual(len(emitter.report), 2)
        self.assertEqual(emitter.wrappers[1][2], '27.0.0')
        self.assertIn('minimum...maximum', emitter.swift[1])
        self.assertIn('minimum > maximum', ''.join(emitter.managed))
        for arg in ('onIncrement', 'onDecrement'):
            self.assertIn(arg + ': raw' + arg + '.map', emitter.swift[0])
            self.assertIn('handle' + arg + ' ?? SwiftHandle.Nil', ''.join(emitter.managed))
        with self.assertRaises(ValueError):
            steppers.append(emitter, [entry, entry])
