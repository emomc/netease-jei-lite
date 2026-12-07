# -*- coding: utf-8 -*-
"""Bounded read-only foreground lookups, independent of the bulk snapshot."""
import time
from collections import OrderedDict,deque
from RecipeViewer.catalog import Catalog,ContractError,encoded,fields,identifier,integer,sequence,MAX_RECIPES
from RecipeViewer.vanilla import OWNER,TYPES,VanillaProvider

MAX_ROWS=64
MAX_PARTS=64
MAX_BYTES=8192

class LookupQueue(object):
    def __init__(self):self.jobs=OrderedDict();self.outbox=deque()

    def add(self,player,request,key):
        if player not in self.jobs and len(self.jobs)>=16:return False
        self.jobs[player]={'request':request,'key':key,'worker':None}
        return True

    def advance(self,component,send,players,publish=None,source=None):
        active=set(players)
        self.jobs=OrderedDict((p,j) for p,j in self.jobs.items() if p in active)
        if self.outbox:
            for unused in range(2):
                if not self.outbox:break
                player,packet=self.outbox.popleft()
                if player in active:send(player,'rv_recipe_probe_result',packet)
            return
        if not self.jobs:return
        player=next(iter(self.jobs));job=self.jobs[player];name,aux,direction=job['key']
        worker=job['worker']
        if worker is None:
            known={};remaining=[]
            for tag in sorted(TYPES):
                cached=source._query_cache.get((tag,name,aux,direction)) if source is not None else None
                if cached and cached['complete'] and not cached['failed'] and time.time()-cached.get('time',0)<60 and all(rid in source.rows for rid in cached['ids']):
                    for rid in cached['ids']:
                        if rid in source.rows:known[rid]=source.rows[rid]
                else:remaining.append((tag,name,aux))
            # The engine's query target is authoritative even when its returned
            # output uses another ID/aux. Serve known rows without rescanning.
            worker=VanillaProvider(Catalog(),component,[] if known else remaining,progressive=False)
            if known:worker.rows.update(known);job['incomplete']=bool(remaining)
            worker._job_directions=dict((i,direction) for i in range(len(worker.jobs)))
            job['worker']=worker
        worker.step(2)
        if not worker.done:return
        rows=[worker.rows[k] for k in sorted(worker.rows)];partial=bool(job.get('incomplete') or worker.query_errors or worker.parse_rejected or len(rows)>MAX_ROWS)
        accepted=[]
        for row in rows[:MAX_ROWS]:
            if len(encoded(row))>MAX_BYTES-1024:partial=True
            else:accepted.append(row)
        published=not accepted or publish is None or publish(accepted) is not False
        if not published:partial=True
        if source is not None and worker.jobs and published:
            # Cache only rows actually admitted to the authoritative catalog;
            # truncated/rejected rows must not become a false completed result.
            if publish is None:
                for row in accepted:
                    if row['id'] in source.rows or len(source.rows)<MAX_RECIPES:source.rows[row['id']]=row
            for key,cached in worker._query_cache.items():
                if all(rid in source.rows for rid in cached['ids']):source._query_cache[key]=cached
        state=('partial' if partial else 'ready') if accepted else ('error' if partial else 'empty')
        header={'request':job['request'],'item':name,'aux':aux,'direction':direction,'state':state}
        chunks=[];chunk=[]
        for row in accepted:
            packet=dict(header,index=MAX_PARTS,total=MAX_PARTS,recipes=chunk+[row])
            if chunk and (len(chunk)>=8 or len(encoded(packet))>MAX_BYTES):chunks.append(chunk);chunk=[]
            chunk.append(row)
        if chunk or not chunks:chunks.append(chunk)
        for index,values in enumerate(chunks):
            self.outbox.append((player,dict(header,index=index,total=len(chunks),recipes=values)))
        del self.jobs[player]

class LookupResults(object):
    def __init__(self,clock=time.time):
        self.clock=clock;self.pending={};self.rows=OrderedDict();self.states={}

    def state(self,key):
        value=self.states.get(key)
        return value['state'] if value and self.clock()-value['time']<(60 if value['state']=='ready' else 10) else None

    def get(self,key,default=None):
        return self.rows.get(key,default) if self.state(key) is not None else default

    def begin(self,request,key):
        request=integer(request,1,2147483647)
        for old,p in list(self.pending.items()):
            if p['key']==key:del self.pending[old]
        if len(self.pending)>=16:del self.pending[min(self.pending)]
        now=self.clock()
        self.pending[request]={'key':key,'parts':{},'meta':None,'deadline':now+5,'started':now}

    def expire(self):
        result=[]
        for request,p in list(self.pending.items()):
            if self.clock()>p['deadline']:
                result.append({'request':request,'key':p['key'],'state':'timeout','rows':[]});del self.pending[request]
        return result

    def feed(self,args):
        fields(args,('request','item','aux','direction','state','index','total','recipes'),('request','item','aux','direction','state','index','total','recipes'))
        request=integer(args['request'],1,2147483647);pending=self.pending.get(request)
        if pending is None or self.clock()>pending['deadline']:return None
        key=(identifier(args['item']),integer(args['aux'],0,32767),args['direction'])
        if key!=pending['key']:raise ContractError('lookup identity mismatch')
        total=integer(args['total'],1,MAX_PARTS);index=integer(args['index'],0,total-1);state=args['state']
        if state not in ('ready','empty','partial','error'):raise ContractError('invalid lookup state')
        if len(encoded(args))>MAX_BYTES:raise ContractError('lookup packet exceeds limit')
        meta=(total,state)
        if pending['meta'] is not None and pending['meta']!=meta:raise ContractError('lookup metadata changed')
        stage=Catalog();types=set(d['id'] for d in TYPES.values())
        rows=[stage._recipe(OWNER,r,types) for r in sequence(args['recipes'],8)]
        previous=pending['parts'].get(index)
        if previous is not None and previous!=rows:raise ContractError('conflicting lookup duplicate')
        if state in ('empty','error') and (total!=1 or rows):raise ContractError('invalid empty lookup')
        pending['meta']=meta;pending['parts'][index]=rows
        if sum(len(r) for r in pending['parts'].values())>MAX_ROWS:raise ContractError('lookup result exceeds limit')
        if len(pending['parts'])!=total:return None
        result=[r for i in range(total) for r in pending['parts'][i]]
        if len(set(r['id'] for r in result))!=len(result):raise ContractError('duplicate lookup recipe')
        if state=='ready' and not result:raise ContractError('ready lookup has no recipes')
        del self.pending[request]
        if state!='error':
            self.rows.pop(key,None);self.rows[key]=result;self.states[key]={'state':state,'time':self.clock()}
            while len(self.rows)>32:
                old,unused=self.rows.popitem(last=False);self.states.pop(old,None)
        return {'request':request,'key':key,'state':state,'rows':result,'elapsed_ms':round((self.clock()-pending['started'])*1000,2)}
