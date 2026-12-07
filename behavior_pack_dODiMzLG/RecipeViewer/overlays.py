# -*- coding: utf-8 -*-
"""Private client display state; NBT variants never enter the shared catalog."""
import copy
import math
from RecipeViewer.catalog import Catalog,ContractError,TEXT,INTEGER,fields,identifier,integer,item,sequence,text,encoded
from RecipeViewer.display import rows,masked
from RecipeViewer.transport import Receiver

MAX_LOCAL_ITEMS=1024
MAX_PRIVATE_BYTES=262144


def safe_data(value,depth=0):
    if depth>8:raise ContractError('stack nesting too deep')
    if isinstance(value,dict):
        if len(value)>128:raise ContractError('too many stack fields')
        for k,v in value.items():text(k,128);safe_data(v,depth+1)
    elif isinstance(value,(list,tuple)):
        if len(value)>128:raise ContractError('stack array too large')
        for v in value:safe_data(v,depth+1)
    elif isinstance(value,TEXT):
        if len(value)>16384:raise ContractError('stack text too large')
    elif value is None or isinstance(value,INTEGER+(bool,)):pass
    elif isinstance(value,float):
        if math.isnan(value) or math.isinf(value):raise ContractError('invalid stack number')
    else:raise ContractError('stack must be data only')


def validate_private(catalog):
    if catalog._snapshot_bytes>MAX_PRIVATE_BYTES:raise ContractError('private display too large')
    if sum(sum(len(v) for v in p.get('display',{}).values()) for p in catalog._providers.values())>MAX_LOCAL_ITEMS:
        raise ContractError('too many private display rules')


class PrivateCatalog(Catalog):
    def validate(self,stage):
        validate_private(stage)
        if any(p['types'] or p['recipes'] or p['items'] for p in stage._providers.values()):raise ContractError('private channel accepts display rules only')
    def import_snapshot(self,snapshot):
        if len(encoded(snapshot))>MAX_PRIVATE_BYTES:raise ContractError('private snapshot too large')
        stage=Catalog();stage.import_snapshot(snapshot);self.validate(stage)
        return self._merge_validated([(stage,k) for k in stage._providers])
    def import_snapshot_steps(self,snapshot,consume=False):
        if len(encoded(snapshot))>MAX_PRIVATE_BYTES:raise ContractError('private snapshot too large')
        stage=Catalog()
        for unused in stage.import_snapshot_steps(snapshot,consume):yield None
        self.validate(stage);self._merge_validated([(stage,k) for k in stage._providers])


class PrivateReceiver(Receiver):
    def start(self,request):
        super(PrivateReceiver,self).start(request);self._private_bytes=0;self._private_seen=set()
    def feed(self,args):
        if not isinstance(args,dict) or self.request is None or args.get('request')!=self.request:return False
        try:
            index=integer(args.get('index'),0,1023)
            if 'stream' in args:integer(args.get('parts'),1,32)
            else:integer(args.get('total'),1,32);integer(args.get('length'),1,MAX_PRIVATE_BYTES)
            if index not in self._private_seen:
                self._private_seen.add(index);self._private_bytes+=len(text(args.get('data'),8192))
            if self._private_bytes>MAX_PRIVATE_BYTES*2:raise ContractError('private wire too large')
        except (ValueError,TypeError):
            self._finish=None;self._stream=None;self.parts={};self.deadline=0;self.last_error='invalid private packet';return False
        return super(PrivateReceiver,self).feed(args)


