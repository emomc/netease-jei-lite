# -*- coding: utf-8 -*-
"""Bounded declarative recipe layouts. No provider code or filesystem access."""
import re
import time
from RecipeViewer.catalog import fields, sequence, integer, number, text, ContractError, ROLES

MAX_SLOTS = 20
MAX_IMAGES = 8
TEXTURE = re.compile(r'^textures/[a-z0-9_/-]+$')


def pair(value, low, high):
    return [integer(n, low, high) for n in sequence(value, 2, 2)]


def sprite(value):
    fields(value, ('texture', 'uv', 'uv_size'), ('texture', 'uv_size'))
    path = text(value['texture'], 160)
    if not TEXTURE.match(path) or any(p in ('', '.', '..') for p in path.split('/')):
        raise ContractError('layout texture must be a local resource path')
    uv = pair(value.get('uv', [0, 0]), 0, 4096)
    size = pair(value['uv_size'], 1, 4096)
    if any(uv[i] + size[i] > 4096 for i in (0, 1)):
        raise ContractError('layout texture bounds exceeded')
    return {'texture': path, 'uv': uv, 'uv_size': size}


def rectangle(value, canvas, default_size):
    position = pair(value['position'], 0, 164)
    size = pair(value.get('size', default_size), 1, 164)
    if any(position[i] + size[i] > canvas[i] for i in (0, 1)):
        raise ContractError('layout element escapes its canvas')
    return position, size


def validate_layout(value):
    fields(value, ('size', 'background', 'slots', 'images', 'hidden_roles', 'center_outputs'), ('size', 'slots'))
    canvas = pair(value['size'], 18, 164)
    if canvas[1] > 96:
        raise ContractError('layout height exceeds recipe area')
    if not isinstance(value.get('center_outputs', False), bool):
        raise ContractError('center_outputs must be bool')
    result = {'size': canvas, 'slots': [], 'images': [], 'hidden_roles': [],
              'center_outputs': value.get('center_outputs', False)}
    if 'background' in value:
        result['background'] = sprite(value['background'])
    for role in sequence(value.get('hidden_roles', []), 1):
        if role != 'catalyst':
            raise ContractError('only catalyst roles may be intentionally omitted')
        result['hidden_roles'].append(role)
    for row in sequence(value['slots'], MAX_SLOTS, 1):
        fields(row, ('role', 'index', 'position', 'size', 'background', 'chance_background'),
               ('role', 'index', 'position'))
        role = row['role']
        if role not in ROLES + ('output',):
            raise ContractError('unknown layout binding role')
        index = integer(row['index'], 0, 7 if role == 'output' else 11)
        position, size = rectangle(row, canvas, [18, 18])
        if min(size) < 16 or max(size) > 26:
            raise ContractError('layout item slots must be 16 to 26 pixels')
        slot = {'role': role, 'index': index, 'position': position, 'size': size}
        for name in ('background', 'chance_background'):
            if name in row:
                slot[name] = sprite(row[name])
        result['slots'].append(slot)
    for row in sequence(value.get('images', []), MAX_IMAGES):
        fields(row, ('texture', 'uv', 'uv_size', 'position', 'size', 'tooltip', 'metric', 'animation_seconds'),
               ('texture', 'uv_size', 'position', 'size'))
        image = sprite(dict((k, row[k]) for k in ('texture', 'uv', 'uv_size') if k in row))
        image['position'], image['size'] = rectangle(row, canvas, [18, 18])
        image['tooltip'] = text(row.get('tooltip', ''), 256)
        metric = row.get('metric', '')
        if metric not in ('', 'time', 'experience'):
            raise ContractError('unsupported layout metric')
        image['metric'] = metric
        if 'animation_seconds' in row:
            image['animation_seconds'] = number(row['animation_seconds'], .1, 60)
        result['images'].append(image)
    return result


def plan(row, layout, alternative=0):
    """Fail to the generic view if any actual ingredient/tool/result is unbound."""
    groups = dict((role, []) for role in ROLES + ('output',))
    for slot in row['inputs']:
        groups[slot['role']].append(slot)
    groups['output'] = row['outputs']
    bound = set((slot['role'], slot['index']) for slot in layout['slots'])
    for role, values in groups.items():
        if role not in layout['hidden_roles'] and any((role, i) not in bound for i in range(len(values))):
            return None
    slots = []
    for binding in layout['slots']:
        slot = dict(binding); slot.update(item=None, count=1, probability=1)
        values = groups[binding['role']]
        if binding['index'] < len(values):
            value = values[binding['index']]
            slot['item'] = ({'id': value['id'], 'aux': value['aux']} if binding['role'] == 'output'
                            else dict(value['items'][alternative % len(value['items'])]))
            slot['count'] = value['count']
            slot['probability'] = value.get('probability', 1)
        slots.append(slot)
    if layout['center_outputs']:
        outputs = [s for s in slots if s['role'] == 'output']
        actual = [s for s in outputs if s['item'] is not None]
        if actual:
            for axis in (0, 1):
                full_low = min(s['position'][axis] for s in outputs)
                full_high = max(s['position'][axis] + s['size'][axis] for s in outputs)
                low = min(s['position'][axis] for s in actual)
                high = max(s['position'][axis] + s['size'][axis] for s in actual)
                shift = (full_low + full_high - low - high) / 2.0
                for s in actual:
                    s['position'] = list(s['position'])
                    s['position'][axis] += shift
    return slots


