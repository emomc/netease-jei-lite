# -*- coding: utf-8 -*-
"""JEI default: mod name, ingredient type (all stacks), creative creation order.

The SDK exposes registered IDs in an unspecified enumeration order. Vanilla
creative positions come from the installed game's frozen creative catalog;
provider/recipe insertion order is the fallback, never the SDK enumeration.
Mod creative catalogs override provider order; SDK category/type metadata is a
coarse fallback for automatically discovered mod stacks, never an ID heuristic.
"""
from RecipeViewer.creative_order import position
from RecipeViewer.mod_creative import position as mod_position,semantic_group

def row_key(row):
    aux=row.get('aux',0)
    return (row['id'],0 if aux=='*' else aux,tuple(tuple(e) for e in row.get('enchantData',[])))

def creation_order(providers,extra=()):
    result=None
    for value in creation_order_steps(providers,extra):
        if value is not None:result=value
    return result


def creation_order_steps(providers, extra=()):
    result={};bases={};work=0
    def remember(row,index):
        key=row_key(row)
        if key not in result:result[key]=index+(0,0)
        if row['id'] not in bases:bases[row['id']]=index
    owners=sorted(providers,key=lambda owner:(owner.startswith('recipe_viewer:'),owner))
    for owner_index,owner in enumerate(owners):
        for index,row in enumerate(providers[owner]['items']):
            remember(row,(4 if owner.startswith('recipe_viewer:') else 1,owner_index,index));work+=1
            if work%32==0:yield None
    for owner_index,owner in enumerate(owners):
        index=0
        for definition in providers[owner]['types']:
            if 'icon' in definition:remember(definition['icon'],(2,owner_index,index));index+=1
        for recipe in providers[owner]['recipes']:
            for slot in recipe['inputs']:
                for row in slot['items']:
                    remember(row,(2,owner_index,index));index+=1;work+=1
                    if work%32==0:yield None
            for row in recipe['outputs']:
                remember(row,(2,owner_index,index));index+=1;work+=1
                if work%32==0:yield None
    for index,row in enumerate(extra):
        work+=1
        if work%32==0:yield None
        key=row_key(row)
        if key not in result:
            # Distinct operation subtypes remain adjacent to their registered ID,
            # in the operation registry's order, never folded into a fake item.
            result[key]=bases.get(row['id'],(3,0,index))+(1,index)
    yield result

def mod_name(row):
    namespace=row['id'].split(':',1)[0]
    return u'Minecraft' if namespace=='minecraft' else row.get('mod_name',namespace)


def creative_rank(row,aliases,created_index,metadata=None,catalogs=None):
    value=position(row)
    for alias in aliases:
        candidate=position(alias)
        if candidate is not None and (value is None or candidate<value):value=candidate
    # Actual catalog positions include ID:aux subtypes. The trailing provider
    # rank keeps operation samples adjacent to their native creative entry.
    if value is not None:return (0,value)+created_index
    candidates=[v for v in [mod_position(r,catalogs or {}) for r in [row]+list(aliases)] if v is not None]
    if candidates:return (0,)+min(candidates)+created_index
    if row['id'].split(':',1)[0]!='minecraft' and created_index[0]!=1:
        info=(metadata or {}).get((row['id'],row.get('aux',0)),(metadata or {}).get((row['id'],0),{}))
        group=semantic_group(info)
        if group is not None:return (2,)+group+created_index
    return (1 if created_index[0]==1 else 3,)+created_index

def item_order(row, metadata=None, created_index=None):
    # SDK itemCategory/itemType denote stack categories, not JEI ingredient
    # types. All current gallery ingredients are item stacks (type index 0).
    name=mod_name(row)
    return (0 if name==u'Minecraft' else 1,name,0,created_index or (3,0,0,0,0))
