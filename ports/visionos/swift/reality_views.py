"""Verify the SwiftUI attachment specializations against the installed RealityKit overlay."""
import re

from emit import HERE
from reality_events import lookup


VIEWS = {
    'RealityView.init(make:update:placeholder:)': ('RealityView.CreateWithPlaceholder', 'vsbrealityplaceholder'),
    'RealityView.init(make:update:attachments:)': ('RealityView.CreateWithAttachments', 'vsbrealityattachments'),
    'RealityView.init(make:update:placeholder:attachments:)':
        ('RealityView.CreateWithPlaceholderAndAttachments', 'vsbrealityboth'),
    'Attachment.init(id:_:)': ('Attachment.Create', 'vsbattachmentnew'),
    'Attachment.id': ('Attachment.Id', 'vsbattachmentid', 'vsbsetattachmentid'),
    'Attachment.content': ('Attachment.Content', 'vsbattachmentcontent', 'vsbsetattachmentcontent'),
    'RealityViewAttachments.entity(for:)': ('RealityViewAttachments.Entity', 'vsbattachmentfind'),
    'ViewAttachmentComponent.id': ('ViewAttachmentComponent.Id', 'vsbcomponentid'),
    'ViewAttachmentComponent.init(rootView:)': ('ViewAttachmentComponent.Create', 'vsbcomponentroot'),
    'Entity.animate(_:body:completion:)': ('Entity.Animate', 'vsbentityanimate'),
    'RealityViewContent.animate(body:completion:)': ('RealityViewContent.Animate', 'vsbcontentanimate'),
}


def append_views(emitter, rows):
    template = HERE / 'adapters' / 'Attachments'
    source = template.with_suffix('.swift').read_text()
    managed = template.with_suffix('.cs.in').read_text()
    base, *parts = re.split(r'^// wrapper:(vsb\w+)\n', source, flags=re.M)
    versioned = dict(zip(parts[::2], parts[1::2]))
    emitter.swift.append(base)
    emitter.managed.append(managed)
    for name, (method, *paths) in VIEWS.items():
        kind = 'init' if '.init(' in name else ('method' if '(' in name else 'property')
        if name == 'Entity.animate(_:body:completion:)':
            kind = 'type.method'
        row = lookup(rows, name, kind)
        roles = ('get', 'set') if kind == 'property' else ('call',)
        links = {}
        for role, path in zip(roles, paths):
            token = '@' + path + '@'
            if managed.count(token) != 1 or source.count('public func ' + path + '(') != 1:
                raise ValueError('Missing attachment wrapper ' + path)
            links[role] = dict(method=path, entryPoint=token)
        entry = dict(module='RealityKit', name=name, id=row['id'], status='swift-wrapper',
                     managed='SwiftBindings.RealityKit.' + method, imports=links)
        emitter.report.append(entry)
        symbol = paths[0]
        if symbol in versioned:
            minimum = row['introduced'] if row['status'] == 'introduced-later' else None
            emitter.wrappers[len(emitter.swift)] = (symbol, entry, minimum)
            emitter.swift.append(versioned.pop(symbol))
        elif row['status'] != 'available':
            raise ValueError('Review new availability requirement for ' + name)
    if versioned:
        raise ValueError(f'Unmapped Swift wrappers: {sorted(versioned)}')
