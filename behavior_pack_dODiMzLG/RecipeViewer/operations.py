# -*- coding: utf-8 -*-
"""Private session operation views; never register instance/NBT as fixed recipes."""
import copy
from RecipeViewer.catalog import identifier, integer, text, encoded, sequence
from RecipeViewer.information import OWNER

# Display labels from the pinned ModSDK EnchantType enum; no gameplay formulas.
ENCHANT_NAMES = (u'保护', u'火焰保护', u'摔落保护', u'爆炸保护', u'弹射物保护', u'荆棘',
    u'水下呼吸', u'深海探索者', u'水下速掘', u'锋利', u'亡灵杀手', u'节肢杀手', u'击退',
    u'火焰附加', u'抢夺', u'效率', u'精准采集', u'耐久', u'时运', u'力量', u'冲击', u'火矢',
    u'无限', u'海之眷顾', u'饵钓', u'冰霜行者', u'经验修补', u'绑定诅咒', u'消失诅咒',
    u'穿刺', u'激流', u'忠诚', u'引雷', u'多重射击', u'穿透', u'快速装填', u'灵魂疾行',
    u'迅捷潜行', u'风爆', u'致密', u'破甲')


def stack(raw):
    if not isinstance(raw, dict) or raw.get('count', 0) == 0:
        return None
    if len(encoded(raw)) > 16384:
        raise ValueError('operation item exceeds limit')
    name = identifier(raw.get('newItemName', raw.get('itemName', '')))
    if name == 'minecraft:air': return None
    value = {'id': name, 'aux': integer(raw.get('newAuxValue', raw.get('auxValue', 0)), 0, 32767),
             'count': integer(raw.get('count', 1), 1, 1000000), 'probability': 1}
    for key in ('enchantData', 'modEnchantData'):
        value[key] = enchantments(raw.get(key, []), key == 'modEnchantData')
    if 'durability' in raw:
        value['durability'] = integer(raw['durability'], 0, 2147483647)
    if isinstance(raw.get('userData'), dict): value['userData'] = copy.deepcopy(raw['userData'])
    return value


def enchantments(raw, custom=False):
    result = []
    for pair in sequence(raw, 64):
        if not isinstance(pair, (tuple, list)) or len(pair) != 2: raise ValueError('bad enchantment pair')
        key = text(pair[0], 160) if custom else integer(pair[0], 0, 65535)
        result.append((key, integer(pair[1], 1, 32767)))
    return result


def row(station, inputs, output, title, note, key):
    return {'id': OWNER + '/' + station + '/' + str(key), 'type': OWNER + '/' + station,
            'dynamic': True, 'title': title, 'inputs': [
                {'items': [copy.deepcopy(i)], 'role': 'ingredient', 'count': 1}
                for i in inputs if i], 'outputs': [copy.deepcopy(output)],
            'time': 0, 'time_known': False, 'conditions': [], 'note': note}


