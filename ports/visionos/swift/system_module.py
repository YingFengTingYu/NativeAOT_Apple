"""Disambiguate Swift System from RealityKit.System and the .NET System namespace."""
import copy
import re


def qualify(emitter, first):
    for i in range(first, len(emitter.swift)):
        line = emitter.swift[i]
        if line == 'import System':
            emitter.swift[i] = 'import VSBSystem'
        else:
            emitter.swift[i] = re.sub(r'(?<![.\w])System\.', 'VSBSystem.', line)


def bridge_target(target):
    # Keep symbol graph extraction on the original SDK name. Apply the
    # compiler alias only to the generated bridge and its SIL audit.
    result = copy.copy(target)
    result.flags = [*target.flags, '-module-alias', 'VSBSystem=System']
    return result