class LayoutRenderer(object):
    def __init__(self, screen):
        self.screen = screen

    def _sprite(self, name, data):
        image = self.screen._control(name).asImage()
        image.SetSprite(data['texture'])
        image.SetSpriteUV(tuple(data['uv']))
        image.SetSpriteUVSize(tuple(data['uv_size']))

    def draw(self, row, definition, width, height, second=None):
        screen = self.screen
        screen.custom_items = {}; screen.custom_tips = {}; screen.custom_animations = {}
        screen._provider_slots={}
        for name in ['custom_background', 'custom_background_1', 'custom_summary'] + ['custom_slot_' + str(i) for i in range(MAX_SLOTS * 2)] + ['custom_image_' + str(i) for i in range(MAX_IMAGES * 2)]:
            screen._control(name).SetVisible(False)
        layout = (definition or {}).get('layout')
        slots = plan(row, layout, screen.browser.alternative) if row and layout else None
        if slots is None:
            return False
        for name in ['slot_' + str(i) for i in range(8)] + ['recipe_card_0', 'recipe_card_1',
                     'craft_arrow', 'operation_arrow', 'operation_plus', 'generic_prev', 'generic_next', 'generic_page',
                     'information_text', 'operation_note', 'shapeless_0', 'shapeless_1'] + [
                         prefix + suffix for prefix in ('craft_', 'row1_craft_')
                         for suffix in [str(i) for i in range(9)] + ['output', 'arrow']] + [
                         prefix + suffix for prefix in ('furnace_', 'row1_furnace_')
                         for suffix in ('input', 'output', 'fuel', 'flame', 'arrow', 'time')] + [
                         'brewing_' + suffix for suffix in ('background', 'arrow', 'bubbles', 'heat', 'bottle_1', 'bottle_2')]:
            screen._control(name).SetVisible(False)
        self._draw_row(row, layout, slots, width, height, 0, second is None)
        if second is not None:
            second_definition = screen.browser.catalog.recipe_type(second['type'])
            second_layout = (second_definition or {}).get('layout')
            second_slots = plan(second, second_layout, screen.browser.alternative) if second_layout else None
            if second_slots is not None:
                self._draw_row(second, second_layout, second_slots, width, height, 1, False)
        self.animate()
        return True

    def _draw_row(self, row, layout, slots, width, height, row_index, summary_visible):
        screen = self.screen
        x, y = width / 2.0 - layout['size'][0] / 2.0, height / 2.0 - 49 + row_index * 64
        background_name = 'custom_background' if row_index == 0 else 'custom_background_1'
        if 'background' in layout:
            self._sprite(background_name, layout['background'])
            screen._place(background_name, x, y)
            screen._control(background_name).SetSize(tuple(layout['size']))
            screen._control(background_name).SetVisible(True)
        for index, slot in enumerate(slots):
            name = 'custom_slot_' + str(row_index * MAX_SLOTS + index)
            screen._control(name+'/missing').SetVisible(name in screen._provider_marks)
            screen._draw_item(name, slot['item'], str(slot['count']) if slot['count'] > 1 else u'')
            if slot['item'] is None:
                continue
            if slot['role']!='output':
                groups=[i for i,value in enumerate(row['inputs']) if value['role']==slot['role']]
                if slot['index']<len(groups):
                    screen._provider_slots.setdefault((row_index,groups[slot['index']]),[]).append(name)
            screen._place(name, x + slot['position'][0], y + slot['position'][1])
            screen._control(name).SetSize(tuple(slot['size']), False)
            screen._control(name + '/icon').SetSize((16, 16))
            background = slot.get('chance_background') if slot['probability'] != 1 else None
            background = background or slot.get('background')
            screen._control(name + '/default').SetAlpha(1 if background else 0)
            if background:
                self._sprite(name + '/default', background)
            screen.custom_items[name] = slot['item']
            from RecipeViewer.screen import ROLE_NAMES
            hint = ROLE_NAMES[slot['role']] + u' ×' + str(slot['count'])
            if slot['role'] == 'output' and slot['probability'] != 1:
                hint += u' · 概率 %g%%（每份独立判定）' % (slot['probability'] * 100)
            screen.custom_tips[name] = hint
        for index, image in enumerate(layout['images']):
            name = 'custom_image_' + str(row_index * MAX_IMAGES + index)
            if image['metric'] == 'experience' and row.get('experience', 0) <= 0:
                continue
            self._sprite(name + '/image', image)
            screen._place(name, x + image['position'][0], y + image['position'][1])
            screen._control(name).SetSize(tuple(image['size']), True)
            screen._control(name + '/image').SetSize(tuple(image['size']))
            screen._control(name + '/image').SetPosition((0, 0))
            screen._control(name + '/image').asImage().SetSpriteClipRatio(0)
            screen._control(name).SetVisible(True)
            hint = image['tooltip']
            if image['metric'] == 'time':
                hint = (u'烹煮 %g 秒' % row['time']) if row.get('time_known', True) else u'耗时由引擎决定'
            elif image['metric'] == 'experience':
                hint = u'经验 %g' % row.get('experience', 0)
            screen.custom_tips[name] = hint
            if 'animation_seconds' in image:
                screen.custom_animations[name] = image
        summary = []
        if row.get('time_known', True) and row['time'] > 0:
            summary.append(u'%g 秒' % row['time'])
        if row.get('experience', 0) > 0:
            summary.append(u'经验 %g' % row['experience'])
        summary.extend(row.get('conditions', [])[:1])
        if summary_visible:
            screen._label('custom_summary', u'\n'.join(summary))
            screen._place('custom_summary', x, y + layout['size'][1] + 5)
            screen._control('custom_summary').SetVisible(bool(summary))

    def animate(self, now=None):
        """Crop a fixed atlas image; never resize/reposition animated sprites."""
        now = time.time() if now is None else now
        for name, image in self.screen.custom_animations.items():
            control = self.screen._control(name + '/image').asImage()
            control.SetSpriteClipRatio(1-(now % image['animation_seconds'])/image['animation_seconds'])