class Operations(object):
    def __init__(self):
        self.serial = 0; self._history = []; self._options = []
        self._metadata={};self._enchants=[];self._examples={};self._books=[]
        self._special=None;self._special_types={};self._special_items={}

    def set_examples(self,metadata,enchants):
        self._metadata=metadata;self._enchants=enchants;self._examples={};self.serial+=1
        self._special=None
        from RecipeViewer.information import ENCHANT_IDS, enchant_name
        self._books=[]
        for e in enchants:
            name=enchant_name(e.get('identifier',''));level=e.get('max_level',1)
            if name not in ENCHANT_IDS or not isinstance(level,int) or isinstance(level,bool) or not 1<=level<=10:continue
            code=ENCHANT_IDS.index(name)
            for n in range(1,level+1):
                self._books.append({'id':'minecraft:enchanted_book','aux':0,'enchantData':[(code,n)],
                    'name':u'附魔书 · '+ENCHANT_NAMES[code]+u' '+str(n),'mod_name':u'Minecraft'})

    def examples(self,value):
        key=(value['id'],value.get('aux',0))
        if key not in self._examples:
            from RecipeViewer.enchanting import book_examples
            if len(self._examples)>=128:self._examples={}
            self._examples[key]=book_examples({'id':key[0],'aux':key[1]},self._metadata.get(key,{}),self._enchants)
        return self._examples[key]

    def result(self, station, args):
        if station not in ('anvil', 'grindstone'): raise ValueError('unknown operation')
        source = stack(args.get('oldItemDict'))
        material = stack(args.get('materialItemDict' if station == 'anvil' else 'additionalItemDict'))
        output = stack(args.get('itemDict' if station == 'anvil' else 'newItemDict'))
        if source is None or output is None: return False
        note = u'本次实际操作记录；输入图标表示物品种类，不表示材料消耗数量。'
        if station == 'anvil':
            title = u'铁砧 · 已完成的操作'
            if args.get('itemShowName'): output['display_name'] = text(args['itemShowName'], 160)
            note += u'\n经验消耗未提供；再次操作的费用可能不同。'
        else:
            title = u'砂轮 · 已完成的操作'
            if 'exp' in args: note += u'\n本次返还经验：' + str(integer(args['exp'], 0, 2147483647))
        value = row(station, [source, material], output, title, note, self.serial + 1)
        self._history.append(value); self._history = self._history[-32:]; self.serial += 1
        return True

    def enchanting(self, args):
        source = stack(args.get('item'))
        options = sequence(args.get('options', []), 3)
        values = []
        for index, option in enumerate(options):
            if source is None: break
            if not isinstance(option, dict): raise ValueError('bad enchantment option')
            cost = integer(option.get('cost'), 0, 2147483647)
            if cost <= 0: continue
            output = copy.deepcopy(source)
            output['count'] = 1
            output['enchantData'] = enchantments(option.get('enchantData', []))
            output['modEnchantData'] = enchantments(option.get('modEnchantData', []), True)
            if not output['enchantData'] and not output['modEnchantData']: continue
            if source['id'] == 'minecraft:book': output['id'] = 'minecraft:enchanted_book'
            note = u'当前附魔台选项 ' + str(index + 1) + u'\n解锁等级：' + str(cost)
            note += u'\n解锁等级不等于扣除等级；材料和实际扣除以附魔台为准。\n更换物品或关闭附魔台后失效。'
            values.append(row('enchanting', [source], output, u'附魔台 · 当前选项', note, 'option_' + str(index)))
        self._options = values; self.serial += 1

    def clear_options(self):
        if self._options: self._options = []; self.serial += 1

    def clear(self):
        self._history = []; self._options = []; self.serial += 1

    def for_type(self, type_id):
        self._ensure_special()
        rows=[r for r in self._options + list(reversed(self._history)) if r['type'] == type_id]
        rows+=self._special_types.get(type_id,[])
        if type_id==OWNER+'/anvil':rows+=self.examples({'id':'minecraft:diamond_sword','aux':0})
        return copy.deepcopy(rows)

    def find(self, value, mode):
        self._ensure_special()
        found = list(self._special_items.get((value['id'],value.get('aux',0),mode),[]))
        examples=self.examples(value)
        if value['id']=='minecraft:enchanted_book':
            if value.get('enchantData') and mode=='uses':
                from RecipeViewer.enchanting import book_examples
                from RecipeViewer.information import ENCHANT_IDS, enchant_name
                code,level=value['enchantData'][0]
                registry=[e for e in self._enchants if enchant_name(e.get('identifier',''))==ENCHANT_IDS[code]]
                examples=[]
                for key,info in sorted(self._metadata.items()):
                    if info.get('enchant_slot_type'):
                        examples.extend(r for r in book_examples({'id':key[0],'aux':key[1]},info,registry)
                            if r['inputs'][1]['items'][0].get('enchantData')==value['enchantData'])
            else:examples=self.examples({'id':'minecraft:diamond_sword','aux':0}) if mode=='uses' else self.examples({'id':'minecraft:book','aux':0})
            if value.get('enchantData'):
                examples=[r for r in examples if r['outputs'][0].get('enchantData')==value['enchantData']]
        for r in self._options + list(reversed(self._history))+examples:
            candidates = r['outputs'] if mode == 'recipes' else [i for s in r['inputs'] for i in s['items']]
            if any(i['id'] == value['id'] and i['aux'] == value.get('aux', 0) for i in candidates): found.append(r)
        return copy.deepcopy(found)

    def _ensure_special(self):
        if self._special is not None:return
        from RecipeViewer.special import build
        self._special=build(self._metadata);self._special_types={};self._special_items={}
        for r in self._special:
            self._special_types.setdefault(r['type'],[]).append(r)
            for mode,values in (('recipes',r['outputs']),('uses',[i for s in r['inputs'] for i in s['items']])):
                for key in set((i['id'],i.get('aux',0),mode) for i in values):self._special_items.setdefault(key,[]).append(r)

    def has_type(self,type_id):
        self._ensure_special()
        return bool(self._special_types.get(type_id) or any(r['type']==type_id for r in self._options+self._history) or
            (type_id==OWNER+'/anvil' and self.examples({'id':'minecraft:diamond_sword','aux':0})))

    def items(self):
        values = {}
        for r in self._options + self._history:
            for i in r['outputs'] + [i for s in r['inputs'] for i in s['items']]:
                values[(i['id'], i['aux'])] = {'id': i['id'], 'aux': i['aux'], 'name': i['id'], 'mod_name': i['id'].split(':')[0]}
        return [values[key] for key in sorted(values)] + copy.deepcopy(self._books)

    def gallery_items_steps(self):
        """Borrow immutable owned display rows; public items() stays detached."""
        values={};count=0;books=self._books
        for r in self._options+self._history:
            for i in r['outputs']+[i for s in r['inputs'] for i in s['items']]:
                values[(i['id'],i['aux'])]={'id':i['id'],'aux':i['aux'],'name':i['id'],'mod_name':i['id'].split(':')[0]}
                count+=1
                if count%64==0:yield None
        for k in sorted(values):yield values[k]
        for row in books:yield row


def item_lines(value):
    lines = []
    if 'durability' in value: lines.append(u'剩余耐久：' + str(value['durability']))
    for key in ('enchantData', 'modEnchantData'):
        for name, level in value.get(key, []):
            label = ENCHANT_NAMES[name] if key == 'enchantData' and 0 <= name < len(ENCHANT_NAMES) else (text(name, 160) if key == 'modEnchantData' else str(name))
            lines.append(label + u' · ' + str(level))
    return lines
