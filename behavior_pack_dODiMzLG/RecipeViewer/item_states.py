# -*- coding: utf-8 -*-
"""Bounded, authenticated read-only SDK state transport for display identity."""
from collections import deque
import time
from RecipeViewer.catalog import UNICODE, identifier, integer, sequence, text, encoded, INTEGER

MAX_BATCH = 16
MAX_KEYS = 4096


def state_dict(value):
    if value is None:return None
    if not isinstance(value,dict) or len(value)>24:raise ValueError('invalid block states')
    result={}
    for key,entry in value.items():
        key=text(key,64)
        if isinstance(entry,bool):pass
        elif isinstance(entry,INTEGER):integer(entry,-2147483648,2147483647)
        else:entry=text(entry,64)
        result[key]=entry
    if len(encoded(result))>1200:raise ValueError('block states exceed byte limit')
    return result


def stack_key(row):
    if not isinstance(row,dict):raise ValueError('invalid state target')
    return (identifier(row.get('id')),integer(row.get('aux',0),0,32767))


class ClientStates(object):
    def __init__(self):
        self.queue=deque();self.seen=set();self.pending=None;self.request=0;self.last=-100

    def enqueue(self,rows):
        for row in rows:
            try:key=stack_key(row)
            except (ValueError,TypeError):continue
            # Zero needs no subtype proof; server returns its states with each
            # nonzero candidate. Non-block items are rejected by its registry.
            if key[1] and key not in self.seen and len(self.seen)<MAX_KEYS:
                self.seen.add(key);self.queue.append(key)

    def advance(self,send):
        now=time.time()
        if self.pending and now>self.pending['deadline']:self.pending=None
        if self.pending or not self.queue or now-self.last<.25:return
        keys=[self.queue.popleft() for unused in range(min(MAX_BATCH,len(self.queue)))]
        self.request+=1;self.last=now
        self.pending={'request':self.request,'keys':set(keys),'received':set(),'deadline':now+10}
        send('rv_item_states_request',{'request':self.request,'items':[{'id':n,'aux':a} for n,a in keys]})

    def receive(self,args):
        if not isinstance(args,dict) or not self.pending or args.get('request')!=self.pending['request']:return []
        try:
            integer(args.get('request'),1,2147483647)
            if not isinstance(args.get('done'),bool) or len(encoded(args))>8192:return []
            rows=sequence(args.get('rows'),MAX_BATCH);updates=[];seen=set()
            for row in rows:
                key=stack_key(row)
                if key not in self.pending['keys'] or key in seen or key in self.pending['received']:return []
                base=state_dict(row.get('base'));states=state_dict(row.get('states'))
                if (base is None)!=(states is None):return []
                seen.add(key);updates.append((key,base,states))
            if args['done'] and self.pending['received']|seen!=self.pending['keys']:return []
            self.pending['received'].update(seen)
            if args['done']:self.pending=None
            return updates
        except (ValueError,TypeError):return []


class ServerStates(object):
    def __init__(self):
        self.sessions={};self.players=deque();self.last={};self.requests={};self.cache={}
        self.component=None;self.blocks=None
        self._block_pending=None;self._blocks_ready=False

    def add(self,player,request,items,allowed):
        try:
            request=integer(request,1,2147483647);rows=sequence(items,MAX_BATCH,1)
            keys=[stack_key(row) for row in rows]
            if len(set(keys))!=len(keys) or any(not allowed(n,a) for n,a in keys):return
            if player in self.sessions or request<=self.requests.get(player,0) or time.time()-self.last.get(player,-100)<.2:return
            self.requests[player]=request;self.last[player]=time.time()
            self.sessions[player]={'request':request,'keys':deque(keys)};self.players.append(player)
        except (ValueError,TypeError):return

    def _initialize(self,factory,level,deadline):
        if self._blocks_ready:return True
        if self.blocks is None:
            self.blocks=set()
            try:
                comp=factory.CreateBlockInfo(level)
                self._block_pending=iter(sequence(comp.GetLoadBlocks(),16384))
            except (AttributeError,ValueError,RuntimeError,TypeError):
                self.component=None;self._blocks_ready=True;return True
        for unused in range(128):
            if time.time()>=deadline:return False
            try:name=next(self._block_pending)
            except StopIteration:
                self._block_pending=None;self._blocks_ready=True
                try:self.component=factory.CreateBlockState(level)
                except (AttributeError,ValueError,RuntimeError,TypeError):self.component=None
                return True
            try:self.blocks.add(identifier(name))
            except (ValueError,TypeError):continue
        return False

    def _read(self,name,aux):
        key=(name,aux)
        if key not in self.cache:
            try:
                native=name.encode('utf-8') if UNICODE is not str else name
                value=state_dict(self.component.GetBlockStatesFromAuxValue(native,aux))
            except (AttributeError,ValueError,RuntimeError,TypeError):value=None
            if len(self.cache)>=MAX_KEYS:self.cache.pop(next(iter(self.cache)))
            self.cache[key]=value
        return self.cache[key]

    def advance(self,factory,level,send,live):
        if not self.players:return
        deadline=time.time()+.002
        if not self._initialize(factory,level,deadline) or time.time()>=deadline:return
        player=self.players.popleft()
        if player not in live:self.sessions.pop(player,None);return
        session=self.sessions[player];rows=[];bytes_used=2
        for unused in range(4):
            if not session['keys'] or time.time()>=deadline:break
            name,aux=session['keys'][0]
            if name in self.blocks:
                base=self._read(name,0)
                if base is None:states=None
                else:
                    if (name,aux) not in self.cache and time.time()>=deadline:break
                    states=self._read(name,aux)
                    if states is None:base=None
            else:base=states=None
            row={'id':name,'aux':aux,'base':base,'states':states}
            size=len(encoded(row))+1
            if rows and bytes_used+size>7000:break
            rows.append(row);session['keys'].popleft()
            bytes_used+=size
        done=not session['keys']
        if rows:send(player,'rv_item_states_page',{'request':session['request'],'rows':rows,'done':done})
        if done:self.sessions.pop(player,None)
        else:self.players.append(player)

    def remove(self,player):
        self.sessions.pop(player,None);self.last.pop(player,None);self.requests.pop(player,None)
        self.players=deque(p for p in self.players if p!=player)
