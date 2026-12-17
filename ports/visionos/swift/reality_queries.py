"""Bind the Entity specializations of public RealityKit queries and iterators."""
from pathlib import Path

from reality_collections import report
from reality_clocks import MEMBERS as CLOCK_MEMBERS
from reality_motion import MEMBERS as MOTION_MEMBERS, PARAMETERS
from reality_representation import MEMBERS as REPRESENTATIONS
from reality_audio import MEMBERS as AUDIO_MEMBERS
import reality_anchors
from reality_actions import MEMBERS as ACTION_MEMBERS
from reality_services import MEMBERS as SERVICE_MEMBERS

QUERIES = {
    'QueryPredicate.has(_:)': (
        'type.method', 'static func has<T>(_ t: T.Type) -> QueryPredicate<Entity> where T : Component',
        'EntityQueryPredicate.Has', 'vsbqueryhas'),
    'EntityQuery.init(where:)': (
        'init', 'init(where predicate: QueryPredicate<Entity>)',
        'EntityQuery.CreateWhere', 'vsbquerywhere'),
    'Scene.performQuery(_:)': (
        'method', '@MainActor @preconcurrency func performQuery(_ query: EntityQuery) -> QueryResult<Entity>',
        'Scene.PerformQuery', 'vsbperformquery'),
    'QueryResult.makeIterator()': (
        'method', 'func makeIterator() -> QueryResult<Element>.Iterator',
        'EntityQueryResult.MakeIterator', 'vsbqueryiterator'),
    'QueryResult.Iterator.next()': (
        'method', 'mutating func next() -> Element?',
        'EntityQueryIterator.Next', 'vsbquerynext'),
}


ENTITY_PATH = 'Entity.subscript(_:)'
SCENE_SUBSCRIPTS = {ENTITY_PATH, PARAMETERS, reality_anchors.SUBSCRIPT}
SCENE_MEMBERS = {**CLOCK_MEMBERS, **SERVICE_MEMBERS, **MOTION_MEMBERS, **REPRESENTATIONS, **AUDIO_MEMBERS, **ACTION_MEMBERS, **dict(reality_anchors.ENTRIES)}
SCENE_PROPERTIES = {name: set(links) for name, (kind, _, _, links) in SCENE_MEMBERS.items() if kind in ('property', 'subscript')}
SCENE_CALLS = set(QUERIES) | set(SCENE_MEMBERS) | {ENTITY_PATH, 'HasTransform.move(to:relativeTo:duration:timingFunction:)'}


def append_queries(emitter, rows, types):
    if not {'Scene', 'EntityQuery', 'Entity'} <= set(types):
        raise ValueError('Missing Entity query dependencies')
    for name, (kind, signature, method, token) in QUERIES.items():
        report(emitter, rows, name, kind, signature, method, {'call': token})
    source = Path(__file__).resolve().parent / 'adapters'
    emitter.swift.append((source / 'Queries.swift').read_text())
    emitter.managed.append((source / 'Queries.cs.in').read_text())
