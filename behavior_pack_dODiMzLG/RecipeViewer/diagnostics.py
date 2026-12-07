# -*- coding: utf-8 -*-
"""Bounded in-memory diagnostics; no native filesystem or process access."""
import json
import time

MAX_BYTES = 131072
MAX_RECORD_BYTES = 16384
UI_EVENTS = frozenset(('ui_shell_restore','ui_mount_cleanup','ui_pop_cleanup','responsive_layout','gallery_capacity_error','gallery_render','page_turn','viewer_created','viewer_state','viewer_timing',
    'sidebar_mount','sidebar_layout','search_timing','search_callback','search_input_probe','gallery_warm'))
EVENTS = ('ui_shell_restore','ui_mount_cleanup','ui_pop_cleanup','responsive_layout','gallery_capacity_error','page_turn','recipe_lookup','catalog_receive_error','gallery_render','sidebar_cells','sidebar_layout','gallery_warm','viewer_created','viewer_state','search_callback',
          'search_timing','search_input_probe','snapshot_ready','snapshot_prepared','vanilla_begin', 'native_sample', 'vanilla_complete', 'vanilla_rejected', 'catalog_merge',
          'item_progress', 'item_complete', 'enchantment_sample', 'enchantment_error', 'ui_context', 'ui_exit',
          'native_prefetch', 'prefetch_retry', 'sidebar_mount', 'sidebar_error', 'loading_progress','viewer_timing','registry_complete','registry_error','transfer_result')

_records={}
_used={}

def record(side,event,payload):
    if side not in ('client','server') or event not in EVENTS:return
    try:
        channel=('shell' if event=='ui_shell_restore' else
                 'lifecycle' if event in ('ui_pop_cleanup','ui_mount_cleanup') else 'normal')
        key=(side,channel);limit=MAX_BYTES if channel=='normal' else 32768
        value={'time':time.time(),'side':side,'event':event,'payload':payload}
        line=json.dumps(value,ensure_ascii=True)
        if len(line)>MAX_RECORD_BYTES:
            value['payload']={'truncated':True,'bytes':len(line),
                              'sample_prefix':json.dumps(payload,ensure_ascii=True)[:2000]}
            line=json.dumps(value,ensure_ascii=True)
        used=_used.get(key,0)+len(line)+1
        if used>limit:return
        _records.setdefault(key,[]).append(line);_used[key]=used
    except Exception:pass


def snapshot(side,channel='normal'):
    """Detached diagnostic rows for local inspection; never reads/writes files."""
    return [json.loads(line) for line in _records.get((side,channel),())]


def coverage_page(side,offset,total,rows,run=None):
    """Bulk development coverage exports are disabled in the uploadable pack."""
    return
