# -*- coding: utf-8 -*-
import server.extraServerApi as serverApi
import time
import copy
from RecipeViewer.catalog import Catalog
from RecipeViewer.manager import RecipeManager
from RecipeViewer.lookup import LookupQueue
from RecipeViewer.catalog import encoded, integer
from RecipeViewer.transport import Publisher
from RecipeViewer.vanilla import VanillaProvider
from RecipeViewer.vanilla_seeds import QUERIES as BASE_QUERIES
from RecipeViewer.stations import expanded_queries
from RecipeViewer.diagnostics import record
from RecipeViewer.operations import Operations, stack
QUERIES = expanded_queries(BASE_QUERIES)

class ServerSystem(serverApi.GetServerSystemCls()):
    def __init__(self, namespace, systemName):
        super(ServerSystem, self).__init__(namespace, systemName)
        self.catalog = RecipeManager()
        from RecipeViewer.machine_transfer import Backends
        self.machine_backends=Backends(self.catalog,serverApi.GetPlayerList)
        self.player_displays={};self._player_display_publishers={};self._player_display_cursor=0
        self.publisher = Publisher(self.catalog, self.NotifyToClient, serverApi.GetPlayerList, cooperative=True,streaming=True)
        self._serial = self.catalog.serial; self._destroyed = False
        self.vanilla = None; self._status_time = -100
        self._enchant_serial = 0; self._operation_sessions = {}
        self._registry_ids=None;self._registry_out={}
        from RecipeViewer.item_states import ServerStates
        self.item_states=ServerStates()
        self._coverage_offset=0
        self._preview_last={};self._probe_last={}
        self.lookups=LookupQueue()
        self._transfer_busy=set();self._transfer_last={};self._transfer_requests={};self._transfer_recovery={};self._refund_checked=set();self._refund_tick=-100
        self._manual_refunds=set();self._refund_clear_pending=set()
        self.ListenForEvent('RecipeViewer', 'ClientSystem', 'rv_catalog_request', self, self.on_request)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_player_display_request',self,self.on_player_display_request)
        self.ListenForEvent('RecipeViewer', 'ClientSystem', 'rv_operation_context', self, self.on_operation_context)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_registry_request',self,self.on_registry_request)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_item_states_request',self,self.on_item_states_request)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_transfer_request',self,self.on_transfer_request)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_transfer_preview',self,self.on_transfer_preview)
        self.ListenForEvent('RecipeViewer','ClientSystem','rv_recipe_probe',self,self.on_recipe_probe)
        self.engine = (serverApi.GetEngineNamespace(), serverApi.GetEngineSystemName())
        for event in ('LoadServerAddonScriptsAfter', 'AddServerPlayerEvent'):
            self.ListenForEvent(self.engine[0], self.engine[1], event, self, self.on_loaded)
        self.ListenForEvent(self.engine[0], self.engine[1], 'PlayerIntendLeaveServerEvent', self, self.on_leaving)
        self.ListenForEvent(self.engine[0], self.engine[1], 'OnItemPutInEnchantingModelServerEvent', self, self.on_enchant_options)
        self.ListenForEvent(self.engine[0], self.engine[1], 'UIContainerItemChangedServerEvent', self, self.on_ui_item_changed)

    def on_operation_context(self, args):
        if self._destroyed or not isinstance(args, dict): return
        player = args.get('__id__')
        if player not in serverApi.GetPlayerList(): return
        try:
            session = integer(args.get('session'), 0, 2147483647)
        except ValueError: return
        if session: self._operation_sessions[player] = session
        else: self._operation_sessions.pop(player, None)
        self._preview_last.pop(player,None);self._probe_last.pop(player,None)

    def update_player_display(self,name,owner,values,player):
        from RecipeViewer.overlays import validate_private
        if player not in serverApi.GetPlayerList():raise ValueError('unknown display player')
        if len(self.player_displays)>=64 and player not in self.player_displays:raise ValueError('too many display players')
        original=self.player_displays.get(player);stage=Catalog()
        if original is not None:stage._merge_validated([(original,k) for k in original._providers])
        changed=getattr(stage,name)(owner) if values is None else getattr(stage,name)(owner,values)
        if not changed:return False
        validate_private(stage)
        if original is None:
            original=Catalog();self.player_displays[player]=original
        original._merge_validated([(stage,k) for k in stage._providers])
        self.NotifyToClient(player,'rv_player_display_changed',{'serial':original.serial})
        return True

    def on_player_display_request(self,args):
        if self._destroyed or not isinstance(args,dict):return
        player=args.get('__id__')
        if player not in serverApi.GetPlayerList():return
        try:integer(args.get('request'),1,2147483647)
        except ValueError:return
        catalog=self.player_displays.get(player)
        if catalog is None:
            if len(self.player_displays)>=64:return
            catalog=Catalog();self.player_displays[player]=catalog
        publisher=self._player_display_publishers.get(player)
        if publisher is None:
            publisher=Publisher(catalog,lambda p,e,v:self.NotifyToClient(p,'rv_player_display_chunk',v),serverApi.GetPlayerList,cooperative=True,streaming=True)
            self._player_display_publishers[player]=publisher
        publisher.request(args)

    def advance_player_displays(self):
        live=set(serverApi.GetPlayerList())
        for player in list(self._player_display_publishers):
            if player not in live:self._player_display_publishers.pop(player,None);self.player_displays.pop(player,None)
        active=sorted(self._player_display_publishers)
        if not active:return
        start=self._player_display_cursor%len(active)
        for i in range(min(4,len(active))):self._player_display_publishers[active[(start+i)%len(active)]].advance(4)
        self._player_display_cursor=(start+4)%len(active)

    def on_registry_request(self,args):
        if self._destroyed or not isinstance(args,dict) or args.get('__id__') not in serverApi.GetPlayerList() or args.get('request')!=1:return
        try:
            from RecipeViewer.catalog import identifier,sequence
            if self._registry_ids is None:
                comp=serverApi.GetEngineCompFactory().CreateItem(serverApi.GetLevelId())
                ids=[];seen=set();rejected=0
                for n in sequence(comp.GetLoadItems(False),16384):
                    try:
                        value=identifier(n)
                        if value!='minecraft:air' and value not in seen:ids.append(value);seen.add(value)
                    except ValueError:rejected+=1
                # A pre-UI request may arrive before the engine registry is
                # populated. Do not freeze a transient empty result forever.
                if not ids:return
                self._registry_ids=ids
                if rejected:self.log('registry_rejected',{'count':rejected})
            if self.vanilla is not None:self.vanilla.extend_queries(self._registry_ids)
            self._registry_out[args['__id__']]=0
        except (AttributeError,RuntimeError,ValueError,TypeError):
            self.log('registry_error',{'reason':'loaded_item_registry_unavailable'})

    def on_item_states_request(self,args):
        if self._destroyed or not isinstance(args,dict):return
        player=args.get('__id__')
        if player not in serverApi.GetPlayerList():return
        known=set(self._registry_ids or ())
        self.item_states.add(player,args.get('request'),args.get('items'),
            lambda name,aux:name in known or (name,aux) in self.catalog._item_lookup)

    def advance_item_states(self):
        if self._destroyed or not self.item_states.players:return
        self.item_states.advance(serverApi.GetEngineCompFactory(),serverApi.GetLevelId(),
            self.NotifyToClient,serverApi.GetPlayerList())

    def on_transfer_request(self,args):
        if self._destroyed or not isinstance(args,dict):return
        player=args.get('__id__')
        if player not in serverApi.GetPlayerList() or player in self._transfer_busy:return
        request=0
        try:
            from RecipeViewer.catalog import identifier
            request=integer(args.get('request'),1,2147483647);rid=identifier(args.get('recipe'))
            context=args.get('context')
            maximum=args.get('max_transfer',False)
            if not isinstance(maximum,bool):return
            if context not in ('inventory_screen','crafting_screen'):return
            if request<=self._transfer_requests.get(player,0) or time.time()-self._transfer_last.get(player,-100)<1:return
            self._transfer_requests[player]=request;self._transfer_last[player]=time.time()
            recipe=self.catalog._recipes.get(rid)
            private=self.player_displays.get(player)
            if private is not None and (rid in private._recipe_masks[0] or recipe and recipe['type'] in private._recipe_masks[1]):
                self.NotifyToClient(player,'rv_transfer_result',{'request':request,'ok':False,'code':'unsupported_recipe'});return
            from RecipeViewer.transfer_api import binding
            capability=binding(self.catalog,recipe,context)
            if capability is None or capability['handler']!='native_crafting' or (maximum and not capability['supports_max']):
                self.NotifyToClient(player,'rv_transfer_result',{'request':request,'ok':False,'code':'unsupported_recipe'});return
            from RecipeViewer.transfer import execute,save_recovery
            factory=serverApi.GetEngineCompFactory();self._transfer_busy.add(player)
            if player not in self._refund_checked:
                extra=factory.CreateExtraData(player)
                if not callable(getattr(extra,'SetExtraData',None)):raise ValueError('recovery_storage_unavailable')
                receipt=extra.GetExtraData('recipe_viewer:transfer_refund')
                if receipt:self._transfer_recovery[player]=receipt;self._manual_refunds.add(player)
                self._refund_checked.add(player)
            if player in self._transfer_recovery or player in self._refund_clear_pending:result={'ok':False,'code':'recovery_required'}
            elif save_recovery(factory,player,{}) is not True:result={'ok':False,'code':'storage_unavailable'}
            else:result=execute(factory.CreateItem(player),player,recipe,context,max_transfer=maximum,native_crafting=True)
            if result.get('recovery'):
                self._transfer_recovery[player]=result['recovery'];save_recovery(factory,player,result['recovery'])
            self.NotifyToClient(player,'rv_transfer_result',{'request':request,'ok':result['ok'],'code':result['code']})
            self.log('transfer_result',{'ok':result['ok'],'code':result['code'],'diagnostic':result.get('diagnostic',{})})
        except (ValueError,TypeError,RuntimeError,AttributeError):
            self.NotifyToClient(player,'rv_transfer_result',{'request':request,'ok':False,'code':'unavailable'})
        finally:self._transfer_busy.discard(player)

    def on_recipe_probe(self,args):
        if self._destroyed or self.vanilla is None or not isinstance(args,dict):return
        player=args.get('__id__');now=time.time()
        if player not in serverApi.GetPlayerList():return
        try:
            from RecipeViewer.catalog import identifier
            name=identifier(args.get('item'));aux=integer(args.get('aux',0),0,32767)
            if name not in (self._registry_ids or []) and (name,aux) not in self.catalog._item_lookup:return
            direction=args.get('direction','input')
            if direction not in ('input','result'):return
            if 'request' in args:
                request=integer(args['request'],1,2147483647)
                self.lookups.add(player,request,(name,aux,direction))
            if 'request' not in args and now-self._probe_last.get(player,-100)>=.5:
                self._probe_last[player]=now;self.vanilla.queue_probe(name,aux,direction)
        except (ValueError,TypeError):return

    def advance_lookups(self):
        if self._destroyed or self.vanilla is None:return
        self.lookups.advance(self.vanilla.component,self.NotifyToClient,serverApi.GetPlayerList(),self.publish_lookup_rows,self.vanilla)

    def publish_lookup_rows(self,rows):
        from RecipeViewer.vanilla import OWNER
        new=[r for r in rows if r['id'] not in self.catalog._recipes]
        if not new:return True
        try:self.catalog._append_recipes(OWNER,self.vanilla.revision+1,new)
        except (ValueError,RuntimeError,TypeError) as error:
            self.log('recipe_lookup',{'state':'publish_error','reason':str(error)[:160]});return False
        for row in new:
            self.vanilla.rows[row['id']]=row
            tag=row['type'].split('/')[-1]
            if tag in self.vanilla.stations:self.vanilla.stations[tag]['recipes']+=1
        self.vanilla._published_ids.update(r['id'] for r in new)
        self.vanilla.published_count=len(self.vanilla._published_ids);self.vanilla.revision+=1
        return True

    def on_transfer_preview(self,args):
        if self._destroyed or not isinstance(args,dict):return
        player=args.get('__id__');now=time.time()
        if player not in serverApi.GetPlayerList() or now-self._preview_last.get(player,-100)<.1:return
        self._preview_last[player]=now
        try:
            from RecipeViewer.catalog import identifier
            from RecipeViewer.transfer import plan,identity_resolver
            request=integer(args.get('request'),1,2147483647);rid=identifier(args.get('recipe'));context=args.get('context')
            if context not in ('inventory_screen','crafting_screen'):return
            recipe=self.catalog._recipes.get(rid)
            from RecipeViewer.transfer_api import binding
            capability=binding(self.catalog,recipe,context)
            if capability is None or capability['handler']!='native_crafting':return
            comp=serverApi.GetEngineCompFactory().CreateItem(player)
            slots=range(32,41) if context=='crafting_screen' else range(28,32)
            existing=dict((s,comp.GetPlayerUIItem(player,s,True)) for s in slots)
            p=plan(recipe,comp.GetPlayerAllItems(0,True),context,allow_partial=True,resolver=identity_resolver(comp),existing=existing,native_crafting=True)
            result={'request':request,'recipe':rid,'missing':[r['cell'] for r in p['missing']],'code':'ready'}
        except (ValueError,TypeError,RuntimeError,AttributeError) as error:
            result={'request':args.get('request'),'recipe':args.get('recipe'),'missing':[],'code':'grid_not_matching' if str(error)=='grid_not_matching' else 'unavailable'}
        self.NotifyToClient(player,'rv_transfer_preview_result',result)

    def recover_transfers(self):
        if time.time()-self._refund_tick<1:return
        self._refund_tick=time.time()
        from RecipeViewer.transfer import recover,save_recovery
        factory=serverApi.GetEngineCompFactory()
        for player in serverApi.GetPlayerList():
            if player in self._transfer_busy:continue
            try:
                if player not in self._refund_checked:
                    receipt=factory.CreateExtraData(player).GetExtraData('recipe_viewer:transfer_refund')
                    if receipt:self._transfer_recovery[player]=receipt;self._manual_refunds.add(player)
                    self._refund_checked.add(player)
                if player in self._refund_clear_pending:
                    if save_recovery(factory,player,None):
                        self._refund_clear_pending.discard(player);self._manual_refunds.discard(player);self._transfer_recovery.pop(player,None)
                    continue
                if player in self._manual_refunds:continue
                if player in self._transfer_recovery and recover(factory.CreateItem(player),self._transfer_recovery[player]):
                    self._transfer_recovery.pop(player,None);self._refund_clear_pending.add(player)
                    if save_recovery(factory,player,None):self._refund_clear_pending.discard(player)
            except (AttributeError,ValueError,RuntimeError,TypeError):pass

    def on_ui_item_changed(self, args):
        # PlayerUISlot.EnchantingInput = 14. Inputs change invalidates old options.
        if not self._destroyed and args.get('slot') == 14 and args.get('playerId'):
            self._send_enchant_options(args['playerId'], None, [])

    def _send_enchant_options(self, player, item, options):
        session = self._operation_sessions.get(player)
        if session is None: return
        self._enchant_serial += 1
        self.NotifyToClient(player, 'rv_enchant_options', {'serial': self._enchant_serial,
            'session': session, 'item': item, 'options': options})

    def on_enchant_options(self, args):
        if self._destroyed or not isinstance(args, dict): return
        player = args.get('playerId')
        if player not in serverApi.GetPlayerList(): return
        try:
            comp = serverApi.GetEngineCompFactory().CreateItem(player)
            source = comp.GetPlayerUIItem(player, 14, True)
            probe = Operations(); probe.enchanting({'item': source, 'options': args.get('options', [])})
            if stack(source) is None:
                self._send_enchant_options(player, None, []); return
            # Copy only after validation. Neither args.change nor engine options are written.
            self._send_enchant_options(player, copy.deepcopy(source), copy.deepcopy(args.get('options', [])))
        except (AttributeError, RuntimeError, ValueError, TypeError):
            self._send_enchant_options(player, None, [])

    def on_leaving(self, args):
        player=args.get('playerId');self._player_display_publishers.pop(player,None);self.player_displays.pop(player,None)
        self.machine_backends.leave(args.get('id',args.get('playerId',args.get('__id__'))))
        self.item_states.remove(args.get('playerId'))
        player = args.get('playerId')
        self._operation_sessions.pop(player, None)
        self._transfer_requests.pop(player,None);self._transfer_last.pop(player,None);self._refund_checked.discard(player)
        if player and not self._destroyed:
            self.NotifyToClient(player, 'rv_world_leaving', {})

    def log(self, event, payload):
        # Only recipe/loader diagnostics, never process arguments or player inventory.
        print('[RecipeViewer] ' + event + ' ' + encoded(payload)[:4000])
        record('server', event, payload)

    def on_loaded(self, args):
        if self.vanilla is not None or self._destroyed:
            return
        component = serverApi.GetEngineCompFactory().CreateRecipe(serverApi.GetLevelId())
        self.vanilla = VanillaProvider(self.catalog, component, QUERIES, self.log, progressive=False)
        try:
            ids=serverApi.GetEngineCompFactory().CreateItem(serverApi.GetLevelId()).GetLoadItems(False)
            if ids:self.vanilla.extend_queries(ids)
        except (AttributeError,ValueError,RuntimeError,TypeError):pass
        self.log('vanilla_begin', self.vanilla.status())

    def vanilla_status(self):
        return self.vanilla.status() if self.vanilla is not None else {
            'state': 'waiting', 'scanned': 0, 'total': len(QUERIES), 'recipes': 0, 'rejected': 0}

    def on_request(self, args):
        if not self._destroyed:
            accepted = self.publisher.request(args)
            if accepted:
                self.NotifyToClient(args['__id__'], 'rv_vanilla_status', self.vanilla_status())
            return accepted
        return False

    def Update(self):
        self.advance_player_displays()
        if self._destroyed:
            return
        self.advance_item_states()
        self.advance_lookups()
        if self.vanilla is not None and not self.vanilla.done and not self.lookups.jobs:
            self.vanilla.step(32)
            if self.vanilla.done or time.time() - self._status_time >= 1:
                self._status_time = time.time()
                self.BroadcastToAllClient('rv_vanilla_status', self.vanilla.status())
        elif self.vanilla is not None and self.vanilla.done and self._coverage_offset<len(self.vanilla.jobs):
            from RecipeViewer.diagnostics import coverage_page
            coverage_page('server',self._coverage_offset,len(self.vanilla.jobs),self.vanilla.coverage_page(self._coverage_offset),self.vanilla.coverage_run)
            self._coverage_offset=min(self._coverage_offset+128,len(self.vanilla.jobs))
        preparing=self.publisher._prepare is not None or bool(self.publisher.outboxes)
        self.publisher.advance(16)
        if preparing and self.publisher._prepare is None and not self.publisher.outboxes:self.log('snapshot_prepared',dict(self.publisher.work_stats))
        if self.publisher.outboxes and time.time()-self._status_time>=1:
            self._status_time=time.time();self.BroadcastToAllClient('rv_vanilla_status',self.vanilla_status())
        self.recover_transfers()
        for player,offset in list(self._registry_out.items()):
            if player not in serverApi.GetPlayerList():self._registry_out.pop(player,None);continue
            total=len(self._registry_ids)
            self.NotifyToClient(player,'rv_registry_page',{'request':1,'total':total,'offset':offset,'ids':self._registry_ids[offset:offset+64]})
            if offset+64>=total:self._registry_out.pop(player,None)
            else:self._registry_out[player]=offset+64
        if not self._destroyed and self._serial != self.catalog.serial:
            self._serial = self.catalog.serial
            self.BroadcastToAllClient('rv_catalog_changed', {'serial': self._serial})

    def Destroy(self):
        self._destroyed = True
        self._player_display_publishers.clear();self.player_displays.clear()
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_player_display_request',self,self.on_player_display_request)
        self.machine_backends.handlers.clear();self.machine_backends.requests.clear();self.machine_backends.last.clear()
        self.UnListenForEvent('RecipeViewer', 'ClientSystem', 'rv_catalog_request', self, self.on_request)
        self.UnListenForEvent('RecipeViewer', 'ClientSystem', 'rv_operation_context', self, self.on_operation_context)
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_registry_request',self,self.on_registry_request)
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_item_states_request',self,self.on_item_states_request)
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_transfer_request',self,self.on_transfer_request)
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_transfer_preview',self,self.on_transfer_preview)
        self.UnListenForEvent('RecipeViewer','ClientSystem','rv_recipe_probe',self,self.on_recipe_probe)
        for event in ('LoadServerAddonScriptsAfter', 'AddServerPlayerEvent'):
            self.UnListenForEvent(self.engine[0], self.engine[1], event, self, self.on_loaded)
        self.UnListenForEvent(self.engine[0], self.engine[1], 'PlayerIntendLeaveServerEvent', self, self.on_leaving)
        self.UnListenForEvent(self.engine[0], self.engine[1], 'OnItemPutInEnchantingModelServerEvent', self, self.on_enchant_options)
        self.UnListenForEvent(self.engine[0], self.engine[1], 'UIContainerItemChangedServerEvent', self, self.on_ui_item_changed)
        self.publisher.outboxes.clear()
        self._operation_sessions.clear()
