# -*- coding: utf-8 -*-
"""Small independent transport records; stage privately until an end record validates."""
import json,time
from RecipeViewer.catalog import ContractError,MAX_SNAPSHOT_BYTES,MAX_PROVIDERS,MAX_RECIPES,MAX_ITEMS,integer,text,sequence,fields,encoded
from RecipeViewer.hashing import checksum_steps

PART_SIZE=8192
MAX_PACKETS=32768

def records(providers):
    yield encoded({'kind':'begin','providers':len(providers)})
    totals={'providers':len(providers),'recipes':0,'items':0,'types':0}
    extended=any('display' in p for p in providers)
    display_fields=set(k for p in providers for k in p.get('display',{}))
    if extended:totals.update(dict(('display_'+k,0) for k in display_fields))
    for p in providers:
        header=dict(kind='provider',owner=p['owner'],version=p['version'],title=p['title'],revision=p['revision'])
        if 'display' in p:header['display']=True;header['display_fields']=sorted(p['display'])
        yield encoded(header)
        kinds=('types','recipes','items')+tuple('display_'+k for k in sorted(p.get('display',{})))
        for kind in kinds:
            values=p['display'][kind[8:]] if kind.startswith('display_') else p[kind]
            totals[kind]+=len(values);chunk=[];size=0
            prefix='{"kind":'+encoded(kind)+',"owner":'+encoded(p['owner'])+',"rows":['
            for row in values:
                value=encoded(row)
                if chunk and (len(chunk)>=8 or size+len(value)>4096):
                    yield prefix+','.join(chunk)+']}'
                    chunk=[];size=0
                chunk.append(value);size+=len(value)+1
            if chunk:yield prefix+','.join(chunk)+']}'
    yield encoded(dict(totals,kind='end'))

