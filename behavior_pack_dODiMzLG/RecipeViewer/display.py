# -*- coding: utf-8 -*-
"""Owner-scoped display contributions and masks; never change gameplay."""
import copy
from RecipeViewer.catalog import TEXT, MAX_ITEMS, MAX_RECIPES, ContractError, fields, identifier, item, sequence

RULE_FIELDS=('items','hidden','recipes','types')
MAX_TYPE_MASKS=2048


def ids_steps(values, maximum):
    result=[];seen=set()
    for index,raw in enumerate(sequence(values,maximum)):
        value=identifier(raw)
        if value in seen:raise ContractError('duplicate display ID')
        seen.add(value);result.append(value)
        if index%16==15:yield None
    yield result


def ids(values,maximum):
    for result in ids_steps(values,maximum):pass
    return result


def rows_steps(values, metadata):
    result = []; seen = set()
    for index, raw in enumerate(sequence(values, MAX_ITEMS)):
        if isinstance(raw, TEXT):
            raw = {'id': raw} if metadata else {'id': raw, 'aux': '*'}
        row = item(raw, metadata=metadata, wildcard=not metadata)
        key = (row['id'], row['aux'])
        if key in seen:
            raise ContractError('duplicate display item')
        seen.add(key); result.append(row)
        if index % 16 == 15: yield None
    yield result


def rows(values, metadata):
    for result in rows_steps(values, metadata): pass
    return result


def validate_steps(value):
    fields(value, RULE_FIELDS, ('items', 'hidden'))
    for added in rows_steps(value['items'], True):
        if added is None: yield None
    for hidden in rows_steps(value['hidden'], False):
        if hidden is None: yield None
    result={'items': added, 'hidden': hidden}
    for field,maximum in [('recipes',MAX_RECIPES),('types',MAX_TYPE_MASKS)]:
        if field in value:
            for values in ids_steps(value[field],maximum):
                if values is None:yield None
            result[field]=values
    yield result


def validate(value):
    for result in validate_steps(value): pass
    return result


def added(provider):
    return provider.get('display', {}).get('items', ())


def hidden_keys(providers):
    for result in hidden_keys_steps(providers): pass
    return result


def hidden_keys_steps(providers):
    result=set();count=0
    for provider in providers.values():
        for row in provider.get('display',{}).get('hidden',()):
            result.add((row['id'],row['aux']));count+=1
            if count%32==0:yield None
    yield result


def rule_count(providers):
    return sum(sum(len(values) for values in p.get('display',{}).values()) for p in providers.values())


def recipe_masks_steps(providers):
    recipes=set();types=set();known=set();count=0
    for p in providers.values():
        for definition in p['types']:known.add(definition['id'])
        for field,target in [('recipes',recipes),('types',types)]:
            for value in p.get('display',{}).get(field,()):
                target.add(value);count+=1
                if count%32==0:yield None
    yield (recipes,types,known)


def visible_recipe(row,masks):
    return row['id'] not in masks[0] and row['type'] not in masks[1]


def masked(row, hidden):
    aux = row.get('aux', 0)
    if aux == '*': aux = 0
    return (row['id'], '*') in hidden or (row['id'], aux) in hidden


def update(catalog, owner, operation, values=()):
    owner = identifier(owner)
    if owner.startswith('recipe_viewer:'):
        raise ContractError('viewer provider namespace is reserved for display rules')
    current = catalog._providers.get(owner)
    previous = current.get('display', {'items': [], 'hidden': []}) if current else {'items': [], 'hidden': []}
    definition = dict((k,list(v)) for k,v in previous.items())
    mask_field='recipes' if operation.endswith('_recipes') else 'types' if operation.endswith('_types') else None
    normalized = ids(values,MAX_RECIPES if mask_field=='recipes' else MAX_TYPE_MASKS) if mask_field else rows(values, operation in ('add', 'replace'))
    if mask_field:
        original=set(definition.get(mask_field,()))
        result=original|set(normalized) if operation.startswith('hide_') else original-set(normalized)
        if len(result)>(MAX_RECIPES if mask_field=='recipes' else MAX_TYPE_MASKS):raise ContractError('too many display masks')
        if result:definition[mask_field]=sorted(result)
        else:definition.pop(mask_field,None)
    elif operation in ('add', 'hide'):
        field = 'items' if operation == 'add' else 'hidden'
        merged = dict(((r['id'], r['aux']), r) for r in definition[field])
        merged.update(((r['id'], r['aux']), r) for r in normalized)
        if len(merged) > MAX_ITEMS: raise ContractError('too many display rules')
        definition[field] = [merged[k] for k in sorted(merged, key=lambda k: (k[0], str(k[1])))]
    elif operation == 'replace': definition['items'] = normalized
    elif operation in ('remove', 'show'):
        field = 'items' if operation == 'remove' else 'hidden'
        patterns=set((r['id'],r['aux']) for r in normalized)
        definition[field] = [r for r in definition[field] if
            (r['id'],r['aux']) not in patterns and (r['id'],'*') not in patterns]
    elif operation == 'clear': definition = {'items': [], 'hidden': []}
    else: raise ContractError('unknown display operation')
    if definition == previous: return False
    provider = dict(current) if current else {
        'owner': owner, 'version': 'display-v1', 'title': owner, 'types': [],
        'revision': -1, 'recipes': [], 'items': []}
    if any(definition.values()): provider['display'] = definition
    else: provider.pop('display', None)
    candidate = dict(catalog._providers); candidate[owner] = provider
    catalog._commit(candidate)
    return True


def describe(catalog, owner):
    owner = identifier(owner)
    return copy.deepcopy(catalog._providers.get(owner, {}).get('display', {'items': [], 'hidden': []}))
