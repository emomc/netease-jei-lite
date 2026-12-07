# -*- coding: utf-8 -*-
"""Display-only Bedrock state/legacy aliases for the 3.9 / 1.21.120 target.

Never use these rules for inventory matching or recipe execution. Direction and
redstone bits describe placed blocks, not additional creative item subtypes.
Primary identity uses SDK-proven states and JEI's item + semantic subtype rule.
The previous bounded compatibility fallback is retained for old/missing server
metadata, not extended for new IDs. Recipes keep their original aux values.
"""
from RecipeViewer.catalog import INTEGER

# These are placement/activation properties, not material or item variants.
# Unknown state names are retained. Only vanilla states are interpreted here;
# a content provider's custom aux values remain its declared subtypes.
PLACEMENT_STATES=frozenset(('facing_direction','direction','pillar_axis',
    'weirdo_direction','minecraft:cardinal_direction','minecraft:facing_direction',
    'minecraft:vertical_half','vertical_half','top_slot_bit','upside_down_bit',
    'open_bit','door_hinge_bit','upper_block_bit','triggered_bit','toggle_bit'))


def project_states(name,states,base):
    """Project dictionaries already validated at the SDK/network boundary."""
    if not name.startswith('minecraft:') or states is None or base is None or set(states)!=set(base):return None
    subtype=tuple(sorted((k,type(v).__name__,v) for k,v in states.items() if k not in PLACEMENT_STATES))
    return (name,subtype)


def semantic_stack(row,metadata,cache=None,revision=0):
    """Upstream ingredient UID adapted to SDK-proven vanilla block states."""
    if not row['id'].startswith('minecraft:'):return None
    key=(row['id'],row.get('aux',0));info=metadata.get(key,{})
    if 'block_states' not in info or 'block_base_states' not in info:
        if cache is not None:cache.pop(key,None)
        return None
    states=info['block_states'];base=info['block_base_states']
    stamp=info.get('block_state_revision',revision)
    prepared=info.get('_semantic_profile')
    if prepared is not None and prepared[0]==stamp:
        if cache is not None:cache.pop(key,None)
        return prepared[1]
    previous=cache.get(key) if cache is not None else None
    if previous is not None and previous[0] is info and previous[1] is states and previous[2] is base and previous[3]==stamp:
        return previous[4]
    from RecipeViewer.item_states import state_dict
    try:
        result=project_states(row['id'],state_dict(states),state_dict(base))
    except (ValueError,TypeError):result=None
    if cache is not None:cache[key]=(info,states,base,stamp,result)
    return result


def resolve_identities(rows,metadata,semantic_cache=None,revision=0):
    result=None
    for value in resolve_identities_steps(rows,metadata,semantic_cache,revision):
        if value is not None:result=value
    return result


def resolve_identities_steps(rows,metadata,semantic_cache=None,revision=0):
    """Union proven state/codec/native aliases in linear passes, retaining NBT.

    Conflicting known subtypes make a renderer-ID bucket ambiguous, so that
    bucket cannot prove any aliases. Names and pixels are never evidence.
    """
    parents={};primary={};native={};semantics={};active=set();work=0
    def find(key):
        path=[]
        while parents[key]!=key:path.append(key);key=parents[key]
        for value in path:parents[value]=key
        return key
    def union(left,right):
        parents[find(right)]=find(left)
    for row in rows:
        work+=1
        if work%32==0:yield None
        ench=tuple(tuple(e) for e in row.get('enchantData',[]))
        key=(row['id'],row.get('aux',0),ench)
        if row.get('subtype'):
            key=key+(row['subtype'],)
            if key in parents:continue
            parents[key]=key;semantics[key]=None
            continue
        if key in parents:continue
        active.add(key[:2])
        parents[key]=key
        semantic=semantic_stack(row,metadata,semantic_cache,revision);semantics[key]=semantic
        codec=display_stack(row) if semantic is None else None
        token=('semantic',semantic,ench) if semantic is not None else ('codec',codec,ench) if codec is not None else ('raw',key)
        if token in primary:union(primary[token],key)
        else:primary[token]=key
        value=metadata.get(key[:2],{}).get('id_aux')
        if isinstance(value,INTEGER) and not isinstance(value,bool) and value>0:
            native.setdefault((value,ench),[]).append(key)
    conflicts=0
    for keys in native.values():
        work+=1
        if work%32==0:yield None
        proven=set()
        for key in keys:
            if semantics[key] is not None:proven.add(semantics[key])
            work+=1
            if work%32==0:yield None
            if len(proven)>1:break
        if len(proven)>1:
            conflicts+=1;continue
        for key in keys[1:]:
            union(keys[0],key);work+=1
            if work%32==0:yield None
    if semantic_cache is not None:
        for key in list(semantic_cache):
            work+=1
            if work%32==0:yield None
            if key not in active:semantic_cache.pop(key,None)
    result={}
    for key in parents:
        result[key]=('resolved',find(key));work+=1
        if work%32==0:yield None
    yield result,{'native_subtype_conflicts':conflicts}

# Historical 3.9 fallback. New blocks must use semantic_stack, not this list.
STATE_LIMITS = {
    'minecraft:dispenser': 16, 'minecraft:dropper': 16,
    'minecraft:hopper': 16,
    'minecraft:piston': 8, 'minecraft:sticky_piston': 8,
    'minecraft:chest': 8, 'minecraft:trapped_chest': 8,
    'minecraft:ender_chest': 8,
}
CHEST_BOATS = tuple('minecraft:' + name for name in (
    'oak_chest_boat', 'spruce_chest_boat', 'birch_chest_boat',
    'jungle_chest_boat', 'acacia_chest_boat', 'dark_oak_chest_boat',
    'mangrove_chest_boat', 'bamboo_chest_raft'))


def display_stack(row):
    """Known canonical (ID, aux), or None; never invent a catalog entry."""
    name = row['id']; aux = row.get('aux', 0)
    if not isinstance(aux, INTEGER) or isinstance(aux, bool):
        return None
    if name in STATE_LIMITS and 0 <= aux < STATE_LIMITS[name]:
        return (name, 0)
    if name == 'minecraft:chest_boat' and 0 <= aux < len(CHEST_BOATS):
        return (CHEST_BOATS[aux], 0)
    if name in CHEST_BOATS and aux == 0:
        return (name, 0)
    return None
