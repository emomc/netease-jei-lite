# -*- coding: utf-8 -*-
"""Station lookup IDs and potion subtype codec; contains no recipe results."""
import copy
POTION_NAMES = ('water', 'mundane', 'long_mundane', 'thick', 'awkward', 'nightvision',
    'long_nightvision', 'invisibility', 'long_invisibility', 'leaping', 'long_leaping',
    'strong_leaping', 'fire_resistance', 'long_fire_resistance', 'swiftness', 'long_swiftness',
    'strong_swiftness', 'slowness', 'long_slowness', 'water_breathing', 'long_water_breathing',
    'healing', 'strong_healing', 'harming', 'strong_harming', 'poison', 'long_poison',
    'strong_poison', 'regeneration', 'long_regeneration', 'strong_regeneration', 'strength',
    'long_strength', 'strong_strength', 'weakness', 'long_weakness', 'wither', 'turtle_master',
    'long_turtle_master', 'strong_turtle_master', 'slow_falling', 'long_slow_falling',
    'strong_slowness', 'wind_charged', 'weaving', 'oozing', 'infested')
POTION_AUX = dict((name, index) for index, name in enumerate(POTION_NAMES))
COOKING_TAGS = ('furnace', 'blast_furnace', 'smoker', 'campfire', 'soul_campfire')

def expanded_queries(base):
    jobs = set(base)
    for tag, name, aux in base:
        if tag == 'furnace':
            for station in COOKING_TAGS:
                jobs.add((station, name, aux))
        if tag == 'crafting_table':
            jobs.add(('stonecutter', name, aux))
    for name in POTION_NAMES:
        for prefix in ('potion_type', 'splash_potion_type', 'lingering_potion_type'):
            jobs.add(('brewing_stand', 'minecraft:' + prefix + ':' + name, 0))
    for name in ('potion', 'splash_potion', 'lingering_potion'):
        jobs.add(('brewing_stand', 'minecraft:' + name, 0))
    for name in ('axe', 'boots', 'chestplate', 'helmet', 'hoe', 'leggings', 'pickaxe', 'shovel', 'sword'):
        jobs.add(('smithing_table', 'minecraft:netherite_' + name, 0))
    for name in ('filled_map', 'empty_map', 'map'):
        jobs.add(('cartography_table', 'minecraft:' + name, 0))
    return tuple(sorted(jobs, key=lambda row: (0 if row[0] in ('crafting_table', 'furnace') else 1, row)))

def potion_item(name):
    parts = name.lower().split(':')
    if len(parts) == 3 and parts[0] == 'minecraft' and parts[1] in ('potion_type', 'splash_potion_type', 'lingering_potion_type'):
        variant = parts[2].replace('night_vision', 'nightvision')
        if variant not in POTION_AUX:
            raise ValueError('unknown native potion subtype: ' + variant)
        return {'id': 'minecraft:' + parts[1][:-5], 'aux': POTION_AUX[variant]}
    return None

def brewing_variants(raw, tag):
    if tag != 'brewing_stand' or not isinstance(raw, dict): return [raw]
    key = 'minecraft:recipe_brewing_container' if 'minecraft:recipe_brewing_container' in raw else None
    body = raw[key] if key else raw
    if not isinstance(body, dict): return [raw]
    source, target = body.get('input'), body.get('output')
    containers = ('minecraft:potion', 'minecraft:splash_potion', 'minecraft:lingering_potion')
    if source not in containers or target not in containers: return [raw]
    # The enabled native generic bottle conversion preserves potion contents.
    # Expand its subtype relation, not a separate hardcoded brewing recipe.
    result = []
    for name in POTION_NAMES:
        value = copy.deepcopy(raw); entry = value[key] if key else value
        entry['input'] = source + '_type:' + name
        entry['output'] = target + '_type:' + name
        result.append(value)
    return result

# A bounded work list, not a truncation of discovery at 4096 queries.
AUTO_RECIPE_TAGS=('crafting_table','furnace','stonecutter','blast_furnace','smoker','campfire','soul_campfire')
MAX_QUERY_JOBS=131072

def supplemental_queries(base,ids):
    """Query standard engine recipes for every loaded creative namespace."""
    from RecipeViewer.catalog import identifier, ContractError, sequence
    jobs=list(base);seen=set(jobs);names=set()
    for raw in sequence(ids,16384):
        try:name=identifier(raw)
        except ValueError:continue
        if name!='minecraft:air':names.add(name)
    # Publish mod namespaces before scanning the remaining vanilla targets.
    for name in sorted(names,key=lambda n:(n.startswith('minecraft:'),n)):
        for tag in AUTO_RECIPE_TAGS:
            job=(tag,name,0)
            if job not in seen:
                if len(jobs)>=MAX_QUERY_JOBS:raise ContractError('automatic recipe query capacity exceeded')
                jobs.append(job);seen.add(job)
    return jobs
