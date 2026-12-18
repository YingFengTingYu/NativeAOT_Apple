"""Match a SwiftUI symbol graph identifier against its actual Swift ABI spelling."""

SEARCH = ('View.searchable(', 'View.searchScopes(', 'View.searchCompletion(', 'View.navigationTitle(', 'View.tag(')
DIALOGS = ('View.alert(', 'View.confirmationDialog(')


def modifier(name, status):
    return (status == 'swift-wrapper' and name.startswith((
        'View.', 'Scene.', 'TabContent.', 'ModifiedContent.accessibility', 'DynamicViewContent.reorderable(',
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
    # Foundation already occurs in these labels, so its name is
    # compressed in the graph's CoreFoundation.CGFloat reference.
    if name in ('View.chartXAxisLabel(_:position:alignment:spacing:)',
                'View.chartYAxisLabel(_:position:alignment:spacing:)',
                'View.chartZAxisLabel(_:position:alignment:spacing:)'):
        aliases.add(expected.replace('04CoreK07CGFloatV', '12CoreGraphics7CGFloatV'))
    if name == 'View.tabletopGame(_:parent:automaticUpdate:)':
        aliases.add(expected.replace('17RealityFoundation6EntityC', '07RealityE06EntityC'))
    if name == 'View.multilineTextAlignment(strategy:)':
        aliases.add(expected.replace('AA0E0V0F8StrategyV', 'AA0E0VAAE0F8StrategyV'))
    if name == 'View.writingDirection(strategy:)':
        aliases.add(expected.replace('AA4TextV07WritingE8StrategyV', 'AA4TextVAAE07WritingE8StrategyV'))
    return aliases


SECTION_ID = 's:7SwiftUI7SectionVA2A9EmptyViewVRs0_rlE10isExpanded7content6headerACyxq_AEGAA7BindingVySbG_q_yXExyXEtcfc'
SECTION_ENTRY = 'sectionInitIsExpandedContentHeaderMangledName'


def verify_section_interface(text):
    signature = ('@_silgen_name("' + SECTION_ENTRY + '") @export(implementation) public init('
                 'isExpanded: SwiftUICore.Binding<Swift.Bool>, @SwiftUICore.ContentBuilder content: () -> Content, '
                 '@SwiftUICore.ContentBuilder header: () -> Parent)')
    if ' '.join(text.split()).count(signature) != 1:
        raise ValueError('Review SwiftUI Section exported initializer name and signature')


def constructor_targets(name, symbol):
    """Keep the full allocating initializer signature when normalizing known SwiftUI spellings."""
    if not symbol.startswith('s:') or not symbol.endswith('fc'):
        raise ValueError('Not an initializer ID: ' + symbol)
    target = '$s' + symbol[2:-1] + 'C'
    aliases = {target}
    if name == 'Section.init(isExpanded:content:header:)' and symbol == SECTION_ID:
        aliases.add(SECTION_ENTRY)
    if name == 'Group.init(content:)':
        # As with ForEach, Swift's SIL retains the same-module extension.
        aliases.add(target.replace('7SwiftUI5GroupV7content', '7SwiftUI5GroupVAAE7content', 1))
    if name == 'ForEach.init(_:id:content:)':
        # The graph omits the unconstrained SwiftUI extension context.
        # A View-constrained or table / attachment builder has a different ABI.
        aliases.add(target.replace('7SwiftUI7ForEachV_2id7content', '7SwiftUI7ForEachVAAE_2id7content', 1))
    if name in ('ForEach.init(_:editActions:content:)', 'ForEach.init(_:id:editActions:content:)'):
        # These initializers have the inverse spelling. The symbol graph
        # includes the extension context and the exported ABI omits it.
        aliases.add(target.replace('7SwiftUI7ForEachVAAE_', '7SwiftUI7ForEachV_', 1))
    # Graphs spell CGFloat as CoreFoundation.CGFloat. SIL may carry
    # CoreGraphics.CGFloat instead. Preserve the owner, generic constraints,
    # optionality, builder and all remaining argument types.
    if name in (
        'VStack.init(alignment:spacing:content:)', 'HStack.init(alignment:spacing:content:)',
        'LazyHStack.init(alignment:spacing:pinnedViews:content:)',
        'LazyVStack.init(alignment:spacing:pinnedViews:content:)',
        'LazyHGrid.init(rows:alignment:spacing:pinnedViews:content:)',
        'LazyVGrid.init(columns:alignment:spacing:pinnedViews:content:)',
        'Grid.init(alignment:horizontalSpacing:verticalSpacing:content:)',
        'ZStack.init(alignment:spacing:content:)',
    ) or name.startswith('ScrollPosition.init('):
        aliases.add(target.replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV'))
    if name == 'ZStack.init(alignment:spacing:content:)':
        # The depth-aware overload is declared in an extension, but both
        # xros targets omit AAE in its allocating initializer. Match only
        # this owner and keep the ZStackContent3D same-type constraint.
        aliases.add(target.replace('7SwiftUI6ZStackVAAE9alignment', '7SwiftUI6ZStackV9alignment', 1)
                    .replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV'))
    return aliases
