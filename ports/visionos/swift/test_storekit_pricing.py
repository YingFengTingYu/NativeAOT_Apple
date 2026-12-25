import unittest
from types import SimpleNamespace

from generate import decorate_managed
from storekit_pricing import GETTERS, for_emission, retained


class PricingTermsCompatibility(unittest.TestCase):
    def rows(self):
        for usr, name in GETTERS.items():
            yield dict(module='StoreKit', id=usr, kind='property', status='deprecated',
                       name='Product.SubscriptionInfo.PricingTerms.' + name, introduced='26.4.0')

    def test_preserve_existing_members_and_minimum(self):
        self.assertEqual(set(GETTERS.values()), {'commitmentInfo', 'billingDisplayPrice', 'billingPrice'})
        for row in self.rows():
            self.assertTrue(retained('StoreKit', row))
            self.assertEqual(for_emission(row, '1.0')['status'], 'introduced-later')
            self.assertEqual(for_emission(row, '26.4')['status'], 'available')
            self.assertEqual(row['status'], 'deprecated')

    def test_do_not_restore_removed_or_unrelated_declarations(self):
        for row in self.rows():
            self.assertFalse(retained('SwiftUI', row))
            for change in (dict(id='s:unknown'), dict(name='billingPeriod'), dict(kind='method'),
                           dict(status='unavailable'), dict(status='available'), dict(introduced='27.3.0')):
                other = dict(row, **change)
                self.assertIs(for_emission(other, '1.0'), other)

    def test_both_platform_attributes_are_present(self):
        for row in self.rows():
            row.update(requires='26.4.0', imports={'get': {'method': 'vsbtest'}})
            emitter = SimpleNamespace(report=[row], specializations=[],
                                      managed=['/*available:vsbtest*/ public string Value { get; }'])
            source = decorate_managed(emitter, {})
            self.assertIn('SupportedOSPlatform("visionos26.4")', source)
            self.assertIn('ObsoletedOSPlatform("visionos27.3", "Use PricingModel instead.")', source)
