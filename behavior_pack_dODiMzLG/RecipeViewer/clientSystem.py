# -*- coding: utf-8 -*-
import time
import re
from RecipeViewer.operations import Operations
import client.extraClientApi as clientApi
from RecipeViewer.catalog import UNICODE, Catalog, ContractError, integer, text,MAX_RECIPES
from RecipeViewer.manager import RecipeManager
from RecipeViewer.lookup import LookupResults
from RecipeViewer.transfer_api import TransferHandlers
from RecipeViewer.search_state import SearchState
from RecipeViewer.provider_queries import QueryHandlers
from RecipeViewer.transport import Receiver
from RecipeViewer.vanilla import VanillaProvider, OWNER
from RecipeViewer.vanilla_seeds import QUERIES as BASE_QUERIES
from RecipeViewer.stations import expanded_queries, potion_item, MAX_QUERY_JOBS
from RecipeViewer.lifecycle import CONTAINERS, EXIT_SCREENS, HUD, screen_name
from RecipeViewer.information import build as build_information
from RecipeViewer.diagnostics import record,UI_EVENTS

ITEM_OWNER = 'recipe_viewer:items'
QUERIES = expanded_queries(BASE_QUERIES)

class ClientSystem(clientApi.GetClientSystemCls()):
    def __init__(self, namespace, systemName):
        super(ClientSystem, self).__init__(namespace, systemName)
        self.catalog = RecipeManager(); self.remote_catalog = Catalog(); self.local_catalog = Catalog()
        from RecipeViewer.overlays import Overlay,PrivateReceiver
        self.display_overlay=Overlay();self._player_display_request=0;self._player_display_last=-100
        self.player_display_receiver=PrivateReceiver(self.display_overlay.server_catalog,cooperative=True);self._player_display_wanted=-1
        self.receiver = Receiver(self.remote_catalog,cooperative=True); self.local_vanilla = None
        self.ui_ready = False; self.registered = False; self.screen = None; self.launcher = None
        self._data_ready = False; self._world_entered = False; self._last_progress_ui = -100
        self._prefetched = False; self._prefetch_retried = False
        self.sidebar = None; self._leaving = False; self._paused_native = False; self._container = None
        self._native_viewer=None
        self._retired_native_nodes=[]
        self._container_defs={}
        self._container_hide_controls={}
        self.gallery_cache={'cooperative':True};self.recipe_information = {}; self.browser_state = {}; self.sidebar_state = {}
        self.search_state=SearchState()
        self._gallery_worker=None
        self.lookups=LookupResults();self._lookup_request=0
        self.enchantment_registry=[]
        self.item_visibility={'ready':False,'ids':set(),'registry_order':{},'metadata_complete':False};self.item_metadata = {}; self._pending_container = None; self._sidebar_attempts = 0; self._sidebar_retry_at = 0
        self.item_visibility.update(identity_revision=0,identity_size=0)
        from RecipeViewer.mod_creative import Discovery
        self.creative_discovery=Discovery()
        self.item_visibility.update(creative_revision=0,creative_catalogs={})
        self._identity_dirty=False;self._identity_last_publish=-100
        self._identity_dirty_keys=set();self._identity_snapshot={}
        self.item_visibility['identity_metadata']=self._identity_snapshot
        from RecipeViewer.item_states import ClientStates
        self.item_states=ClientStates();self._state_catalog_serial=-1;self._state_scan=iter(())
        self.dynamic_operations = Operations(); self._enchant_sequence = -1; self._operation_session = 0
        self._destroyed = False; self._request = 0; self._last_request = -100
        self._pending = True; self._key_down = False; self._name_cache = {}
        self._wanted_serial = -1; self._name_queue = []
        self.vanilla_status = None
        self._server_progress_at=-100;self._server_vanilla_status = None; self._using_server_vanilla = False
        self._server_seen_at=-100;self._first_request_at=None
        self._vanilla_count = 0
        self._last_local_tick = -100
        self._last_receiver_tick=-100
        self._item_jobs = []; self._item_rows = []; self._item_index = 0; self._item_done = False
        self._item_revision = 0; self._item_last_publish = -100; self._item_errors = 0
        self._item_published_count = 0
        self._preload_item_retry=[]
        self._registry_last_request=-100
        self._last_loading_log = -100
        self.fuel_items=[]
        self.registry_complete=False;self._registry_requested=False;self._registry_parts={};self._registry_total=None
        self._transfer_screen=None;self._transfer_request=0;self._queued_transfer=None;self._transfer_deadline=0
        self.transfer_handlers=TransferHandlers()
        self.query_handlers=QueryHandlers()
        self._shift_keys=set();self._preview_request=0;self._preview_target=None
        self.view_settings = {'advanced_tooltips': False, 'dark_sidebar': False,
                              'auto_rotate': True, 'click_mode': 'recipes'}
        engine = (clientApi.GetEngineNamespace(), clientApi.GetEngineSystemName())
        self.events = [(engine[0], engine[1], 'UiInitFinished', self.on_ui_ready),
                       ('RecipeViewer','ServerSystem','rv_player_display_chunk',self.on_player_display_chunk),
                       ('RecipeViewer','ServerSystem','rv_player_display_changed',self.on_player_display_changed),
                       (engine[0],engine[1],'InventoryItemChangedClientEvent',self.on_inventory_query_changed),
                       (engine[0], engine[1], 'LoadClientAddonScriptsAfter', self.on_scripts_loaded),
                       (engine[0], engine[1], 'OnLocalPlayerStopLoading', self.on_world_loaded),
                       (engine[0], engine[1], 'UnLoadClientAddonScriptsBefore', self.on_unload),
                       (engine[0], engine[1], 'AnvilCreateResultItemAfterClientEvent', self.on_anvil_result),
                       (engine[0], engine[1], 'GrindStoneRemovedEnchantClientEvent', self.on_grindstone_result),
                       ('RecipeViewer', 'ServerSystem', 'rv_enchant_options', self.on_enchant_options),
                       ('RecipeViewer','ServerSystem','rv_registry_page',self.on_registry_page),
                       ('RecipeViewer','ServerSystem','rv_item_states_page',self.on_item_states_page),
                       ('RecipeViewer','ServerSystem','rv_transfer_result',self.on_transfer_result),
                       ('RecipeViewer','ServerSystem','rv_transfer_preview_result',self.on_transfer_preview),
                       ('RecipeViewer','ServerSystem','rv_recipe_probe_result',self.on_recipe_probe_result),
                       (engine[0], engine[1], 'OnKeyPressInGame', self.on_key),
                       (engine[0], engine[1], 'PopScreenEvent', self.on_pop),
                       (engine[0], engine[1], 'PushScreenEvent', self.on_push),
                       (engine[0], engine[1], 'PopScreenAfterClientEvent', self.on_after_pop),
                       ('RecipeViewer', 'ServerSystem', 'rv_world_leaving', self.on_leaving),
                       ('RecipeViewer', 'ServerSystem', 'rv_snapshot', self.on_snapshot),
                       ('RecipeViewer', 'ServerSystem', 'rv_vanilla_status', self.on_vanilla_status),
                       ('RecipeViewer', 'ServerSystem', 'rv_catalog_changed', self.on_changed)]
        for namespace, system, event, callback in self.events:
            self.ListenForEvent(namespace, system, event, self, callback)

    def on_ui_ready(self, args):
        if self._destroyed or self._leaving or screen_name(clientApi.GetTopUI()) in EXIT_SCREENS:
            return
        self.ui_ready = True
        self._world_entered = True
        if not self.registered:
            browser = clientApi.RegisterUI('RecipeViewer', 'Browser', 'RecipeViewer.screen.BrowserScreen', 'rv_ui.main')
            launcher = clientApi.RegisterUI('RecipeViewer', 'Launcher', 'RecipeViewer.screen.LauncherScreen', 'rv_ui.launcher')
            sidebar = clientApi.RegisterUI('RecipeViewer', 'Sidebar', 'RecipeViewer.screen.SidebarScreen', 'rv_ui.sidebar')
            self.registered = bool(browser and launcher and sidebar)
        if self.registered:
            # UiInitFinished fires again after a dimension change. Native UI
            # ownership, not an old Python pointer, decides whether to recreate.
            self.launcher = clientApi.GetUI('RecipeViewer', 'Launcher')
            self.screen = clientApi.GetUI('RecipeViewer', 'Browser')
            if self.launcher is None:
                self.launcher = clientApi.CreateUI('RecipeViewer', 'Launcher', {'isHud': 1})
        self.request_catalog()
        self.on_scripts_loaded(args)
        self.request_registry()

    def request_registry(self):
        if self._destroyed or self._leaving or self.registry_complete or not self._data_ready:return
        if clientApi.GetLocalPlayerId() in (None,'','-1',-1):return
        if self._registry_requested and time.time()-self._registry_last_request<3:return
        self._registry_requested=True;self._registry_last_request=time.time()
        self.NotifyToServer('rv_registry_request',{'request':1})

    def on_inventory_query_changed(self,args):
        if not self._destroyed and self.query_handlers.handlers:self.query_handlers.invalidate()

    def on_registry_page(self,args):
        if self._destroyed or self._leaving or not isinstance(args,dict) or args.get('request')!=1:return
        try:
            from RecipeViewer.catalog import identifier,sequence
            total=integer(args.get('total'),0,16384);offset=integer(args.get('offset'),0,total)
            ids=[identifier(v) for v in sequence(args.get('ids'),64)]
            if offset%64 or len(ids)!=min(64,total-offset) or len(set(ids))!=len(ids):return
            if self._registry_total is not None and self._registry_total!=total:return
            if offset in self._registry_parts:
                return
            self._registry_total=total;self._registry_parts[offset]=ids
            self._registry_last_request=time.time()
            self.item_visibility['ids'].update(ids)
            for index,name in enumerate(ids):
                position=offset+index
                previous=self.item_visibility['registry_order'].get(name,position)
                self.item_visibility['registry_order'][name]=min(previous,position)
            known=set(self._item_jobs)
            for name in ids:
                self.creative_discovery.enqueue(name)
                if name=='minecraft:air':continue
                variants=range(16) if name.startswith('minecraft:') and name.split(':')[1] in ('banner','dye','wool','concrete','concrete_powder','stained_glass','stained_glass_pane','bed') else (0,)
                for aux in variants:
                    if (name,aux) not in known:self._item_jobs.append((name,aux));known.add((name,aux));self._item_done=False;self.item_visibility['metadata_complete']=False
            self.registry_complete=sum(len(x) for x in self._registry_parts.values())==total
            if self.registry_complete:
                self.item_visibility['ready']=True
                for node in (self.screen,self.sidebar):
                    if node is not None:node.browser._serial=-1
                self.log('registry_complete',{'ids':total,'lookups':len(self._item_jobs),'scope':'creative'})
        except (ValueError,TypeError,AttributeError):return

    def queue_item_states(self,rows):
        self.item_states.enqueue(rows)

    def publish_identity_metadata(self,force=False):
        now=time.time()
        if self._identity_dirty and (force or now-self._identity_last_publish>=.1):
            self._identity_dirty=False;self._identity_last_publish=now
            self.item_visibility['identity_revision']+=1
            self.item_visibility['identity_size']=len(self.item_metadata)
            snapshot=dict(self._identity_snapshot)
            for key in self._identity_dirty_keys:
                if key in self.item_metadata:snapshot[key]=dict(self.item_metadata[key])
                else:snapshot.pop(key,None)
            self._identity_dirty_keys.clear();self._identity_snapshot=snapshot
            self.item_visibility['identity_metadata']=snapshot

    def advance_item_states(self):
        if self._destroyed or self._leaving:return
        serial=self.catalog.serial-self.catalog.name_serial
        if serial!=self._state_catalog_serial:
            self._state_catalog_serial=serial;self._state_scan=iter(self.catalog._items)
        rows=[]
        for unused in range(32):
            try:rows.append(next(self._state_scan))
            except StopIteration:break
        self.queue_item_states(rows);self.item_states.advance(self.NotifyToServer)

    def on_item_states_page(self,args):
        if self._destroyed or self._leaving:return
        updates=self.item_states.receive(args);changed=False
        for key,base,states in updates:
            if states is None:continue
            for target,value in ((key,states),((key[0],0),base)):
                info=self.item_metadata.setdefault(target,{})
                if info.get('block_states')!=value or info.get('block_base_states')!=base:
                    from RecipeViewer.gallery_identity import project_states
                    stamp=info.get('block_state_revision',0)+1
                    info.update(block_states=value,block_base_states=base,block_state_revision=stamp,
                        _semantic_profile=(stamp,project_states(target[0],value,base)));changed=True
                    self._identity_dirty_keys.add(target)
        if changed:
            self.item_visibility['metadata_revision']=self.item_visibility.get('metadata_revision',0)+1
            self._identity_dirty=True
        if updates:self.publish_identity_metadata(force=args.get('done') is True)

    def on_world_loaded(self, args):
        if self._destroyed or self._leaving: return
        self._world_entered = True
        self.on_scripts_loaded(args)

    def on_scripts_loaded(self, args):
        if self._destroyed or self._leaving: return
        if (self._world_entered and self._prefetched and not self._prefetch_retried and
                self.local_vanilla is not None and self.local_vanilla.done and
                self.local_vanilla.state in ('empty','error')):
            self._prefetch_retried = True
            self.local_catalog.remove_provider(OWNER);self.local_vanilla = None
            self.log('prefetch_retry', {'reason': 'empty_or_failed_before_world_ready'})
        self._data_ready = True
        if self.local_vanilla is None:
            try:
                component = clientApi.GetEngineCompFactory().CreateRecipe(clientApi.GetLevelId())
                if component is None: return
            except (AttributeError, RuntimeError):
                return  # Retry at world/UI readiness; no UI or level access at teardown.
            self.local_vanilla = VanillaProvider(self.local_catalog, component, QUERIES, self.log)
            if not self._world_entered: self._prefetched = True
            self.log('native_prefetch', {'ui_ready': self.ui_ready, 'world_entered': self._world_entered})
            self.vanilla_status = self.local_vanilla.status()
            self.log('vanilla_begin', self.vanilla_status)
            # These are lookup IDs, never substitute recipe definitions. Native
            # item information confirms which IDs exist in this loaded client.
            lookups = set()
            for tag, name, aux in QUERIES:
                typed = potion_item(name)
                lookups.add((typed['id'], typed['aux']) if typed else (name, aux))
            lookups.add(('minecraft:enchanted_book',0))
            self._item_jobs = sorted(lookups)
            self.local_catalog.register_provider(ITEM_OWNER, 'native-item-info-v1', 1, u'已加载物品')
            item_component = clientApi.GetEngineCompFactory().CreateItem(clientApi.GetLevelId())
            self.recipe_information = build_information(self.local_catalog, item_component, self.log,self.enchantment_registry)
            self.merge_catalogs()
        self.request_catalog()
        self.request_registry()
        if self._world_entered and self._preload_item_retry:
            self._item_jobs.extend(self._preload_item_retry);self._preload_item_retry=[]
            self._item_done=False;self.item_visibility['metadata_complete']=False
        if self._world_entered:
            self._name_queue=[{'id':i['id'],'aux':i['aux']} for i in self.catalog._items
                if (i['id'],i['aux']) not in self._name_cache]

    def log(self, event, payload):
        from RecipeViewer.catalog import encoded
        record('client', event, payload)
        if event not in UI_EVENTS:print('[RecipeViewer.client] ' + event + ' ' + encoded(payload)[:4000])

    def merge_catalogs(self):
        remote = self.remote_catalog._provider_info(); local = self.local_catalog._provider_info()
        status = self._server_vanilla_status
        self._using_server_vanilla = bool(status and status['state']=='ready' and status['recipes']>0 and
            remote.get(OWNER,(-1,0))[1] == status['recipes'])
        if self._using_server_vanilla: self.vanilla_status = dict(status)
        sources = dict((owner,self.remote_catalog) for owner in remote)
        for owner,(revision,count) in local.items():
            other = remote.get(owner,(-1,0))[1]
            if revision < 0 or (not count and other): continue
            if owner == OWNER and (self._using_server_vanilla or
                    count < other): continue
            sources[owner] = self.local_catalog
        if not self.catalog._merge_validated([(sources[o],o) for o in sorted(sources)]):
            return False
        self._vanilla_count = self.catalog._provider_info().get(OWNER,(-1,0))[1]
        items = self.catalog._items  # Internal immutable rows; name scheduling needs no deep copy.
        active = set((i['id'], i['aux']) for i in items)
        self._name_cache = {k: v for k, v in self._name_cache.items() if k in active}
        self._name_queue = [{'id':i['id'],'aux':i['aux']} for i in items if (i['id'], i['aux']) not in self._name_cache]
        # Names were validated when localized. Only prune removed identities here.
        self.catalog._display_names = dict(self._name_cache)
        self.log('catalog_merge', {'local_owners': sorted(o for o in sources if sources[o] is self.local_catalog),
                                  'remote_owners': sorted(o for o in sources if sources[o] is self.remote_catalog),
                                  'recipes': sum(v[1] for v in self.catalog._provider_info().values())})
        return True

    def request_catalog(self):
        self.request_player_display()
        now = time.time()
        if self._destroyed or self._leaving or not (self.ui_ready or self._data_ready) or now - self._last_request < 3:
            return False
        if clientApi.GetLocalPlayerId() in (None,'','-1',-1):return False
        if self.receiver.request is not None and not self.receiver.ready and self.receiver.clock() < self.receiver.deadline and self._server_seen_at>=self._last_request:
            return False
        if self._first_request_at is None:self._first_request_at=now
        self._last_request = now; self._request = self._request % 2147483647 + 1
        self.receiver.start(self._request); self._pending = True
        self.NotifyToServer('rv_catalog_request', {'request': self._request,'known_serial':self.receiver.serial})
        return True

    def on_snapshot(self, args):
        if self._destroyed:
            return
        self._server_seen_at=time.time()
        if self.receiver.feed(args):
            self._snapshot_ready()

    def _snapshot_ready(self):
        started=time.time();changed=self.merge_catalogs()
        merged=time.time()
        self._pending=self.receiver.serial<self._wanted_serial
        if changed and self.screen is not None:self.screen.refresh()
        self.log('snapshot_ready',{'serial':self.receiver.serial,'merge_ms':round((merged-started)*1000,2),
            'ui_ms':round((time.time()-merged)*1000,2),'total_ms':round((time.time()-started)*1000,2),
            'receive':dict(self.receiver.work_stats)})

    def advance_receiver(self,force=False):
        if self._destroyed or self._leaving or (not force and time.time()-self._last_receiver_tick<.03):return
        self._last_receiver_tick=time.time()
        if self.receiver.advance():self._snapshot_ready()
        if self.receiver.last_error and self.receiver.last_error!=getattr(self,'_logged_receive_error',None):
            self._logged_receive_error=self.receiver.last_error;self.log('catalog_receive_error',{'reason':self.receiver.last_error})

    def on_changed(self, args):
        try:
            serial = integer(args.get('serial'), 0, 2147483647)
        except (AttributeError, ContractError):
            return
        if serial > self.receiver.serial:
            self._wanted_serial = max(self._wanted_serial, serial)
            self._pending = True
            self.request_catalog()

    def on_vanilla_status(self, args):
        if self._destroyed or not isinstance(args, dict):
            return
        try:
            if args.get('state') not in ('waiting', 'loading', 'ready', 'empty', 'error'):
                return
            total = integer(args.get('total'), 0, MAX_QUERY_JOBS)
            status = {'state': args['state'], 'total': total,
                      'scanned': integer(args.get('scanned'), 0, total),
                      'recipes': integer(args.get('recipes'), 0, MAX_RECIPES),
                      'rejected': integer(args.get('rejected'), 0, MAX_QUERY_JOBS + MAX_RECIPES)}
            for key in ('query_errors','parse_rejected'):status[key]=integer(args.get(key,0),0,MAX_QUERY_JOBS+MAX_RECIPES)
        except ContractError:
            return
        previous=self._server_vanilla_status
        self._server_seen_at=time.time()
        if previous is None or status['scanned']>previous['scanned'] or status['state']!=previous['state']:self._server_progress_at=time.time()
        self._server_vanilla_status = status
        changed=self.merge_catalogs()
        if self.local_vanilla is None or self._using_server_vanilla or self.prefer_server_scan():self.vanilla_status=status
        if self.screen is not None:
            terminal_change=status['state'] in ('ready','empty','error') and (previous is None or previous['state']!=status['state'])
            if changed or terminal_change:self.screen.refresh()
            else:self.screen.update_loading_status(status)

    def open_viewer(self,item=None,mode='recipes',context=None):
        from RecipeViewer.catalog import identifier
        if mode not in ('recipes','uses'):return False
        if context is not None:
            from RecipeViewer.transfer_api import NATIVE_CONTEXTS,context_name
            if context not in NATIVE_CONTEXTS:
                try:context_name(context)
                except ValueError:return False
        if self._destroyed or not self.ui_ready or not self.registered:
            return False
        if self.screen is not None:
            if item is not None:self.screen._select(item,mode)
            if context is not None:self.screen.initial['container']=context;self.screen.refresh()
            return True
        # Never stack this page on another menu or steal an editor's focus.
        if (clientApi.GetTopScreen() is not None or
                clientApi.GetTopUI() not in (None, '', 'hud', 'hud_screen', 'hud.hud_screen')):
            print('[RecipeViewer] open_blocked top_ui=' + str(clientApi.GetTopUI()))
            return False
        started=time.time()
        self.screen = clientApi.PushScreen('RecipeViewer', 'Browser', {'system':self,'item':item,'mode':mode,'container':context})
        self.log('viewer_timing',{'open_ms':round((time.time()-started)*1000,2),'origin':'hud'})
        print('[RecipeViewer] open_result=' + str(self.screen is not None))
        return self.screen is not None

    def can_query(self):
        if self._destroyed or self._leaving or not self.ui_ready or self._paused_native:
            return False
        top = screen_name(clientApi.GetTopUI())
        return top in HUD or self.is_container(clientApi.GetTopUI())

    def register_container(self,definition,hide_when_visible=None):
        definition=text(definition,128)
        if not re.match(r'^[a-z0-9_]+\.[a-z0-9_]+$',definition):raise ContractError('expected namespaced native screen definition')
        name=screen_name(definition)
        if hide_when_visible is not None:
            hide_when_visible=text(hide_when_visible,256)
            if not re.match(r'^[a-zA-Z0-9_]+(?:/[a-zA-Z0-9_]+)*$',hide_when_visible):raise ContractError('expected relative hide-control path')
        if name in CONTAINERS or name in HUD or name in EXIT_SCREENS:raise ContractError('reserved screen definition')
        previous=self._container_defs.get(name)
        if previous is not None and previous!=definition:raise ContractError('custom container name collision')
        if len(self._container_defs)>=32 and previous is None:raise ContractError('custom container capacity')
        self._container_defs[name]=definition
        if hide_when_visible is not None:self._container_hide_controls[name]=hide_when_visible
        if self.ui_ready and self.is_container(clientApi.GetTopUI()):self.on_push({'screenName':clientApi.GetTopUI()})
        return True

    def is_container(self,value):
        name=screen_name(value)
        if name in CONTAINERS:return True
        return name in self._container_defs and value in (name,self._container_defs[name])

    def remove_container(self,definition):
        definition=text(definition,128)
        if not re.match(r'^[a-z0-9_]+\.[a-z0-9_]+$',definition):raise ContractError('expected namespaced native screen definition')
        name=screen_name(definition)
        if name in CONTAINERS or name in HUD or name in EXIT_SCREENS:raise ContractError('reserved screen definition')
        if self._container_defs.get(name)!=definition:return False
        del self._container_defs[name];self._container_hide_controls.pop(name,None)
        if self._container==name or self._pending_container==name:
            self._queued_transfer=None;self._transfer_screen=None;self._preview_target=None
            self.clear_native_viewer();self._remove_node(self.sidebar);self.sidebar=None
            self._pending_container=None;self._container=None
            self._paused_native=screen_name(clientApi.GetTopUI()) not in HUD
        return True

    def request_player_display(self):
        if self._destroyed or self._leaving or time.time()-self._player_display_last<2:return False
        if clientApi.GetLocalPlayerId() in (None,'','-1',-1):return False
        self._player_display_request=self._player_display_request%2147483647+1;self._player_display_last=time.time()
        self.player_display_receiver.start(self._player_display_request)
        self.NotifyToServer('rv_player_display_request',{'request':self._player_display_request,'known_serial':self.player_display_receiver.serial})
        return True

    def on_player_display_chunk(self,args):
        if self._destroyed or self._leaving:return
        if self.player_display_receiver.feed(args):self._refresh_operations()

    def on_player_display_changed(self,args):
        try:serial=integer(args.get('serial'),0,2147483647)
        except (AttributeError,ValueError):return
        self._player_display_wanted=max(self._player_display_wanted,serial)
        if serial>self.player_display_receiver.serial:self.request_player_display()

    def advance_player_display(self):
        if self._destroyed or self._leaving:return
        if self.player_display_receiver.advance():self._refresh_operations()
        if self._player_display_wanted>self.player_display_receiver.serial:self.request_player_display()

    def invalidate_recipe_queries(self,owner=None):
        if owner is None and not self.query_handlers.handlers:return False
        changed=self.query_handlers.invalidate(owner)
        if changed:self._refresh_operations()
        return changed

    def _remove_node(self, node):
        if node is not None:
            node._destroyed = True
            try:
                node.SetScreenVisible(False); node.SetRemove()
            except (RuntimeError, AttributeError):
                pass

    def clear_native_viewer(self,touch_ui=True):
        node=self._native_viewer;self._native_viewer=None
        if node is None:return
        if self.screen is node:self.screen=None
        if touch_ui:self._remove_node(node)
        else:
            node._destroyed=True;node.host._rv_viewer_controller=None

    def on_leaving(self, args):
        self.clear_native_viewer()
        self.log('ui_exit', {'phase': 'quiesce'})
        self._leaving = True; self.ui_ready = False; self._pending = False
        self._queued_transfer=None
        self.dynamic_operations.clear()
        for node in (self.screen, self.sidebar, self.launcher): self._remove_node(node)
        self.screen = None; self.sidebar = None; self.launcher = None

    def on_unload(self, args):
        self.display_overlay.clear();self.browser_state.clear();self.sidebar_state.clear()
        self.transfer_handlers.clear()
        self.clear_native_viewer(False)
        # At script unload the native level may already be unavailable.
        self._leaving = True; self.ui_ready = False; self._pending = False
        self.dynamic_operations.clear()
        for node in (self.screen,self.sidebar,self.launcher):
            if node is not None: node._destroyed = True
        self.screen = None;self.sidebar = None;self.launcher = None

    def _operation_result(self, station, args):
        if self._destroyed or self._leaving or not self.ui_ready:
            return
        if not isinstance(args, dict) or args.get('playerId') != clientApi.GetLocalPlayerId():
            return
        try:
            changed = self.dynamic_operations.result(station, args)
        except (ValueError, TypeError, KeyError):
            return
        if changed: self._refresh_operations()

    def on_anvil_result(self, args):
        self._operation_result('anvil', args)

    def on_grindstone_result(self, args):
        self._operation_result('grindstone', args)

    def on_enchant_options(self, args):
        if self._destroyed or self._leaving or not self.ui_ready or self._container != 'enchanting_screen':
            return
        try:
            if args.get('session') != self._operation_session: return
            serial = integer(args.get('serial'), 0, 2147483647)
            if serial <= self._enchant_sequence: return
            self.dynamic_operations.enchanting(args)
            self._enchant_sequence = serial
        except (ValueError, TypeError, AttributeError):
            return
        self._refresh_operations()

    def _refresh_operations(self):
        for node in (self.screen, self.sidebar):
            if node is not None and not node._destroyed:
                node.refresh()

    def on_push(self, args):
        if self._destroyed or self._leaving:
            return
        name = screen_name(args.get('screenName', args.get('screenDef', '')))
        self.log('ui_context', {'screen': name})
        if name in EXIT_SCREENS:
            if not self._world_entered and name in ('loading_screen','progress_screen','world_loading_screen'):
                return
            self.on_leaving(args); return
        if name in ('Browser', 'Sidebar', 'Launcher', 'main', 'sidebar', 'launcher'):
            if name in ('Browser', 'main'): self._paused_native = False
            return
        if self.is_container(args.get('screenName',args.get('screenDef',''))):
            if name == 'enchanting_screen' and self._container != name:
                self._operation_session += 1
                self.NotifyToServer('rv_operation_context', {'session': self._operation_session})
            self._paused_native = False; self._container = name
            if self.launcher is not None: self.launcher.SetScreenVisible(False)
            self._pending_container = name
            self._sidebar_attempts = 0; self._sidebar_retry_at = 0
        elif name not in ('main', 'sidebar', 'launcher'):
            self._remove_node(self._native_viewer);self._native_viewer=None
            if self.screen is not None and hasattr(self.screen,'root'):self.screen=None
            self._pending_container = None
            self._paused_native = name not in HUD
            self._remove_node(self.sidebar); self.sidebar = None
            if self.launcher is not None: self.launcher.SetScreenVisible(not self._paused_native)

    def _clear_cached_native_child(self,host,name):
        """Only on an active host, before a new controller mounts its own subtree."""
        if name not in ('rv_sidebar','rv_recipe_overlay'):
            raise ValueError('not an owned native child')
        # GetBaseUIControl need not return None for a missing native path.
        # Enumerate first and only resolve a child that actually exists.
        paths=host.GetAllChildrenPath('/') or []
        matches=[path for path in paths if path.rsplit('/',1)[-1]==name]
        if not matches:return
        if len(matches)!=1:raise RuntimeError('ambiguous cached native child: '+name)
        path=matches[0]
        if path.startswith('/safezone_screen_matrix/'):
            path='/variables_button_mappings_and_controls'+path
        root=host.GetBaseUIControl(path)
        if root is None:raise RuntimeError('cannot resolve cached '+name)
        owner='_rv_'+('sidebar' if name=='rv_sidebar' else 'viewer')+'_controller'
        previous=getattr(host,owner,None)
        if previous is not None:previous.detach_from_host()
        started=time.time()
        if host.RemoveChildControl(root) is False:
            raise RuntimeError('cannot remove cached '+name)
        host.UpdateScreen(True)
        remaining=host.GetAllChildrenPath('/') or []
        if any(p.rsplit('/',1)[-1]==name for p in remaining):
            raise RuntimeError('cached child removal is not complete: '+name)
        self.log('ui_mount_cleanup',{'child':name,'elapsed_ms':round((time.time()-started)*1000,2)})

    def flush_native_context(self):
        # PushScreenEvent means creation has begun, not that this screen is the
        # active attachment target. Mount only on a subsequent native frame.
        if self._destroyed or self._leaving or not self.ui_ready: return
        top = screen_name(clientApi.GetTopUI())
        if self.screen is not None and not self.screen._destroyed:return
        if not self.is_container(clientApi.GetTopUI()) or top != self._pending_container: return
        if self.sidebar is not None and not self.sidebar._destroyed: return
        if self._sidebar_attempts >= 3 or time.time() < self._sidebar_retry_at: return
        self._sidebar_attempts += 1; self._sidebar_retry_at = time.time() + .25
        try:
            from RecipeViewer.screen import NativeSidebar
            host=clientApi.GetTopUINode()
            compact=top in ('inventory_screen','crafting_screen')
            started=time.time()
            if host is not None:
                self._clear_cached_native_child(host,'rv_recipe_overlay')
                self._clear_cached_native_child(host,'rv_sidebar')
            root=host.CreateChildControl('rv_ui.native_sidebar_compact' if compact else 'rv_ui.native_sidebar','rv_sidebar',None,False) if host is not None else None
            shell_ms=round((time.time()-started)*1000,2)
            if root is not None:
                root.SetVisible(True)
                host.UpdateScreen(True)  # Complete this new subtree's initial geometry once.
                self.sidebar=NativeSidebar(host,root,self);self.sidebar.compact_binding=compact or top in self._container_hide_controls;self.sidebar.Create();self.sidebar.SetScreenVisible(True)
                host.UpdateScreen(False)
        except (AttributeError, RuntimeError) as error:
            self.sidebar = None
            self.log('sidebar_error', {'screen': top, 'reason': str(error)})
        self.log('sidebar_mount', {'screen': top, 'created': self.sidebar is not None,'mode':'native_child','shell_ms':locals().get('shell_ms',0),
            'total_ms':round((time.time()-started)*1000,2) if 'started' in locals() else 0})

    def on_after_pop(self, args):
        retired=len(self._retired_native_nodes)
        self._retired_native_nodes=[]
        if retired:self.log('ui_pop_cleanup',{'phase':'released','nodes':retired})
        if self._destroyed or self._leaving:
            return
        self.on_push({'screenName': screen_name(clientApi.GetTopUI())})

    def open_from_container(self, row=None, mode='recipes', settings=False):
        if not self.can_query() or not self.is_container(clientApi.GetTopUI()):
            return False
        started=time.time()
        host=clientApi.GetTopUINode()
        if host is None:return False
        created=False
        if self._native_viewer is not None and (self._native_viewer._destroyed or self._native_viewer.host is not host):
            self._remove_node(self._native_viewer);self._native_viewer=None
        if self._native_viewer is None:
            from RecipeViewer.screen import NativeRecipeView
            self._clear_cached_native_child(host,'rv_recipe_overlay')
            root=host.CreateChildControl('rv_ui.native_browser','rv_recipe_overlay',None,False)
            if root is None:return False
            root.SetVisible(True)
            host.UpdateScreen(True)  # Once at attachment: first paint needs computed dimensions.
            self._native_viewer=NativeRecipeView(host,root,self,{'item':row,'mode':mode,'container':self._container})
            self._native_viewer.Create();host.UpdateScreen(False)
            created=True
        if self.sidebar is not None:self.sidebar.deactivate_search();self.sidebar.clear_hover({})
        self.screen=self._native_viewer;self.screen.show(None if created else row,mode,settings,refresh=not created)
        self.log('viewer_timing',{'open_ms':round((time.time()-started)*1000,2),'origin':'native_container'})
        return self.screen is not None

    def can_transfer(self,recipe,context):
        if recipe is not None and not self.display_overlay.recipe_visible(recipe):return False
        if self._destroyed or self._leaving or recipe is None:return False
        from RecipeViewer.transfer_api import binding
        capability=binding(self.catalog,recipe,context)
        if capability is None:return False
        return capability['handler']=='native_crafting' or self.transfer_handlers.get(recipe['type']) is not None

    def request_transfer(self,recipe,context,max_transfer=None):
        from RecipeViewer.transfer_api import binding
        if recipe is None or self._leaving or self._destroyed or self._queued_transfer:return False
        recipe=self.catalog._recipes.get(recipe.get('id'))
        if not self.can_transfer(recipe,context):return False
        capability=binding(self.catalog,recipe,context)
        maximum=bool(self._shift_keys) and capability['supports_max'] if max_transfer is None else max_transfer
        if not isinstance(maximum,bool) or (maximum and not capability['supports_max']):return False
        self._transfer_screen=self.screen
        self._transfer_request+=1
        self._queued_transfer={'request':self._transfer_request,'recipe':recipe['id'],'context':context,'max_transfer':maximum}
        self._transfer_deadline=time.time()+5
        if capability['handler']=='provider':
            adapter=self.transfer_handlers.get(recipe['type'])
            self._queued_transfer['provider']=adapter[0]
            try:
                accepted=adapter[1](recipe['id'],context,maximum,self._transfer_request) is True
            except Exception:
                accepted=False;self.log('transfer_adapter_error',{'type':recipe['type']})
            if not accepted:self._queued_transfer=None
            return accepted
        self.NotifyToServer('rv_transfer_request',dict(self._queued_transfer))
        return True

    def complete_provider_transfer(self,owner,request,ok,code):
        from RecipeViewer.catalog import identifier,integer
        if self._destroyed or self._leaving:return False
        try:owner=identifier(owner);request=integer(request,1,2147483647)
        except ValueError:return False
        pending=self._queued_transfer
        if not isinstance(ok,bool) or not pending or pending.get('provider')!=owner or pending['request']!=request:return False
        if code not in ('unavailable','missing_items','placed_partial','container_closed','recovery_required'):return False
        self._queued_transfer=None
        view=self._transfer_screen
        current=view.browser.recipe() if view is not None else None
        # placed_partial is an acknowledged inventory transfer, including
        # older adapters that used ok=False to mean the recipe is incomplete.
        transferred=ok or code=='placed_partial'
        if transferred and view is not None and self.screen is view and view.is_active() and current and current['id']==pending['recipe'] and view.initial.get('container')==pending['context']:
            view.close({})
            if code=='placed_partial':
                try:
                    message=u'已有材料已放入，仍缺少部分材料'
                    if UNICODE is not str:message=message.encode('utf8')
                    clientApi.GetEngineCompFactory().CreateGame(clientApi.GetLevelId()).SetTipMessage(message)
                except (AttributeError,RuntimeError,TypeError):pass
        elif not transferred and self.screen is view and view is not None and view.is_active():
            labels={'missing_items':u'材料不足','container_closed':u'请打开对应机器',
                    'placed_partial':u'已有材料已放入，仍缺少部分材料',
                    'recovery_required':u'填料状态待核对，请检查机器与背包','unavailable':u'当前机器暂时无法填料'}
            view.show_tooltip(labels[code])
        return True

    def transfer_preview(self,recipe,context):
        from RecipeViewer.catalog import text,fields,sequence,integer
        capability=(self.catalog.recipe_type(recipe['type']) or {}).get('transfer',{})
        if capability.get('supports_preview') is False:return {'text':u'该机器未提供材料预览','missing_inputs':[]}
        adapter=self.transfer_handlers.get(recipe['type'])
        if adapter is not None and adapter[2] is not None:
            try:
                value=adapter[2](recipe['id'],context)
                if isinstance(value,dict):
                    fields(value,('text','missing_inputs'),('text',))
                    missing=[integer(i,0,len(recipe['inputs'])-1) for i in sequence(value.get('missing_inputs',[]),len(recipe['inputs']))]
                    return {'text':text(value['text'],512),'missing_inputs':sorted(set(missing))}
                return {'text':text(value,512),'missing_inputs':[]}
            except Exception:self.log('transfer_preview_error',{'type':recipe['type']})
        return {'text':u'点击请求当前机器填料；结果由内容模组服务端确认','missing_inputs':[]}

    def transfer_preview_text(self,recipe,context):
        return self.transfer_preview(recipe,context)['text']

    def request_recipe_probe(self,item,mode):
        if self._leaving or self._destroyed:return
        key=(item['id'],item.get('aux',0),'input' if mode=='uses' else 'result')
        if self.lookups.state(key) is not None:return None
        for request,p in self.lookups.pending.items():
            if p['key']==key:return request
        self._lookup_request=self._lookup_request%2147483647+1
        self.lookups.begin(self._lookup_request,key)
        self.NotifyToServer('rv_recipe_probe',{'request':self._lookup_request,'item':key[0],'aux':key[1],'direction':key[2]})
        return self._lookup_request

    def on_recipe_probe_result(self,args):
        if self._destroyed or self._leaving or not isinstance(args,dict):return
        try:result=self.lookups.feed(args)
        except (ContractError,ValueError,TypeError,UnicodeError) as error:
            self.log('recipe_lookup',{'state':'rejected','reason':str(error)[:160]});return
        if result is not None:self._lookup_finished(result)

    def _lookup_finished(self,result):
        self.log('recipe_lookup',{'request':result['request'],'state':result['state'],'recipes':len(result['rows']),
            'key':result['key'],'elapsed_ms':result.get('elapsed_ms')})
        for node in (self.screen,self.sidebar):
            if node is not None and not node._destroyed:node.on_lookup_result(result)

    def request_transfer_preview(self,recipe,context,screen,name):
        from RecipeViewer.transfer_api import binding
        capability=binding(self.catalog,recipe,context)
        if self._leaving or capability is None or capability['handler']!='native_crafting':return
        self._preview_request+=1;self._preview_target=(screen,name,recipe['id'])
        self.NotifyToServer('rv_transfer_preview',{'request':self._preview_request,'recipe':recipe['id'],'context':context})

    def on_transfer_preview(self,args):
        if self._destroyed or self._leaving or not isinstance(args,dict) or args.get('request')!=self._preview_request or not self._preview_target:return
        screen,name,rid=self._preview_target
        if screen is not self.screen or screen._destroyed or screen._hover_name!=name or args.get('recipe')!=rid:return
        try:
            from RecipeViewer.catalog import sequence
            cells=[integer(c,0,8) for c in sequence(args.get('missing'),9)]
        except ValueError:return
        screen.clear_transfer_marks();prefix='row1_craft_' if name=='transfer_1' else 'craft_'
        for cell in cells:screen._control(prefix+str(cell)+'/missing').SetVisible(True)
        code=args.get('code')
        message=u'缺少材料' if cells else u'点击放入一份；Shift＋点击尽量填满'
        if code!='ready':message=u'合成格有不匹配的物品，请先取出' if code=='grid_not_matching' else u'暂时无法核对合成格'
        screen.show_tooltip(message);screen.position_tooltip(screen._last_hover_args)

    def on_transfer_result(self,args):
        if self._destroyed or self._leaving or not isinstance(args,dict) or args.get('request')!=self._transfer_request:return
        self._queued_transfer=None
        if args.get('ok') is True and self.screen is self._transfer_screen and self.screen is not None and self.screen.is_active():self.screen.close({})
        labels={'placed_partial':u'已有材料已放入，仍缺少部分材料','placed':u'材料已放入合成格','missing_items':u'材料不足','grid_not_empty':u'请先清空合成格',
            'grid_too_small':u'此配方需要工作台','unsupported_recipe':u'当前配方暂不支持自动填料',
            'container_closed':u'请在背包或工作台中使用填料','restored':u'填料未完成，材料已返还',
            'partial_in_grid':u'填料未完成，请检查合成格','recovery_required':u'材料返还待处理，请暂勿整理背包'}
        labels['storage_unavailable']=u'填料暂不可用，物品未变动'
        labels['grid_not_matching']=u'合成格有不匹配的物品，请先取出'
        try:
            message=labels.get(args.get('code'),u'填料未完成，请检查材料和合成格')
            if UNICODE is not str:message=message.encode('utf-8')
            clientApi.GetEngineCompFactory().CreateGame(clientApi.GetLevelId()).SetTipMessage(message)
        except (AttributeError,RuntimeError):pass

    def on_key(self, args):
        key=str(args.get('key'))
        if key in ('16','160','161'):
            if str(args.get('isDown'))=='1':self._shift_keys.add(key)
            else:self._shift_keys.discard(key)
            return
        if any(getattr(node,'_search_editing',False) for node in (self.screen,self.sidebar) if node is not None):return
        if (str(args.get('key')) in ('82', '85') and str(args.get('isDown')) == '1' and
                self.sidebar is not None and self.sidebar.hovered_item is not None and self.sidebar.root.GetVisible() and self.can_query()):
            self.sidebar.query_hovered('recipes' if str(args['key']) == '82' else 'uses')
            return
        if (str(args.get('key')) in ('82', '85') and str(args.get('isDown')) == '1' and
                self.screen is not None and self.screen.is_active()):
            self.screen.query_hovered('recipes' if str(args['key']) == '82' else 'uses')
            return
        if str(args.get('key')) != '74':
            return
        down = str(args.get('isDown')) == '1'
        if down and not self._key_down:
            self.open_viewer()
        self._key_down = down

    def on_pop(self, args):
        if screen_name(args.get('screenName', args.get('screenDef', ''))) == 'enchanting_screen':
            self.dynamic_operations.clear_options()
            if not self._destroyed and not self._leaving:
                self.NotifyToServer('rv_operation_context', {'session': 0})
        if self.is_container(args.get('screenName', args.get('screenDef', ''))):
            started=time.time();nodes=[]
            for node in (self._native_viewer,self.sidebar):
                if node is not None and node not in nodes:
                    node.detach_from_host();nodes.append(node)
            # The engine removes these child trees with the native screen.
            # Keep Python wrappers alive until PopScreenAfterClientEvent too.
            self._retired_native_nodes.extend(nodes)
            self._native_viewer=None;self.screen=None
            self._queued_transfer=None
            self._pending_container = None
            self.sidebar=None;self._container=None;self._key_down=False
            self.log('ui_pop_cleanup',{'phase':'retired','nodes':len(nodes),
                'elapsed_ms':round((time.time()-started)*1000,2)})
        if args.get('screenDef') == 'rv_ui.main' or args.get('screenName') == 'Browser':
            if self.screen is not None:self.screen.remember()
            self.screen = None
            self._key_down = False

    def localize_item(self,row):
        if row.get('subtype'):return row['name']
        key=(row['id'],row.get('aux',0));aux=0 if key[1]=='*' else key[1]
        if key in self._name_cache:return self._name_cache[key]
        try:
            comp=clientApi.GetEngineCompFactory().CreateItem(clientApi.GetLevelId())
            item_id=key[0].encode('utf-8') if UNICODE is not str else key[0]
            name=comp.GetItemHoverName(item_id,aux)
            name=re.sub(u'\u00a7.',u'',text(name,256)) if name else key[0]
        except (ContractError,UnicodeError,RuntimeError):name=key[0]
        if name==key[0]:name=self.catalog.describe_item({'id':key[0],'aux':key[1]})['name']
        if not self._world_entered and name==key[0]:return name
        self._name_cache[key]=name
        self.catalog._update_display_names({key:name})
        return name

    def _localize_batch(self):
        start=time.time()
        for unused in range(min(8 if self.ui_ready else 32,len(self._name_queue))):
            self.localize_item(self._name_queue.pop(0))
            if time.time()-start>=.002:break

    def _advance_items(self):
        if self._item_done or self.local_vanilla is None:
            return
        try:comp = clientApi.GetEngineCompFactory().CreateItem(clientApi.GetLevelId())
        except (AttributeError,RuntimeError):return
        if comp is None:return
        start = time.time()
        for unused in range(20 if self.ui_ready else 64):
            if self._item_index >= len(self._item_jobs):
                break
            name, aux = self._item_jobs[self._item_index]; self._item_index += 1
            try:
                native_name = name.encode('utf-8') if UNICODE is not str else name
                info = comp.GetItemBasicInfo(native_name, aux)
                if not self._world_entered and not (isinstance(info,dict) and info):
                    self._preload_item_retry.append((name,aux))
                    if time.time()-start>.004:break
                    continue
                if (isinstance(info,dict) and info) or name in self.item_visibility['ids']:
                    info=info if isinstance(info,dict) else {}
                    from RecipeViewer.catalog import item
                    candidate=item({'id':name,'aux':aux},metadata=True)
                    self.item_visibility['metadata_revision']=self.item_visibility.get('metadata_revision',0)+1
                    self._identity_dirty=True
                    self._identity_dirty_keys.add((name,aux))
                    self.item_metadata.setdefault((name,aux),{}).update({'itemCategory': info.get('itemCategory',''), 'itemType':info.get('itemType',''),
                        'customItemType':info.get('customItemType',''),'fuelDuration':info.get('fuelDuration',0),
                        'enchant_slot_type':info.get('enchant_slot_type',0),'maxDurability':info.get('maxDurability',0),'id_aux':info.get('id_aux'),
                        'tags':info.get('tags',[]) if isinstance(info.get('tags',[]),(list,tuple)) else []})
                    self.queue_item_states([candidate])
                    self._item_rows.append(candidate)
            except (AttributeError, RuntimeError, ValueError, TypeError):
                self._item_errors += 1
                if not self._world_entered:self._preload_item_retry.append((name,aux))
            if time.time() - start > 0.004:
                break
        if self._item_index >= len(self._item_jobs):
            self._item_done = True
            self.item_visibility['metadata_complete']=not self._preload_item_retry
        self.publish_identity_metadata(force=self._item_done)
        if self._item_done or self._item_revision == 0 or (len(self._item_rows)-self._item_published_count >= 64 and time.time()-self._item_last_publish >= 1):
            self._item_last_publish = time.time(); self._item_revision += 1
            self.local_catalog._append_items(ITEM_OWNER,self._item_revision,self._item_rows[self._item_published_count:])
            self._item_published_count = len(self._item_rows)
            self.dynamic_operations.set_examples(self.item_metadata,self.enchantment_registry)
            self.fuel_items=[{'id':key[0],'aux':key[1]} for key,value in sorted(self.item_metadata.items(),
                key=lambda kv:(0 if kv[0][0] in ('minecraft:coal','minecraft:charcoal') else 1,kv[0]))
                if isinstance(value.get('fuelDuration'),(int,float)) and 0 < value['fuelDuration'] < 1000000]
            self.log('item_complete' if self._item_done else 'item_progress',
                     {'scanned': self._item_index, 'total': len(self._item_jobs),
                      'accepted': len(self._item_rows), 'errors': self._item_errors,'fuels':len(self.fuel_items)})
            self.merge_catalogs()
            if self.screen is not None:
                self.screen.refresh()

    def advance_creative_catalogs(self):
        if self._destroyed or self._leaving:return
        read=getattr(clientApi,'GetModConfigJson',None)
        if read is None:return
        if self.creative_discovery.advance(read):
            self.item_visibility.update(creative_revision=self.creative_discovery.revision,
                                        creative_catalogs=self.creative_discovery.catalogs)
            self.log('creative_catalog',{'namespaces':len(self.creative_discovery.catalogs),
                                        'revision':self.creative_discovery.revision})

    def warm_gallery(self):
        if not (self.ui_ready or self._data_ready) or self._destroyed or self._leaving:return
        # Build from committed items while a newer recipe snapshot is in flight.
        # Receiver readiness describes the transfer, not catalog availability.
        epoch=(self.catalog.serial-self.catalog.name_serial,self.dynamic_operations.serial,self.item_visibility['identity_size'],self.item_visibility['ready'],self.item_visibility['identity_revision'],self.item_visibility['creative_revision'])
        if self.gallery_cache.get('warm_epoch')==epoch and not self.gallery_cache.get('pending') and self.gallery_cache.get('name_serial')==self.catalog.name_serial:return
        from RecipeViewer.view import Browser
        browser=self._gallery_worker
        if browser is None:browser=Browser(self.catalog,60,deferred=True);self._gallery_worker=browser
        browser.operations=self.dynamic_operations
        browser.display_overlay=self.display_overlay
        browser.item_metadata=self.item_metadata;browser.visibility=self.item_visibility;browser.shared_cache=self.gallery_cache
        started=time.time()
        # Startup warming is always budgeted, including the first small catalog.
        browser.request_background()
        browser.advance_background(max_steps=256,budget_ms=3)
        cache=self.gallery_cache
        if cache.get('job') or cache.get('names_job') or cache.get('query_job'):return
        target=cache.get('query_target');query=target[2] if target else None
        if (cache.get('key')!=cache['desired'][0] or cache.get('name_serial')!=self.catalog.name_serial or
                (query and (query[0] or query[1] is not None) and query not in cache.get('queries',{}))):return
        cache['pending']=False
        if self.gallery_cache.get('warm_epoch')==epoch:return
        self.gallery_cache['warm_epoch']=epoch
        aliases=[values for values in self.gallery_cache.get('aliases',{}).values() if len(values)>1]
        self.log('gallery_warm',{'items':len(self.gallery_cache.get('rows',())),'elapsed_ms':round((time.time()-started)*1000,2),
            'ui_ready':self.ui_ready,'registry_complete':self.registry_complete,'items_complete':self._item_done,
            'alias_groups':len(aliases),'alias_samples':aliases[:16],
            'identity_stats':self.gallery_cache.get('identity_stats',{})})

    def prefer_server_scan(self):
        status=self._server_vanilla_status
        if self._using_server_vanilla:return True
        if self.receiver._finish is not None or getattr(self.receiver,'_stream',None) is not None:return True
        if (status and status['state'] in ('error','empty')) or self.receiver.last_error:return False
        if self._first_request_at is None:return True
        return time.time()-self._server_seen_at<15 or time.time()-self._first_request_at<10

    def advance_local(self):
        can_scan = self.can_query() or (self._data_ready and not self.ui_ready and not self._destroyed and not self._leaving)
        if not can_scan or time.time() - self._last_local_tick < 0.03:
            return
        self._last_local_tick = time.time()
        started = self._last_local_tick
        if self.ui_ready or self._data_ready:
            self.advance_creative_catalogs()
            self._advance_items()
        after_items=time.time()
        if self.local_vanilla is not None and not self.local_vanilla.done and not self._using_server_vanilla and not self.prefer_server_scan():
            revision = self.local_vanilla.revision
            self.local_vanilla.step(8)
            self.vanilla_status = self.local_vanilla.status()
            changed = revision != self.local_vanilla.revision
            if changed:
                self.merge_catalogs()
            if self.screen is not None and (changed or time.time()-self._last_progress_ui >= .25):
                self._last_progress_ui = time.time()
                if changed:self.screen.refresh()
                else:self.screen.update_loading_status(self.vanilla_status)
        after_recipes=time.time()
        if self.ui_ready or self._data_ready: self._localize_batch()
        self.warm_gallery()
        working = (not self._item_done or bool(self._name_queue) or
                   (self.local_vanilla is not None and not self.local_vanilla.done and not self._using_server_vanilla))
        if working and time.time()-self._last_loading_log >= 2:
            self._last_loading_log = time.time()
            self.log('loading_progress', {'ui_ready':self.ui_ready,'using_server':self._using_server_vanilla,
                'recipe_queries':self.local_vanilla.index if self.local_vanilla is not None else 0,
                'pending_rows':len(self.local_vanilla._pending_rows) if self.local_vanilla is not None else 0,
                'items_scanned':self._item_index,'names_remaining':len(self._name_queue),
                'step_ms':round((time.time()-started)*1000,2),
                'items_ms':round((after_items-started)*1000,2),
                'recipes_ms':round((after_recipes-after_items)*1000,2),
                'names_ms':round((time.time()-after_recipes)*1000,2)})

    def Update(self):
        self.advance_player_display()
        if self._destroyed or self._leaving:
            return
        self.request_registry()
        self.flush_native_context()
        self.advance_receiver(True)
        self.publish_identity_metadata()
        for result in self.lookups.expire():self._lookup_finished(result)
        if self._queued_transfer and time.time()>self._transfer_deadline:self._queued_transfer=None
        if self.sidebar is not None and not self.sidebar._destroyed:
            self.sidebar.Update()
        if self.screen is not None and self.screen is self._native_viewer:self.screen.Update()
        elif self.screen is not None and not self.screen._destroyed:self.screen.poll_search()
        self.advance_local()
        if self.ui_ready or (self._data_ready and clientApi.GetLocalPlayerId() not in (None,'','-1',-1)):self.advance_item_states()
        delay = 3 if self.receiver.ready else 15
        if self._pending and time.time() - self._last_request > delay:
            self.request_catalog()

    def Destroy(self):
        self._retired_native_nodes=[]
        self.display_overlay.clear()
        self.transfer_handlers.clear()
        self._destroyed = True
        self.clear_native_viewer(False)
        for namespace, system, event, callback in self.events:
            self.UnListenForEvent(namespace, system, event, self, callback)
        for screen in (self.screen, self.sidebar, self.launcher):
            if screen is not None:
                screen._destroyed = True
        # The native UI manager destroys nodes on world teardown. Calling UI
        # or item APIs here can be too late: the native level is already gone.
        self.screen = None; self.sidebar = None; self.launcher = None
