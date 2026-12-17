"""Project character motion and the typed RealityKit entity parameter subscript."""
from reality_templates import append_members

PARAMETERS = 'Entity.ParameterSet.subscript(_:_:)'
MOTION = 'Entity.moveCharacter(by:deltaTime:relativeTo:collisionHandler:)'
MEMBERS = {
    MOTION: ('method', '@discardableResult @MainActor @preconcurrency func moveCharacter(by moveDelta: SIMD3<Float>, '
             'deltaTime: Float, relativeTo referenceEntity: Entity?, collisionHandler: '
             '((CharacterControllerComponent.Collision) -> Void)? = nil) -> CharacterControllerComponent.CollisionFlags',
             'Entity.MoveCharacter', {'call': 'vsbmovecharacter'}),
    PARAMETERS: ('subscript', '@MainActor @preconcurrency subscript<T>(name: String, type: T.Type = T.self) -> '
                 'BindableValue<T>? where T : BindableData { get set }',
                 'EntityParameterSet.Get', {'get': 'vsbparamget', 'set': 'vsbparamset'}),
}
TYPES = {'CharacterControllerComponent.Collision', 'CharacterControllerComponent.CollisionFlags',
         'Entity', 'Entity.ParameterSet', 'Transform'}


def append(emitter, rows):
    append_members(emitter, rows, 'EntityMotion', MEMBERS)
