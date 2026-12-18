import unittest

import foundation_keys as keys
from emit import Emitter, cs_type, qualify_platform_types


class SharedKeyTests(unittest.TestCase):
    def test_notification_name_is_one_box_in_all_frameworks(self):
        for name in ('Notification.Name', 'NSNotification.Name'):
            spec = dict(parameters=[name+'?'], result=name)
            row = qualify_platform_types(spec, 'UIKit')
            self.assertEqual(row['result'], 'Foundation.NSNotification.Name')
            self.assertEqual(cs_type(row['parameters'][0]), 'global::SwiftBindings.Foundation.NSNotificationName?')
        self.assertEqual(keys.qualify('NSNotification.Name', 'Foundation'), 'NSNotification.Name')
        self.assertEqual(keys.qualify('Other.Notification.Name', 'UIKit'), 'Other.Notification.Name')

    def test_raw_value_helpers_require_matching_string_constructor_and_do_not_count(self):
        rows = [dict(name=t+'.init(rawValue:)', kind='init', status='available', parameters=['String'],
                     id='test:'+t, declaration='init(rawValue: String)') for t in keys.KEYS]
        e = Emitter('Bridge', set())
        keys.append(e, rows)
        self.assertEqual(e.report, [])
        self.assertEqual(len(e.specializations), len(rows))
        self.assertEqual(len({item['imports']['get']['method'] for item in e.specializations}), len(rows))
        for row in rows:
            self.assertIn('Foundation.' + row['id'][5:] + '.self).value.' + chr(96) + 'rawValue', ' '.join(e.swift))
        for change in (dict(parameters=['Int']), dict(status='unavailable')):
            with self.assertRaises(ValueError):
                keys.append(Emitter('Bridge', set()), [dict(rows[0], **change), *rows[1:]])
        with self.assertRaises(ValueError):
            keys.append(Emitter('Bridge', set()), rows + [dict(name=keys.KEYS[0] + '.rawValue')])