class Overlay(object):
    def __init__(self):
        self.catalog=Catalog();self.server_catalog=PrivateCatalog();self.variants={};self.handlers={};self.revision=0
    @property
    def serial(self):return self.revision+self.catalog.serial+self.server_catalog.serial
    def item_count(self):return len(self.catalog._items)+len(self.server_catalog._items)+len(self.variants)
    def register(self,owner,item_id,callback):
        owner=identifier(owner);item_id=identifier(item_id)
        if not callable(callback):raise ContractError('subtype handler must be local callable')
        old=self.handlers.get(item_id)
        if old==(owner,callback):return False
        if old is not None:raise ContractError('remove subtype handler before replacing')
        if len(self.handlers)>=64:raise ContractError('too many subtype handlers')
        self.handlers[item_id]=(owner,callback);self.revision+=1;return True
    def remove_handler(self,owner,item_id):
        owner=identifier(owner);item_id=identifier(item_id)
        old=self.handlers.get(item_id)
        if old is None:return False
        if old[0]!=owner:raise ContractError('foreign subtype handler')
        del self.handlers[item_id]
        self.variants=dict((k,v) for k,v in self.variants.items() if v['id']!=item_id)
        self.revision+=1;return True
    def variant(self,owner,raw):
        fields(raw,('id','aux','name','mod_name','stack','subtype'),('id','stack'))
        base=item(dict((k,v) for k,v in raw.items() if k not in ('stack','subtype')),metadata=True)
        stack=copy.deepcopy(raw['stack']);safe_data(stack)
        if not isinstance(stack,dict) or len(encoded(stack))>16384:raise ContractError('invalid stack')
        name=stack.get('newItemName',stack.get('itemName'));aux=stack.get('newAuxValue',stack.get('auxValue',0))
        if identifier(name)!=base['id'] or integer(aux,0,32767)!=base['aux']:raise ContractError('stack identity mismatch')
        integer(stack.get('count'),1,64)
        handler=self.handlers.get(base['id'])
        if handler is None or handler[0]!=owner:raise ContractError('register own subtype handler first')
        try:uid=text(handler[1](copy.deepcopy(dict(base,stack=stack))),160)
        except Exception:raise ContractError('subtype handler failed')
        if not uid:raise ContractError('empty subtype UID')
        if 'subtype' in raw and raw['subtype']!=owner+'/'+uid:raise ContractError('subtype UID differs from stack')
        result=dict(base,subtype=owner+'/'+uid,stack=stack,_display_owner=owner)
        for k in ('enchantData','modEnchantData','userData'):
            if k in stack:result[k]=copy.deepcopy(stack[k])
        return result
    def apply(self,name,owner,values=None):
        owner=identifier(owner)
        stage=Catalog();stage._merge_validated([(self.catalog,k) for k in self.catalog._providers])
        variants=dict(self.variants)
        if name in ('add_display_items','replace_display_items'):
            plain=[];profiles=[];seen=set()
            for raw in sequence(values,MAX_LOCAL_ITEMS):
                if isinstance(raw,dict) and 'stack' in raw:
                    row=self.variant(owner,raw);key=(owner,row['id'],row['aux'],row['subtype'])
                    if key in seen:raise ContractError('duplicate subtype UID')
                    seen.add(key);profiles.append((key,row))
                else:plain.append(raw)
            if name=='replace_display_items':variants=dict((k,v) for k,v in variants.items() if k[0]!=owner)
            variants.update(profiles);getattr(stage,name)(owner,plain)
        elif name=='remove_display_items':
            patterns=rows(values,False);hidden=set((r['id'],r['aux']) for r in patterns)
            variants=dict((k,v) for k,v in variants.items() if k[0]!=owner or not masked(v,hidden))
            stage.remove_display_items(owner,values)
        elif name=='clear_display_rules':
            variants=dict((k,v) for k,v in variants.items() if k[0]!=owner);stage.clear_display_rules(owner)
        else:getattr(stage,name)(owner,values)
        validate_private(stage)
        if len(variants)>MAX_LOCAL_ITEMS or len(encoded(list(variants.values())))+stage._snapshot_bytes>MAX_PRIVATE_BYTES:raise ContractError('local variants too large')
        changed=stage.export_snapshot()!=self.catalog.export_snapshot() or variants!=self.variants
        if not changed:return False
        self.catalog._merge_validated([(stage,k) for k in stage._providers]);self.variants=variants;self.revision+=1;return True
    def describe(self,owner):
        result=self.catalog.get_display_rules(owner)
        result['items']+=copy.deepcopy([dict((name,v[name]) for name in ('id','aux','name','mod_name','stack','subtype')) for k,v in self.variants.items() if k[0]==owner])
        return result
    def providers(self):
        result={}
        for prefix,catalog in [('local',self.catalog),('player',self.server_catalog)]:
            for owner,p in catalog._providers.items():result[prefix+'/'+owner]=p
        for row in self.variants.values():
            owner=row['_display_owner'];key='variants/'+owner
            if key not in result:result[key]={'owner':owner,'types':[],'recipes':[],'items':[],'display':{'items':[],'hidden':[]}}
            result[key]['display']['items'].append(dict((k,row[k]) for k in ('id','aux','name','mod_name')))
        return result
    def items(self):
        result={}
        for catalog in (self.server_catalog,self.catalog):
            for row in catalog._items:result[(row['id'],row['aux'])]=row
        return list(result.values())+[self.variants[k] for k in sorted(self.variants)]
    def recipe_visible(self,row):
        return all(row['id'] not in c._recipe_masks[0] and row['type'] not in c._recipe_masks[1] for c in (self.catalog,self.server_catalog))
    def clear(self):
        self.catalog=Catalog();self.server_catalog=PrivateCatalog();self.variants.clear();self.handlers.clear();self.revision+=1
