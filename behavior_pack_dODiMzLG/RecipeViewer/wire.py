# -*- coding: utf-8 -*-
"""Bounded lossless shape/string-table encoding for internal catalog transport."""
from RecipeViewer.catalog import TEXT,INTEGER,MAX_SNAPSHOT_BYTES,integer,sequence,text,encoded,ContractError

def pack_steps(snapshot):
    strings=[];indices={};shapes=[];shape_ids={};root=[None];pending=[(snapshot,root,0)];work=0
    def token(value):
        if value not in indices:indices[value]=len(strings);strings.append(value)
        return indices[value]
    while pending:
        value,parent,key=pending.pop()
        if isinstance(value,dict):
            names=tuple(sorted(value));shape=tuple(token(n) for n in names)
            if shape not in shape_ids:shape_ids[shape]=len(shapes);shapes.append(list(shape))
            out=[-1,shape_ids[shape]]+[None]*len(names);parent[key]=out
            pending.extend((value[n],out,i+2) for i,n in enumerate(names))
        elif isinstance(value,(list,tuple)):
            out=[-2]+[None]*len(value);parent[key]=out
            pending.extend((v,out,i+1) for i,v in enumerate(value))
        elif isinstance(value,TEXT):parent[key]=[token(value)]
        else:parent[key]=value
        work+=1
        if work%256==0:yield None
    yield {'wire':1,'strings':strings,'shapes':shapes,'data':root[0]}

def unpack_steps(payload):
    if not isinstance(payload,dict) or set(payload)!=set(('wire','strings','shapes','data')) or isinstance(payload['wire'],bool) or payload['wire']!=1:
        raise ContractError('unsupported compact catalog')
    strings=[text(s,1024) for s in sequence(payload['strings'],65536)]
    lengths=[len(encoded(s)) for s in strings];shapes=[]
    for raw in sequence(payload['shapes'],1024):
        shape=[integer(i,0,len(strings)-1) for i in sequence(raw,64)]
        if len(set(strings[i] for i in shape))!=len(shape):raise ContractError('duplicate compact field')
        shapes.append(shape)
    root=[None];pending=[(payload['data'],root,0,0)];cost=0;work=0
    while pending:
        value,parent,key,depth=pending.pop()
        if depth>16:raise ContractError('compact catalog nesting exceeds limit')
        if isinstance(value,list):
            if len(value)==1 and value[0]!=-2:
                i=integer(value[0],0,len(strings)-1);cost+=lengths[i];parent[key]=strings[i]
            elif value and value[0]==-2:
                cost+=2+max(0,len(value)-2);out=[None]*(len(value)-1);parent[key]=out
                pending.extend((v,out,i,depth+1) for i,v in enumerate(value[1:]))
            elif len(value)>=2 and value[0]==-1:
                shape=shapes[integer(value[1],0,len(shapes)-1)]
                if len(value)!=len(shape)+2:raise ContractError('compact shape mismatch')
                out={};parent[key]=out;cost+=2+max(0,len(shape)-1)
                for i,index in enumerate(shape):
                    name=strings[index];cost+=lengths[index]+1;pending.append((value[i+2],out,name,depth+1))
            else:raise ContractError('invalid compact node')
        elif value is None or isinstance(value,INTEGER+(float,bool)):
            cost+=len(encoded(value));parent[key]=value
        else:raise ContractError('invalid compact value')
        if cost>MAX_SNAPSHOT_BYTES:raise ContractError('expanded catalog exceeds size limit')
        work+=1
        if work%256==0:yield None
    yield root[0]
