# -*- coding: utf-8 -*-
"""Crafting presentation only. Never remove results from the live catalog.

ModSDK result arrays carry no generic crafting-remainder marker. The verified
compatibility rule below is data, not a dependency on a content mod. Both the
native identity and complete item/count signature must match. Unknown additional
results remain visible, including buckets and bottles produced by other recipes.
Source: FD e854d56d4eea8dc120650d43da0d1472711797ad milk_bucket_from_bottles
and ModItems.drinkItem's GLASS_BOTTLE crafting remainder.
"""

NATIVE_CRAFTING='recipe_viewer:vanilla/crafting_table'
VERIFIED_RETURNS=(
    (u'引擎启用配方 · fd_port:milk_bucket_from_bottles',
     (('fd_port:milk_bottle',0,4),('minecraft:bucket',0,1)),
     (('minecraft:milk_bucket',0,1,1),('minecraft:glass_bottle',0,4,1))),
)


def display_outputs(row):
    outputs=row['outputs']
    if len(outputs)==1 or row['type']!=NATIVE_CRAFTING:return outputs
    rules=[r for r in VERIFIED_RETURNS if r[0]==row.get('note')]
    if not rules:return outputs
    counts={}
    for slot in row['inputs']:
        if slot['role']!='ingredient' or len(slot['items'])!=1:return outputs
        choice=slot['items'][0];key=(choice['id'],choice['aux'])
        counts[key]=counts.get(key,0)+slot['count']
    inputs=tuple(sorted((name,aux,count) for (name,aux),count in counts.items()))
    results=tuple((v['id'],v['aux'],v['count'],v.get('probability',1)) for v in outputs)
    if any(inputs==r[1] and results==r[2] for r in rules):return outputs[:1]
    return outputs


def is_grid(row):
    return bool(row and row.get('grid') is not None and row['type'] not in (
        'recipe_viewer:vanilla/stonecutter','recipe_viewer:vanilla/cartography_table',
        'recipe_viewer:vanilla/smithing_table'))


def compact_grid(row):
    return is_grid(row) and len(display_outputs(row))<=6
