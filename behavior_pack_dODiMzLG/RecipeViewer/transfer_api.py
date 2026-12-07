# -*- coding: utf-8 -*-
"""Transfer capabilities and trusted local request adapters; no inventory APIs."""
import re
from RecipeViewer.catalog import fields, text, identifier, owned, sequence, ContractError

NATIVE_CONTEXTS = ('inventory_screen', 'crafting_screen')
NATIVE_TYPE = 'recipe_viewer:vanilla/crafting_table'
MAX_HANDLERS = 64


def context_name(value):
    value=text(value,160)
    if re.match(r'^[a-z0-9_]+(?:\.[a-z0-9_]+)?$',value):return value
    return identifier(value)


def validate_transfer(value):
    fields(value, ('handler', 'contexts', 'supports_max','supports_partial','supports_preview','supports_top_up'), ('handler',))
    handler = value['handler']
    if handler not in ('native_crafting', 'provider'):
        raise ContractError('unsupported transfer handler')
    raw = value.get('contexts', NATIVE_CONTEXTS if handler == 'native_crafting' else [])
    contexts = []
    for context in sequence(raw, 8, 1):
        context = text(context, 160)
        if context not in NATIVE_CONTEXTS:
            if handler == 'native_crafting':
                raise ContractError('native crafting requires a native grid context')
            context = context_name(context)
        if context in contexts:
            raise ContractError('duplicate transfer context')
        contexts.append(context)
    maximum = value.get('supports_max', handler == 'native_crafting')
    if not isinstance(maximum, bool):
        raise ContractError('supports_max must be bool')
    result={'handler': handler, 'contexts': contexts, 'supports_max': maximum}
    for name in ('supports_partial','supports_preview','supports_top_up'):
        if name in value:
            if not isinstance(value[name],bool):raise ContractError('transfer flags must be bool')
            if handler=='native_crafting' and value[name] is False:raise ContractError('built-in native capability cannot be disabled by metadata')
            result[name]=value[name]
    return result


def binding(catalog, recipe, context):
    """Resolve committed capability, never trust executable client recipe data."""
    if recipe is None or not catalog.is_recipe_visible(recipe):
        return None
    definition = catalog.recipe_type(recipe['type'])
    capability = (definition or {}).get('transfer')
    if capability is None and recipe['type'] == NATIVE_TYPE:
        capability = {'handler': 'native_crafting', 'contexts': list(NATIVE_CONTEXTS), 'supports_max': True}
    if capability is None or context not in capability['contexts']:
        return None
    if capability['handler'] == 'native_crafting':
        if recipe.get('grid') is None or not all(s['role'] == 'ingredient' for s in recipe['inputs']):
            return None
    return capability


class TransferHandlers(object):
    """Callbacks are registered by installed client mods, never by catalog/RPC."""
    def __init__(self):
        self.handlers = {}

    def register(self, owner, type_id, request, preview=None):
        owner = identifier(owner); type_id = owned(type_id, owner)
        if not callable(request) or (preview is not None and not callable(preview)):
            raise ValueError('transfer adapters must be local callables')
        value = (owner, request, preview)
        previous = self.handlers.get(type_id)
        if previous == value:
            return False
        if previous is not None:
            raise ValueError('remove transfer adapter before replacing it')
        if len(self.handlers) >= MAX_HANDLERS:
            raise ValueError('too many transfer adapters')
        self.handlers[type_id] = value
        return True

    def remove(self, owner, type_id):
        owner = identifier(owner); type_id = owned(type_id, owner)
        if type_id not in self.handlers:
            return False
        if self.handlers[type_id][0] != owner:
            raise ValueError('foreign transfer adapter')
        del self.handlers[type_id]
        return True

    def get(self, type_id):
        return self.handlers.get(type_id)

    def clear(self):
        self.handlers.clear()
