"""Retain the three PricingTerms getters shipped before visionOS 27.3."""
from symbols import version

_PREFIX = 's:8StoreKit7ProductV16SubscriptionInfoV12PricingTermsV'
GETTERS = {
    _PREFIX + '12billingPriceSo9NSDecimalavp': 'billingPrice',
    _PREFIX + '19billingDisplayPriceSSvp': 'billingDisplayPrice',
    _PREFIX + '010commitmentE0AE010CommitmentE0Vvp': 'commitmentInfo',
}


def retained(module, row):
    # Pin each property including its return type. Do not revive unrelated
    # deprecated APIs, removed declarations or unavailable overloads.
    name = GETTERS.get(row['id']) if module == 'StoreKit' else None
    return (name is not None and row['kind'] == 'property' and row['status'] == 'deprecated'
            and row['name'] == 'Product.SubscriptionInfo.PricingTerms.' + name
            and row['introduced'] == '26.4.0')


def for_emission(row, minimum):
    if not retained('StoreKit', row):
        return row
    status = 'introduced-later' if version(minimum) < version(row['introduced']) else 'available'
    return dict(row, status=status)