def packets(providers,serial,request,known_serial=-1):
    index=0
    source=(encoded({'kind':'unchanged'}),) if known_serial==serial else records(providers)
    for record_id,data in enumerate(source):
        if len(data)>MAX_SNAPSHOT_BYTES:raise ContractError('stream record exceeds limit')
        parts=max(1,(len(data)+PART_SIZE-1)//PART_SIZE)
        for part in range(parts):
            chunk=data[part*PART_SIZE:(part+1)*PART_SIZE]
            for digest in checksum_steps(chunk.encode('ascii'),'adler32'):pass
            yield {'stream':1,'request':request,'serial':serial,'index':index,'record':record_id,
                'part':part,'parts':parts,'data':chunk,'digest':digest}
            index+=1

class Assembler(object):
    def __init__(self,serial,previous_serial):
        self.serial=serial;self.previous_serial=previous_serial;self.pending={};self.seen={};self.next_index=0
        self.record=0;self.record_parts=[];self.expected_parts=None;self.snapshot={'api':1,'providers':[]};self.providers={}
        self.expected_providers=None;self.counts={'providers':0,'recipes':0,'items':0,'types':0};self.done=False;self.unchanged=False
        self.bytes=0;self.started=time.time();self.stats={'stream':True,'bytes':0,'ticks':0,'max_step_ms':0}

    def feed(self,args):
        if self.done:return
        index=integer(args.get('index'),0,MAX_PACKETS-1);record=integer(args.get('record'),0,MAX_PACKETS-1)
        parts=integer(args.get('parts'),1,(MAX_SNAPSHOT_BYTES+PART_SIZE-1)//PART_SIZE);part=integer(args.get('part'),0,parts-1)
        data=text(args.get('data'),PART_SIZE);data.encode('ascii');digest=text(args.get('digest'),8)
        if not data or len(digest)!=8 or any(c not in '0123456789abcdef' for c in digest):raise ContractError('invalid stream packet')
        signature=(record,part,parts,digest,len(data))
        if index in self.seen:
            if self.seen[index]!=signature or (index in self.pending and self.pending[index][3]!=data):raise ContractError('conflicting stream duplicate')
            return
        self.bytes+=len(data)
        if self.bytes>MAX_SNAPSHOT_BYTES*2:raise ContractError('stream exceeds buffer limit')
        self.seen[index]=signature;self.pending[index]=(record,part,parts,data,digest);self.stats['bytes']=self.bytes

    def advance(self):
        started=time.time()
        for unused in range(16):
            if self.next_index not in self.pending or self.done:break
            record,part,parts,data,digest=self.pending.pop(self.next_index)
            for actual in checksum_steps(data.encode('ascii'),'adler32'):pass
            if actual!=digest:raise ContractError('stream checksum mismatch')
            if record!=self.record or part!=len(self.record_parts) or (self.expected_parts is not None and parts!=self.expected_parts):raise ContractError('stream record order mismatch')
            self.expected_parts=parts;self.record_parts.append(data);self.next_index+=1
            if len(self.record_parts)==parts:
                value=json.loads(''.join(self.record_parts));self.record_parts=[];self.expected_parts=None;self.record+=1
                self._record(value)
            if time.time()-started>=.002:break
        self.stats['ticks']+=1;self.stats['max_step_ms']=max(self.stats['max_step_ms'],round((time.time()-started)*1000,2))
        self.stats['elapsed_ms']=round((time.time()-self.started)*1000,2)
        return self.snapshot if self.done else None

    def _record(self,value):
        if not isinstance(value,dict):raise ContractError('invalid stream record')
        kind=value.get('kind')
        if kind=='unchanged':
            fields(value,('kind',),('kind',))
            if self.record!=1 or self.previous_serial!=self.serial:raise ContractError('unknown unchanged version')
            self.done=True;self.unchanged=True;return
        if kind=='begin':
            fields(value,('kind','providers'),('kind','providers'))
            if self.record!=1:raise ContractError('duplicate stream begin')
            self.expected_providers=integer(value['providers'],0,MAX_PROVIDERS);return
        if self.expected_providers is None:raise ContractError('missing stream begin')
        if kind=='provider':
            fields(value,('kind','owner','version','title','revision','display','display_fields'),('kind','owner','version','title','revision'))
            from RecipeViewer.catalog import identifier
            owner=identifier(value['owner'])
            if owner in self.providers or len(self.providers)>=self.expected_providers:raise ContractError('duplicate/excess provider')
            p=dict(value);p.pop('kind');p.update(types=[],recipes=[],items=[]);self.providers[owner]=p;self.snapshot['providers'].append(p);self.counts['providers']+=1
            if 'display' in p:
                if p['display'] is not True:raise ContractError('invalid display stream marker')
                from RecipeViewer.display import RULE_FIELDS
                names=sequence(p.pop('display_fields',['items','hidden']),4,2)
                if len(set(names))!=len(names) or set(names)-set(RULE_FIELDS) or not {'items','hidden'}<=set(names):raise ContractError('invalid display stream fields')
                p['display']=dict((k,[]) for k in names)
                for k in names:self.counts.setdefault('display_'+k,0)
            elif 'display_fields' in p:raise ContractError('display fields without marker')
        elif kind in ('types','recipes','items','display_items','display_hidden','display_recipes','display_types'):
            fields(value,('kind','owner','rows'),('kind','owner','rows'))
            owner=text(value['owner'],160)
            if owner not in self.providers:raise ContractError('unknown streamed provider')
            if kind.startswith('display_'):
                if kind[8:] not in self.providers[owner].get('display',{}):raise ContractError('missing display stream field')
                target=self.providers[owner]['display'][kind[8:]];maximum=MAX_ITEMS
            else:
                target=self.providers[owner][kind];maximum={'types':64,'recipes':MAX_RECIPES,'items':MAX_ITEMS}[kind]
            rows=sequence(value['rows'],8);target.extend(rows);self.counts[kind]+=len(rows)
            if len(target)>maximum:raise ContractError('stream provider capacity')
            if self.counts['recipes']>MAX_RECIPES:raise ContractError('stream recipe capacity')
        elif kind=='end':
            keys=tuple(self.counts)+('kind',)
            fields(value,keys,keys)
            if any(integer(value[k],0,MAX_ITEMS*MAX_PROVIDERS)!=v for k,v in self.counts.items()) or self.counts['providers']!=self.expected_providers:raise ContractError('incomplete stream')
            self.done=True
        else:raise ContractError('unknown stream record')
