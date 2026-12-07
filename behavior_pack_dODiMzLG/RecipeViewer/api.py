# -*- coding: utf-8 -*-
"""Optional public discovery entry; import using the matching side's SDK."""
from RecipeViewer.catalog import API_VERSION

def get_api_version():
    return API_VERSION

def get_capabilities():
    from RecipeViewer.capabilities import describe
    return describe()

def get_api(side='server', required_major=1):
    if required_major != API_VERSION[0] or isinstance(required_major, bool):
        return None
    if side == 'server':
        import server.extraServerApi as engine
        name = 'ServerSystem'
    elif side == 'client':
        import client.extraClientApi as engine
        name = 'ClientSystem'
    else:
        raise ValueError('side must be server or client')
    system = engine.GetSystem('RecipeViewer', name)
    return getattr(system, 'catalog', None) if system is not None else None

def open_viewer(item=None,mode='recipes',context=None):
    import client.extraClientApi as engine
    system = engine.GetSystem('RecipeViewer', 'ClientSystem')
    if system is None:return False
    if item is None and mode=='recipes' and context is None:return system.open_viewer()
    return system.open_viewer(item,mode,context)


def _client():
    import client.extraClientApi as engine
    return engine.GetSystem('RecipeViewer','ClientSystem')


def register_recipe_transfer_handler(owner,type_id,request,preview=None):
    system=_client()
    if system is None:return False
    changed=system.transfer_handlers.register(owner,type_id,request,preview)
    if changed and system.screen is not None:system.screen.refresh()
    return changed


def register_recipe_query_handler(owner,callback):
    """Register a trusted CLIENT-only read adapter; receives (item, recipes/uses)."""
    system=_client()
    return system.query_handlers.register(owner,callback) if system is not None else False


def remove_recipe_query_handler(owner):
    system=_client()
    return system.query_handlers.remove(owner) if system is not None else False


def remove_recipe_transfer_handler(owner,type_id):
    system=_client()
    if system is None:return False
    changed=system.transfer_handlers.remove(owner,type_id)
    if changed and system.screen is not None:system.screen.refresh()
    return changed


def can_transfer(recipe_id,context):
    system=_client()
    if system is None:return False
    from RecipeViewer.catalog import identifier
    try:recipe=system.catalog._recipes.get(identifier(recipe_id))
    except ValueError:return False
    return system.can_transfer(recipe,context)


def request_recipe_transfer(recipe_id,context,max_transfer=False):
    system=_client()
    if system is None:return False
    from RecipeViewer.catalog import identifier
    try:recipe=system.catalog._recipes.get(identifier(recipe_id))
    except ValueError:return False
    return system.request_transfer(recipe,context,max_transfer)


def complete_recipe_transfer(owner,request,ok,code='unavailable'):
    system=_client()
    return system.complete_provider_transfer(owner,request,ok,code) if system is not None else False

def register_container(screen_definition,hide_when_visible=None):
    """Optional client-only opt-in for a mod-owned native inventory canvas."""
    import client.extraClientApi as engine
    system=engine.GetSystem('RecipeViewer','ClientSystem')
    return system.register_container(screen_definition,hide_when_visible) if system is not None else False

def register_recipes(owner,recipes,title=None,icon=None,revision=None,items=()):
    """Optional server-side helper. Standard engine recipes need no API call."""
    catalog=get_api('server',1)
    if catalog is None:return False
    return catalog.register_recipes(owner,recipes,title,icon,revision,items)


def _display_call(name,owner,*args,**kwargs):
    side=kwargs.get('side','server');player=kwargs.get('player_id')
    if side not in ('server','client'):raise ValueError('invalid display side')
    if side=='client':
        if player is not None:raise ValueError('client rules cannot target another player')
        system=_client()
        if system is None:return False
        changed=system.display_overlay.apply(name,owner,args[0] if args else None)
        if changed:system._refresh_operations()
        return changed
    system=_server()
    if system is None:return False
    if player is not None:
        return system.update_player_display(name,owner,args[0] if args else None,player)
    return getattr(system.catalog,name)(owner,*args)


def add_display_items(owner,items,side='server',player_id=None):
    return _display_call('add_display_items',owner,items,side=side,player_id=player_id)


def replace_display_items(owner,items,side='server',player_id=None):
    return _display_call('replace_display_items',owner,items,side=side,player_id=player_id)


def remove_display_items(owner,items,side='server',player_id=None):
    return _display_call('remove_display_items',owner,items,side=side,player_id=player_id)


