"""Match a SwiftUI symbol graph identifier against its actual Swift ABI spelling."""

SEARCH = ('View.searchable(', 'View.searchScopes(', 'View.searchCompletion(', 'View.navigationTitle(', 'View.tag(')
DIALOGS = ('View.alert(', 'View.confirmationDialog(')


def modifier(name, status):
    return (status == 'swift-wrapper' and name.startswith((
        'View.', 'Scene.', 'DynamicViewContent.reorderable(',
        'ContentTransition.symbolEffect(', 'Transition.symbolEffect(', 'SymbolEffectTransition.init(', 'DropSession.reorderDestination(',
        'ScrollPosition.scrollTo(', 'ScrollPosition.viewID(type:)',
        'DropInfo.itemProviders(', 'DropInfo.hasItemsConforming('))
            and '(' in name and not name.startswith(SEARCH + DIALOGS))


def targets(symbol, name):
    # The SDK graph spells CGFloat in CoreFoundation. Swift's ABI retains
    # its original CoreGraphics name. Two Text strategies have an additional
    # SwiftUI extension context in SIL. Keep the full signature otherwise.
    if not symbol.startswith('s:'):
        raise ValueError('Not a Swift modifier ID: ' + symbol)
    expected = '$s' + symbol[2:]
    if name == 'SymbolEffectTransition.init(effect:options:)':
        if not symbol.endswith('fc'):
            raise ValueError('Not a SymbolEffectTransition constructor: ' + symbol)
        return {expected[:-1] + 'C'}
    aliases = {expected, expected.replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV')}
    if name == 'View.multilineTextAlignment(strategy:)':
        aliases.add(expected.replace('AA0E0V0F8StrategyV', 'AA0E0VAAE0F8StrategyV'))
    if name == 'View.writingDirection(strategy:)':
        aliases.add(expected.replace('AA4TextV07WritingE8StrategyV', 'AA4TextVAAE07WritingE8StrategyV'))
    return aliases


def constructor_targets(name, symbol):
    """Keep the full allocating initializer signature when normalizing known SwiftUI spellings."""
    if not symbol.startswith('s:') or not symbol.endswith('fc'):
        raise ValueError('Not an initializer ID: ' + symbol)
    target = '$s' + symbol[2:-1] + 'C'
    aliases = {target}
    if name == 'Group.init(content:)':
        # As with ForEach, Swift's SIL retains the same-module extension.
        aliases.add(target.replace('7SwiftUI5GroupV7content', '7SwiftUI5GroupVAAE7content', 1))
    if name == 'ForEach.init(_:id:content:)':
        # The graph omits the unconstrained SwiftUI extension context.
        # A View-constrained or table / attachment builder has a different ABI.
        aliases.add(target.replace('7SwiftUI7ForEachV_2id7content', '7SwiftUI7ForEachVAAE_2id7content', 1))
    if name == 'VStack.init(alignment:spacing:content:)' or name.startswith('ScrollPosition.init('):
        aliases.add(target.replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV'))
    return aliases
