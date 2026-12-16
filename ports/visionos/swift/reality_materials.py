"""Match only audited material constructors across the RealityFoundation module move."""
CONSTRUCTORS = {
    'ModelComponent.init(mesh:materials:)',
    'ModelEntity.init(mesh:materials:collisionShape:mass:)',
    'ModelEntity.init(mesh:materials:collisionShapes:mass:)',
    'UnlitMaterial.init(color:applyPostProcessToneMap:)',
    'PhysicallyBasedMaterial.BaseColor.init(tint:texture:)',
}


def targets(name, symbol):
    if name not in CONSTRUCTORS or not symbol.startswith('s:') or not symbol.endswith('fc'):
        raise ValueError('Unexpected RealityKit initializer: ' + symbol)
    current = '$s' + symbol[2:-1] + 'C'
    # Swift keeps the original ABI for pre-move declarations. Only the older
    # UnlitMaterial initializer also drops the RealityKit extension context.
    # In particular, preserve every label, array and optional in the suffix.
    if name.startswith('PhysicallyBasedMaterial.'):
        return {current}
    previous = current.replace('$s17RealityFoundation', '$s10RealityKit', 1)
    if name.startswith('UnlitMaterial.'):
        previous = previous.replace('13UnlitMaterialV0A3KitE', '13UnlitMaterialV', 1)
    return {current, previous}
