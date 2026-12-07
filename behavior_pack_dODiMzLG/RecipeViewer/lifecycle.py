# -*- coding: utf-8 -*-
"""Native UI context names from ModSDK UICategory; no level access."""
CONTAINERS = frozenset(('inventory_screen', 'crafting_screen', 'furnace_screen',
    'blast_furnace_screen', 'smoker_screen', 'brewing_stand_screen', 'anvil_screen',
    'enchanting_screen', 'stonecutter_screen', 'smithing_table_screen', 'cartography_screen',
    'grindstone_screen', 'loom_screen', 'small_chest_screen', 'large_chest_screen', 'barrel_screen',
    'hopper_screen', 'dropper_screen', 'dispenser_screen'))
EXIT_SCREENS = frozenset(('start_screen', 'loading_screen', 'progress_screen', 'disconnect_screen',
                         'world_loading_screen'))
HUD = frozenset(('', 'hud', 'hud_screen', 'main'))

def screen_name(value):
    return (value or '').rsplit('.', 1)[-1]
