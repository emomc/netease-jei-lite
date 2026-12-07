# -*- coding: utf-8 -*-
"""Bounded server-owned catalog publication; requests cannot write gameplay."""
import json
import time
from RecipeViewer.catalog import ContractError, MAX_SNAPSHOT_BYTES, encoded, integer, text
from RecipeViewer.hashing import sha256_hex, checksum_steps

PART_SIZE = 8192
MAX_PARTS = (MAX_SNAPSHOT_BYTES + PART_SIZE - 1) // PART_SIZE

class Publisher(object):
    def __init__(self, catalog, send, players, clock=time.time, cooperative=False, compact=False, streaming=False):
        self.catalog, self.send, self.players, self.clock = catalog, send, players, clock
        self.last = {}
        self.outboxes = {}; self._round_robin = 0
        self._serial = -1; self._data = ''; self._digest = ''
        self.cooperative=cooperative;self._prepare=None;self._waiting={}
        self.work_stats={};self._started=0;self.compact=compact
        self._checksum='sha256'
        self.streaming=streaming

    def _prepare_snapshot(self, snapshot, serial):
        if self.compact:
            from RecipeViewer.wire import pack_steps
            for packed in pack_steps(snapshot):yield None
            snapshot=packed
        pieces=[]
        encoder=json.JSONEncoder(ensure_ascii=True,sort_keys=True,separators=(',', ':'))
        for i,piece in enumerate(encoder.iterencode(snapshot)):
            pieces.append(piece)
            if i%128==127:yield None
        data=''.join(pieces)
        self.work_stats['wire_bytes']=len(data);self.work_stats['compact']=self.compact
        self._checksum='adler32' if self.compact else 'sha256'
        for digest in checksum_steps(data.encode('ascii'),self._checksum):
            yield None
        self._data=data;self._digest=digest;self._serial=serial

    def _queue(self,player,request):
        total=max(1,(len(self._data)+PART_SIZE-1)//PART_SIZE)
        self.outboxes[player]=[{'request':request,'serial':self._serial,
            'index':i,'total':total,'length':len(self._data),'digest':self._digest,
            'checksum':self._checksum,
            'data':self._data[i*PART_SIZE:(i+1)*PART_SIZE]} for i in range(total)]

    def request(self, args):
        if not isinstance(args, dict):
            return False
        try:
            request = integer(args.get('request'), 1, 2147483647)
        except ContractError:
            return False
        active = set(self.players())
        self.last = {p: t for p, t in self.last.items() if p in active}
        player = args.get('__id__')
        if not isinstance(player, (str, type(u''))) or player not in active:
            return False
        now = self.clock()
        if now - self.last.get(player, -100) < 2:
            return False
        self.last[player] = now
        if self.streaming:
            from RecipeViewer.streaming import packets
            known=args.get('known_serial',-1)
            try:known=integer(known,-1,2147483647)
            except ContractError:return False
            if not self.outboxes:self._started=time.time();self.work_stats={'stream':True,'ticks':0,'max_step_ms':0,'wire_bytes':0}
            self.outboxes[player]=packets([self.catalog._providers[k] for k in sorted(self.catalog._providers)],self.catalog.serial,request,known)
            self.advance(1);return True
        if self.cooperative and (self._prepare is not None or
                (self._serial!=self.catalog.serial and self.catalog._snapshot_bytes>4096)):
            self._waiting[player]=request;self.outboxes[player]=[]
            if self._prepare is None:
                # Committed provider objects are immutable; no full deep copy here.
                snapshot={'api':1,'providers':[self.catalog._providers[k] for k in sorted(self.catalog._providers)]}
                self._prepare=self._prepare_snapshot(snapshot,self.catalog.serial)
                self._started=time.time();self.work_stats={'ticks':0,'max_step_ms':0}
            return True
        if self._serial != self.catalog.serial:
            self._data = encoded(self.catalog.export_snapshot())
            self._digest = sha256_hex(self._data.encode('ascii'))
            self._checksum='sha256'
            self._serial = self.catalog.serial
        total = max(1, (len(self._data) + PART_SIZE - 1) // PART_SIZE)
        packets = []
        for index in range(total):
            packets.append({'request': request, 'serial': self._serial,
                      'index': index, 'total': total, 'length': len(self._data),
                      'digest': self._digest, 'data': self._data[index * PART_SIZE:(index + 1) * PART_SIZE]})
            packets[-1]['checksum']=self._checksum
        self.outboxes[player] = packets  # New request supersedes its old unfinished session.
        self.advance(4)
        return True

    def advance(self, budget=8):
        integer(budget, 1, 16)
        active = set(self.players())
        self.outboxes = {p: rows for p, rows in self.outboxes.items() if p in active}
        if self.streaming:
            started=time.time();sent=0
            for unused in range(budget):
                if not self.outboxes:break
                players=sorted(self.outboxes);self._round_robin%=len(players);player=players[self._round_robin]
                try:packet=next(self.outboxes[player])
                except StopIteration:del self.outboxes[player];continue
                self.send(player,'rv_snapshot',packet);sent+=1;self._round_robin+=1
                self.work_stats['wire_bytes']+=len(packet['data'])
                if time.time()-started>=.002:break
            if self.work_stats:
                self.work_stats['ticks']+=1;self.work_stats['max_step_ms']=max(self.work_stats['max_step_ms'],round((time.time()-started)*1000,2))
                self.work_stats['elapsed_ms']=round((time.time()-self._started)*1000,2)
            return sent
        self._waiting={p:r for p,r in self._waiting.items() if p in active}
        if self._prepare is not None:
            if not self._waiting:self._prepare=None;return 0
            started=time.time()
            for unused in range(64):
                try:next(self._prepare)
                except StopIteration:
                    self._prepare=None
                    for player,request in self._waiting.items():self._queue(player,request)
                    self._waiting={};break
                if time.time()-started>=.002:break
            self.work_stats['ticks']+=1
            self.work_stats['max_step_ms']=max(self.work_stats['max_step_ms'],round((time.time()-started)*1000,2))
            self.work_stats['elapsed_ms']=round((time.time()-self._started)*1000,2)
            if self._prepare is not None:return 0
        sent = 0
        while self.outboxes and sent < budget:
            players = sorted(self.outboxes)
            self._round_robin %= len(players)
            player = players[self._round_robin]; rows = self.outboxes[player]
            packet = rows.pop(0)
            self.send(player, 'rv_snapshot', packet); sent += 1
            if not rows:
                del self.outboxes[player]
            self._round_robin += 1
        return sent

class Receiver(object):
    def __init__(self, catalog, clock=time.time, cooperative=False):
        self.catalog, self.clock = catalog, clock
        self.ready = False; self.request = None; self.deadline = 0
        self.meta = None; self.parts = {}; self.serial = -1
        self.cooperative=cooperative;self._finish=None
        self.work_stats={};self._started=0
        self._stream=None
        self.last_error=None

    def start(self, request):
        self.request = integer(request, 1, 2147483647)
        self.deadline = self.clock() + (120 if self.cooperative else 15)
        self.meta = None; self.parts = {}; self.ready = False
        self._finish=None
        self._stream=None
        self.last_error=None
        self.work_stats={};self._started=0

    def _install_stream(self,snapshot,serial):
        for unused in self.catalog.import_snapshot_steps(snapshot,consume=True):yield None
        self.serial=serial;self.ready=True;self._stream=None

    def _finish_snapshot(self,payload,digest,serial,checksum):
        for actual in checksum_steps(payload.encode('ascii'),checksum):yield None
        if actual!=digest:raise ContractError('snapshot digest mismatch')
        snapshot=json.loads(payload);yield None
        if isinstance(snapshot,dict) and 'wire' in snapshot:
            from RecipeViewer.wire import unpack_steps
            for decoded in unpack_steps(snapshot):yield None
            snapshot=decoded
        for unused in self.catalog.import_snapshot_steps(snapshot):yield None
        self.serial=serial;self.ready=True;self.parts={}

    def advance(self):
        if self.request is not None and not self.ready and self.clock()>self.deadline:
            self._finish=None;self._stream=None;self.parts={};self.meta=None
            if not self.last_error:self.last_error='receive timeout'
            return False
        if self._stream is not None and self._finish is None:
            if self.clock()>self.deadline:self._stream=None;self.last_error='receive timeout';return False
            try:
                snapshot=self._stream.advance();self.work_stats=self._stream.stats
                if snapshot is not None:
                    if self._stream.unchanged:
                        self.ready=True;self.serial=self._stream.serial;self._stream=None;return True
                    self._finish=self._install_stream(snapshot,self._stream.serial)
            except (ContractError,UnicodeError,ValueError,TypeError,RuntimeError) as error:
                self._stream=None;self.deadline=0;self.last_error=str(error)[:200]
            return False
        if self._finish is None:return False
        if self.clock()>self.deadline:
            self._finish=None;self._stream=None;self.parts={};self.meta=None;self.last_error='import timeout';return False
        started=time.time()
        try:
            for unused in range(64):
                try:next(self._finish)
                except StopIteration:
                    self._finish=None;break
                if time.time()-started>=.002:break
        except (ContractError,UnicodeError,ValueError,TypeError,RuntimeError) as error:
            self._finish=None;self._stream=None;self.parts={};self.meta=None;self.deadline=0
            self.last_error=str(error)[:200]
        self.work_stats['ticks']+=1
        self.work_stats['max_step_ms']=max(self.work_stats['max_step_ms'],round((time.time()-started)*1000,2))
        self.work_stats['elapsed_ms']=round((time.time()-self._started)*1000,2)
        return self.ready

    def feed(self, args):
        if not isinstance(args, dict) or args.get('request') != self.request or self.request is None:
            return False
        if self.clock() > self.deadline or self.ready or self._finish is not None:
            return False
        try:
            if 'stream' in args:
                integer(args['stream'],1,1);integer(args.get('request'),1,2147483647)
                serial=integer(args.get('serial'),0,2147483647)
                if serial<self.serial:return False
                if self.meta is not None:raise ContractError('mixed transport formats')
                if self._stream is None:
                    from RecipeViewer.streaming import Assembler
                    self._stream=Assembler(serial,self.serial);self._started=time.time()
                if self._stream.serial!=serial:raise ContractError('mixed stream versions')
                self._stream.feed(args)
                return False
            if self._stream is not None:raise ContractError('mixed transport formats')
            integer(args.get('request'), 1, 2147483647)
            serial = integer(args.get('serial'), 0, 2147483647)
            if serial < self.serial:
                return False
            total = integer(args.get('total'), 1, MAX_PARTS)
            index = integer(args.get('index'), 0, total - 1)
            length = integer(args.get('length'), 1, MAX_SNAPSHOT_BYTES)
            if total != (length + PART_SIZE - 1) // PART_SIZE:
                raise ContractError('invalid part count')
            checksum=args.get('checksum','sha256')
            if checksum not in ('sha256','adler32'):raise ContractError('invalid checksum kind')
            digest = text(args.get('digest'), 64)
            if len(digest) != (8 if checksum=='adler32' else 64) or any(c not in '0123456789abcdef' for c in digest):
                raise ContractError('invalid digest')
            data = text(args.get('data'), PART_SIZE)
            data.encode('ascii')
            if len(data) != min(PART_SIZE, length - index * PART_SIZE):
                raise ContractError('invalid part size')
            meta = (serial, total, length, digest,checksum)
            if self.meta is not None and self.meta != meta:
                raise ContractError('mixed snapshots')
            if index in self.parts and self.parts[index] != data:
                raise ContractError('conflicting duplicate part')
            self.meta = meta; self.parts[index] = data
            if len(self.parts) != total:
                return False
            payload = ''.join(self.parts[i] for i in range(total))
            if self.cooperative and length>4096:
                self._finish=self._finish_snapshot(payload,digest,serial,checksum)
                self.deadline=self.clock()+120
                self._started=time.time();self.work_stats={'bytes':length,'ticks':0,'max_step_ms':0}
                return False
            for actual in checksum_steps(payload.encode('ascii'),checksum):pass
            if actual != digest:
                raise ContractError('snapshot digest mismatch')
            snapshot=json.loads(payload)
            if isinstance(snapshot,dict) and 'wire' in snapshot:
                from RecipeViewer.wire import unpack_steps
                for decoded in unpack_steps(snapshot):pass
                snapshot=decoded
            self.catalog.import_snapshot(snapshot)
            self.serial = serial; self.ready = True; self.parts = {}
            return True
        except (ContractError, UnicodeError, ValueError, TypeError,RuntimeError) as error:
            self.parts = {}; self._stream=None;self.meta = None; self.deadline = 0
            self.last_error=str(error)[:200]
            return False
