# -*- coding: utf-8 -*-
"""Shared plain-stack planning and local server adapters. No network dispatch."""
import copy
import time
from RecipeViewer.catalog import fields,sequence,integer,identifier,owned,encoded,ContractError
from RecipeViewer.transfer import key,plain,same,matches
from RecipeViewer.transfer_api import binding

MAX_BACKENDS=64
METHODS=('validate','read_state','stack_limit','write_inventory_slot','write_input_slot','load_recovery','store_recovery')


def plan(recipe,inventory,inputs,slot_map,max_transfer=False,allow_partial=True,stack_limit=None):
    if not isinstance(max_transfer,bool) or not isinstance(allow_partial,bool):raise ContractError('transfer flags must be bool')
    inventory=copy.deepcopy(sequence(inventory,36,36));inputs=copy.deepcopy(sequence(inputs,64,1))
    mapping=list(sequence(slot_map,len(recipe['inputs']),len(recipe['inputs'])))
    used=set()
    for i,slot in enumerate(mapping):
        if slot is None:
            if recipe['inputs'][i].get('role','ingredient')!='catalyst':raise ContractError('unmapped material input')
            continue
        slot=integer(slot,0,len(inputs)-1)
        if slot in used:raise ContractError('duplicate machine slot')
        used.add(slot)
        value=inputs[slot]
        if key(value) and (not plain(value) or not any(matches(value,o,None) for o in recipe['inputs'][i]['items'])):
            return {'ok':False,'code':'grid_not_matching','missing_inputs':[]}
    if not used:raise ContractError('no fillable inputs')
    if any(key(value) for i,value in enumerate(inputs) if i not in used):return {'ok':False,'code':'grid_not_matching','missing_inputs':[]}
    def attempt(mult,partial):
        bag=copy.deepcopy(inventory);target=copy.deepcopy(inputs);missing=[];moved=0
        for i,slot in enumerate(mapping):
            if slot is None:continue
            ingredient=recipe['inputs'][i];count=integer(ingredient.get('count',1),1,64)
            current=target[slot];chosen=key(current)
            for index,value in enumerate(bag):
                if chosen is None and plain(value) and any(matches(value,o,None) for o in ingredient['items']):chosen=key(value)
            if chosen is None:
                missing.append(i);continue
            limit=integer(stack_limit(*chosen) if stack_limit is not None else 64,1,64)
            held=current['count'] if key(current) else 0;wanted=max(held,count*mult)
            if wanted>limit:return {'ok':False,'code':'stack_limit','missing_inputs':[i]}
            needed=wanted-held
            for index,value in enumerate(bag):
                if not needed:break
                if not plain(value) or key(value)!=chosen:continue
                take=min(needed,value['count']);needed-=take;moved+=take
                if key(target[slot]) is None:target[slot]=copy.deepcopy(value);target[slot]['count']=take
                else:target[slot]['count']+=take
                value['count']-=take
                if not value['count']:bag[index]=None
            if needed:missing.append(i)
        if missing and not partial:return {'ok':False,'code':'missing_items','missing_inputs':missing}
        if not moved:return {'ok':not missing,'code':'already_loaded' if not missing else 'missing_items','missing_inputs':missing}
        return {'ok':True,'code':'placed_partial' if missing else 'placed','missing_inputs':missing,
            'inventory':bag,'inputs':target,'before_inventory':inventory,'before_inputs':inputs,'slot_map':mapping}
    if max_transfer:
        low=1;high=64;best=None
        while low<=high:
            mid=(low+high)//2;result=attempt(mid,False)
            if result['ok']:best=result;low=mid+1
            else:high=mid-1
        return best or attempt(1,False)
    return attempt(1,allow_partial)


def state(backend,player,target):
    value=backend.read_state(player,target)
    fields(value,('inventory','inputs','slot_map'),('inventory','inputs','slot_map'))
    if len(encoded(value))>131072:raise ContractError('machine state too large')
    sequence(value['inventory'],36,36);sequence(value['inputs'],64,1)
    return copy.deepcopy(value)


class Backends(object):
    def __init__(self,catalog,players,clock=time.time):
        self.catalog=catalog;self.players=players;self.clock=clock;self.handlers={};self.requests={};self.busy=set();self.last={}
    def register(self,owner,type_id,backend):
        owner=identifier(owner);type_id=owned(type_id,owner)
        if not all(callable(getattr(backend,n,None)) for n in METHODS):raise ContractError('incomplete machine backend')
        existing=self.handlers.get(type_id)
        if existing==(owner,backend):return False
        if existing is not None:raise ContractError('remove backend before replacing')
        if len(self.handlers)>=MAX_BACKENDS:raise ContractError('too many machine backends')
        self.handlers[type_id]=(owner,backend);return True
    def remove(self,owner,type_id):
        owner=identifier(owner);type_id=owned(type_id,owner)
        if type_id not in self.handlers:return False
        del self.handlers[type_id];return True
    def leave(self,player):
        self.requests=dict((k,v) for k,v in self.requests.items() if k[0]!=player)
        self.last=dict((k,v) for k,v in self.last.items() if k[0]!=player)
        self.busy=set(k for k in self.busy if k[0]!=player)
    def execute(self,owner,recipe_id,event,context,target,max_transfer=False,allow_partial=True,overlay=None):
        failure={'ok':False,'code':'unavailable','missing_inputs':[]}
        try:
            owner=identifier(owner);recipe_id=owned(recipe_id,owner)
            if not isinstance(event,dict):return failure
            player=event.get('__id__');request=integer(event.get('request'),1,2147483647)
            if player not in self.players() or len(encoded(target))>4096:return failure
            recipe=self.catalog._recipes.get(recipe_id);capability=binding(self.catalog,recipe,context)
            if not capability or capability['handler']!='provider':return failure
            if overlay is not None and (recipe['id'] in overlay._recipe_masks[0] or recipe['type'] in overlay._recipe_masks[1]):return failure
            if not isinstance(max_transfer,bool) or not isinstance(allow_partial,bool):return failure
            if max_transfer and not capability['supports_max']:return failure
            handler=self.handlers.get(recipe['type'])
            if handler is None or handler[0]!=owner:return failure
            backend=handler[1];key_=(player,owner,recipe['type'])
            if key_ in self.busy or request<=self.requests.get(key_,0) or self.clock()-self.last.get(key_,-100)<.25:return failure
            if backend.validate(player,target,copy.deepcopy(recipe),copy.deepcopy(event)) is not True:return failure
            if len(self.requests)>=4096 and key_ not in self.requests:return failure
            self.requests[key_]=request;self.last[key_]=self.clock();self.busy.add(key_)
            try:
                if backend.load_recovery(player,target):return {'ok':False,'code':'recovery_required','missing_inputs':[]}
                current=state(backend,player,target)
                if capability.get('supports_top_up') is False and any(key(v) for v in current['inputs']):return failure
                planned=plan(recipe,current['inventory'],current['inputs'],current['slot_map'],max_transfer,
                    allow_partial and capability.get('supports_partial') is not False,backend.stack_limit)
                if not planned['ok'] or 'inventory' not in planned:return dict((k,v) for k,v in planned.items() if k in ('ok','code','missing_inputs'))
                from RecipeViewer.transfer import execute_machine_plan
                return execute_machine_plan(backend,player,target,recipe,event,planned)
            finally:self.busy.discard(key_)
        except Exception:return failure