def hide_display_items(owner,items,side='server',player_id=None):
    return _display_call('hide_display_items',owner,items,side=side,player_id=player_id)


def show_display_items(owner,items,side='server',player_id=None):
    return _display_call('show_display_items',owner,items,side=side,player_id=player_id)


def clear_display_rules(owner,side='server',player_id=None):
    return _display_call('clear_display_rules',owner,side=side,player_id=player_id)


def get_display_rules(owner,side='server',player_id=None):
    if side=='client':
        if player_id is not None:raise ValueError('client rules cannot target another player')
        system=_client()
        if system is None:return None
        result=system.catalog.get_display_rules(owner)
        for data in (system.display_overlay.server_catalog.get_display_rules(owner),system.display_overlay.describe(owner)):
            for field,values in data.items():
                target=result.setdefault(field,[])
                for value in values:
                    if value not in target:target.append(value)
        return result
    if side!='server':raise ValueError('invalid display side')
    system=_server()
    if system is None:return None
    catalog=system.catalog if player_id is None else system.player_displays.get(player_id)
    return catalog.get_display_rules(owner) if catalog is not None else {'items':[],'hidden':[]}

def hide_recipes(owner,recipes,side='server',player_id=None):
    return _display_call('hide_recipes',owner,recipes,side=side,player_id=player_id)

def show_recipes(owner,recipes,side='server',player_id=None):
    return _display_call('show_recipes',owner,recipes,side=side,player_id=player_id)

def hide_recipe_types(owner,types,side='server',player_id=None):
    return _display_call('hide_recipe_types',owner,types,side=side,player_id=player_id)

def show_recipe_types(owner,types,side='server',player_id=None):
    return _display_call('show_recipe_types',owner,types,side=side,player_id=player_id)

def remove_recipe_type(owner,type_id,cascade=False):
    return _display_call('remove_recipe_type',owner,type_id,cascade)

def remove_container(screen_definition):
    system=_client()
    return system.remove_container(screen_definition) if system is not None else False

def invalidate_recipe_queries(owner=None):
    system=_client()
    return system.invalidate_recipe_queries(owner) if system is not None else False

def _server():
    import server.extraServerApi as engine
    return engine.GetSystem('RecipeViewer','ServerSystem')

def register_machine_transfer_backend(owner,type_id,backend):
    system=_server()
    return system.machine_backends.register(owner,type_id,backend) if system is not None else False

def remove_machine_transfer_backend(owner,type_id):
    system=_server()
    return system.machine_backends.remove(owner,type_id) if system is not None else False

def execute_machine_transfer(owner,recipe_id,event,context,target=None,max_transfer=False,allow_partial=True):
    system=_server()
    if system is None:return {'ok':False,'code':'unavailable','missing_inputs':[]}
    private=system.player_displays.get(event.get('__id__')) if isinstance(event,dict) else None
    return system.machine_backends.execute(owner,recipe_id,event,context,target,max_transfer,allow_partial,private)

def plan_machine_transfer(recipe,inventory,inputs,slot_map,max_transfer=False,allow_partial=True):
    from RecipeViewer.machine_transfer import plan
    return plan(recipe,inventory,inputs,slot_map,max_transfer,allow_partial)

def get_recipe_transfer_capabilities(recipe_id,context):
    system=_client()
    if system is None:return None
    from RecipeViewer.catalog import identifier
    from RecipeViewer.transfer_api import binding
    recipe=system.catalog._recipes.get(identifier(recipe_id));value=binding(system.catalog,recipe,context)
    if value is None:return None
    result=dict(value);result['contexts']=list(value['contexts'])
    for name in ('supports_partial','supports_preview','supports_top_up'):
        result.setdefault(name,True if value['handler']=='native_crafting' else None)
    result['available']=system.can_transfer(recipe,context)
    return result

def register_item_subtype_handler(owner,item_id,callback):
    system=_client()
    return system.display_overlay.register(owner,item_id,callback) if system is not None else False

def remove_item_subtype_handler(owner,item_id):
    system=_client()
    if system is None:return False
    changed=system.display_overlay.remove_handler(owner,item_id)
    if changed:system.invalidate_recipe_queries();system._refresh_operations()
    return changed

def get_player_display_rules(owner):
    system=_client()
    return system.display_overlay.server_catalog.get_display_rules(owner) if system is not None else None

def get_local_display_rules(owner):
    system=_client()
    return system.display_overlay.describe(owner) if system is not None else None
