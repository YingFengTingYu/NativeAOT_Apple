import unittest

import application_entry as app
from emit import Emitter


class ApplicationEntryTests(unittest.TestCase):
    def setUp(self):
        self.source = dict(name=app.NAME, id=app.MAIN, kind='type.method', status='available',
                           declaration=app.DECLARATION, parameters=[], result='()')
        self.emitter = Emitter('Test', set())
        app.append(self.emitter, [self.source])
        self.entry = self.emitter.report[0]
        self.entry['imports']['call']['entryPoint'] = '$sEntry'
        self.body = '%33 = function_ref @$s' + app.MAIN[2:] + ' : $@convention(method)\n%34 = apply %33<T>(%32)'

    def test_no_matching_by_name_alone(self):
        for change in [dict(id='s:other'), dict(parameters=['Int']), dict(status='unavailable'),
                       dict(declaration=app.DECLARATION.replace('@MainActor', ''))]:
            with self.assertRaises(ValueError):
                app.append(self.emitter, [dict(self.source, **change)])

    def test_main_must_be_called_in_the_linked_wrapper(self):
        key = 'UIKit:' + app.MAIN
        proof = app.audit({'$sEntry': self.body}, {'$sEntry'}, [self.entry])
        records = {key: self.entry}
        source = {key: dict(self.source, **proof[key])}
        app.verify(records, source)
        for body, linked in [(self.body, set()), (self.body.replace('apply %33', 'apply %3'), {'$sEntry'}),
                             (self.body.replace('UIApplicationDelegate', 'Other'), {'$sEntry'})]:
            with self.assertRaises(ValueError):
                app.audit({'$sEntry': body}, linked, [self.entry])
        source[key]['applicationCall']['target'] = '$sOther'
        with self.assertRaises(ValueError):
            app.verify(records, source)
