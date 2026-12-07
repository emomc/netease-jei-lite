# -*- coding: utf-8 -*-
"""Default gallery scope: creative display items, not the engine registry."""
TECHNICAL=frozenset(('air','barrier','structure_void','structure_block','jigsaw','command_block',
    'chain_command_block','repeating_command_block','allow','deny','border_block','light_block',
    'moving_block','piston_arm_collision','sticky_piston_arm_collision','invisible_bedrock',
    'reserved6','unknown','info_update','info_update2','client_request_placeholder_block'))

def gallery_visible(row,visibility,metadata,explicit_items=(),display_items=()):
    if not row['id'].startswith('minecraft:'):
        if (row['id'],row.get('aux',0)) in explicit_items:return True
        if visibility is not None and visibility.get('ready'):return row['id'] in visibility['ids']
        return True
    name=row['id'].split(':',1)[1]
    if name in TECHNICAL or name.startswith(('light_block_','lit_','flowing_','unlit_')):return False
    if (row['id'],row.get('aux',0)) in display_items:return True
    # Books/potions have meaningful variants beyond their base creative item.
    if name=='enchanted_book':return True
    if visibility is not None and visibility.get('ready'):
        return row['id'] in visibility['ids']
    info=metadata.get((row['id'],row.get('aux',0)),{})
    return 'itemCategory' not in info or info['itemCategory'] in ('construction','nature','equipment','items')
