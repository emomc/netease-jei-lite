# -*- coding: utf-8 -*-
"""Explicit information cards for dynamic operations, never fake recipe outputs."""
from RecipeViewer.catalog import text, sequence, encoded
import copy

OWNER = 'recipe_viewer:information'
TYPES = (
    {'id': OWNER + '/enchanting', 'title': u'附魔', 'icon': {'id': 'minecraft:enchanting_table'}},
    {'id': OWNER + '/anvil', 'title': u'铁砧', 'icon': {'id': 'minecraft:anvil'}},
    {'id': OWNER + '/grindstone', 'title': u'砂轮', 'icon': {'id': 'minecraft:grindstone'}},
    {'id': OWNER + '/fueling', 'title': u'燃料', 'icon': {'id': 'minecraft:coal'}},
    {'id': OWNER + '/composting', 'title': u'堆肥', 'icon': {'id': 'minecraft:composter'}},
    {'id': OWNER + '/smithing_trim', 'title': u'盔甲纹饰', 'icon': {'id': 'minecraft:smithing_table'}})

ENCHANT_IDS = ('protection','fire_protection','feather_falling','blast_protection','projectile_protection',
    'thorns','respiration','depth_strider','aqua_affinity','sharpness','smite','bane_of_arthropods',
    'knockback','fire_aspect','looting','efficiency','silk_touch','unbreaking','fortune','power','punch',
    'flame','infinity','luck_of_the_sea','lure','frost_walker','mending','binding','vanishing','impaling',
    'riptide','loyalty','channeling','multishot','piercing','quick_charge','soul_speed','swift_sneak',
    'wind_burst','density','breach')
SLOTS = {'armor_head': u'头盔', 'armor_torso': u'胸甲', 'armor_legs': u'护腿', 'armor_feet': u'靴子',
    'sword': u'剑', 'axe': u'斧', 'pickaxe': u'镐', 'shovel': u'锹', 'hoe': u'锄', 'bow': u'弓',
    'crossbow': u'弩', 'trident': u'三叉戟', 'fishing_rod': u'钓鱼竿', 'elytra': u'鞘翅',
    'mace': u'重锤', 'shears': u'剪刀', 'shield': u'盾牌', 'all': u'可附魔物品',
    'all_armor': u'盔甲', 'all_tools': u'工具', 'all_weapons': u'武器', 'breakable': u'有耐久的物品'}

def enchant_name(value):
    name=value.split(':')[-1]
    return {'curse_of_binding':'binding','binding_curse':'binding',
            'curse_of_vanishing':'vanishing','vanishing_curse':'vanishing'}.get(name,name)

def card(type_id, title, lines, index=0):
    return {'id': type_id + '/' + str(index), 'type': type_id, 'information': True,
            'title': title, 'inputs': [], 'outputs': [], 'time': 0, 'time_known': False,
            'conditions': [], 'note': u'\n'.join(lines)}

def build(catalog, item_comp, logger=None, registry=None):
    from RecipeViewer.operations import ENCHANT_NAMES
    names = dict(zip(ENCHANT_IDS, ENCHANT_NAMES))
    names.update(curse_of_binding=u'绑定诅咒', curse_of_vanishing=u'消失诅咒')
    catalog.register_provider(OWNER, 'native-information-v1', 1, u'原生操作信息')
    for definition in TYPES: catalog.register_recipe_type(OWNER, definition)
    catalog.replace_catalog(OWNER, 1, [])
    rows = {
        TYPES[1]['id']: [card(TYPES[1]['id'], u'修复、合并附魔与重命名', [
            u'将需要处理的物品放入原生铁砧。', u'支持修复、附魔合并、附魔书应用与重命名。',
            u'可用组合、输出、经验及既往操作惩罚以原生铁砧预览为准。',
            u'取出铁砧结果后，可在本分类查看该次输入、输出与附魔。',
            u'最近操作仅在本次游戏中保留；不会改变物品或自动执行。'])],
        TYPES[2]['id']: [card(TYPES[2]['id'], u'修复与去除附魔', [
            u'砂轮可处理物品修复和可移除附魔。', u'诅咒与实际返还经验以原生砂轮预览为准。',
            u'取出结果后，本分类显示实际输入、输出和返还经验。'])]}
    overview = card(TYPES[0]['id'], u'附魔台与已登记附魔', [
        u'附魔选项受物品、书架、等级和当前随机状态影响。',
        u'将物品放入附魔台后，本分类显示当前选项与解锁等级。',
        u'解锁等级不是扣除等级；实际扣除以原生附魔台为准。'])
    entries = []
    try:
        raw = item_comp.GetAllEnchantsInfo()
        if registry is not None:registry[:]=copy.deepcopy(sequence(raw or [],1024))
        if logger is not None: logger('enchantment_sample', {'entries': raw[:2] if isinstance(raw, list) else raw})
        for i, value in enumerate(sequence(raw or [], 1024)):
            if not isinstance(value, dict): continue
            key = value.get('identifier', '').split(':')[-1]
            name = value.get('display_name', value.get('name', names.get(key, value.get('identifier', u'附魔'))))
            name = text(name if isinstance(name, (str, type(u''))) else str(name), 160)
            lines = []
            level = value.get('max_level', value.get('maxLevel'))
            if level is not None: lines.append(u'最高等级：' + str(level))
            slots = value.get('primary_slots', value.get('slots', []))
            if isinstance(slots, (list, tuple)) and slots:
                lines.append(u'主要适用：' + u'、'.join(SLOTS.get(s, u'特殊装备') for s in slots))
            if value.get('is_curse'): lines.append(u'诅咒附魔，砂轮无法移除。')
            elif 'is_curse' in value: lines.append(u'可以通过砂轮移除。')
            if value.get('is_treasure_only') or value.get('is_discoverable') is False:
                lines.append(u'不能直接从附魔台获得。')
            conflicts = value.get('incompatible', [])
            if isinstance(conflicts, (list, tuple)) and conflicts:
                lines.append(u'不兼容：' + u'、'.join(names.get(s.split(':')[-1], s) for s in conflicts))
            entries.append(card(TYPES[0]['id'], name, lines, i + 1))
    except (AttributeError, RuntimeError, ValueError, TypeError) as error:
        overview['note'] += u'\n当前附魔信息未读取成功。'
        if logger is not None: logger('enchantment_error', {'reason': str(error)})
    rows[TYPES[0]['id']] = [overview] + entries
    return rows
