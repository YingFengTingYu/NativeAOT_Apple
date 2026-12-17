"""Expose opaque scene coordinate spaces, synchronization services and write options."""
from reality_templates import append_members

BASE = '@MainActor @preconcurrency '
MEMBERS = {
    'Scene.ancestorSpace': ('property', BASE + 'var ancestorSpace: (some CoordinateSpace3DFloat)? { get }',
                            'Scene.AncestorSpace', {'get': 'vsbsceneancestor'}),
    'Scene.synchronizationService': ('property', BASE + 'var synchronizationService: (any SynchronizationService)? { get set }',
                                     'Scene.SynchronizationService', {'get': 'vsbgetsyncservice', 'set': 'vsbsetsyncservice'}),
    'Entity.WriteOptions.init(arrayLiteral:)': ('init', 'init(arrayLiteral elements: Entity.WriteOptions...)',
                                              'EntityWriteOptions.Combine', {'call': 'vsbcombineoptions'}),
}


def append(emitter, rows):
    append_members(emitter, rows, 'SceneServices', MEMBERS)
