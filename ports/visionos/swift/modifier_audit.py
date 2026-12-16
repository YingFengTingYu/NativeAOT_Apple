"""Match a SwiftUI symbol graph identifier against its actual Swift ABI spelling."""

SEARCH = ('View.searchable(', 'View.searchScopes(', 'View.searchCompletion(', 'View.navigationTitle(', 'View.tag(')
DIALOGS = ('View.alert(', 'View.confirmationDialog(')


def modifier(name, status):
    return (status == 'swift-wrapper' and name.startswith(('View.', 'Scene.'))
            and '(' in name and not name.startswith(SEARCH + DIALOGS))


def targets(symbol, name):
    # The SDK graph spells CGFloat in CoreFoundation. Swift's ABI retains
    # its original CoreGraphics name. Two Text strategies have an additional
    # SwiftUI extension context in SIL. Keep the full signature otherwise.
    if not symbol.startswith('s:'):
        raise ValueError('Not a Swift modifier ID: ' + symbol)
    expected = '$s' + symbol[2:]
    aliases = {expected, expected.replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV')}
    if name == 'View.multilineTextAlignment(strategy:)':
        aliases.add(expected.replace('AA0E0V0F8StrategyV', 'AA0E0VAAE0F8StrategyV'))
    if name == 'View.writingDirection(strategy:)':
        aliases.add(expected.replace('AA4TextV07WritingE8StrategyV', 'AA4TextVAAE07WritingE8StrategyV'))
    return aliases
