# -*- coding: utf-8 -*-
"""Detached capability discovery. Flags describe code, never transaction success."""
from RecipeViewer.catalog import API_VERSION,MAX_ITEMS,MAX_PROVIDERS,MAX_RECIPES,MAX_SNAPSHOT_BYTES


def describe():
    return {'api_version':API_VERSION,'features':{
        'remove_container':True,'invalidate_recipe_queries':True,'recipe_visibility':True,
        'remove_recipe_type':True,'display_items':True,'provider_layout':True,
        'structured_missing_preview':True,'partial_transfer_feedback':True,
        'container_visibility_control':True,'local_display_rules':True,'player_display_rules':True,
        'item_subtype_handlers':True,'machine_transfer_backend':True,'machine_transfer_capabilities':True,
        'nbt_recipe_matching':False,'nbt_transfer':False},'limits':{
        'providers':MAX_PROVIDERS,'recipes':MAX_RECIPES,'items_per_provider':MAX_ITEMS,
        'snapshot_bytes':MAX_SNAPSHOT_BYTES,'types_per_provider':64,
        'custom_containers':32,'query_handlers':32,'transfer_handlers':64,
        'private_display_bytes':262144,'private_display_rules':1024,'subtype_handlers':64,'machine_backends':64,
        'subtype_stack_bytes':16384,'display_players':64}}
