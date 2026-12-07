# -*- coding: utf-8 -*-
"""Budgeted gallery snapshots. SDK calls and inventory writes do not exist here."""
import copy
import heapq
import time
from RecipeViewer.gallery_identity import display_stack,resolve_identities_steps
from RecipeViewer.ordering import creation_order_steps,item_order,mod_name,creative_rank
from RecipeViewer.visibility import gallery_visible
from RecipeViewer.display import added,hidden_keys_steps,masked

THRESHOLD=512


def key(row):
    value=(row['id'],row.get('aux',0),tuple(tuple(e) for e in row.get('enchantData',[])))
    return value+(row['subtype'],) if row.get('subtype') else value


class Job(object):
    def __init__(self,iterator,epoch):
        self.iterator=iterator;self.epoch=epoch;self.result=None;self.done=False

    def advance(self,max_steps=64,budget_ms=2):
        start=time.time();used=0
        while not self.done and used<max_steps and (time.time()-start)*1000<budget_ms:
            try:value=next(self.iterator)
            except StopIteration:self.done=True;break
            used+=1
            if value is not None:self.result=value;self.done=True
        return used


def names_steps(rows,aliases,identities,lookup,names,name_serial):
    entries=[]
    for index,row in enumerate(rows):
        source=row['id'].split(':')[0]
        name=row['name'] if row.get('enchantData') or row.get('subtype') else names.get((row['id'],row.get('aux',0)),names.get(row['id'],row['name']))
        words=[row['id'],name]
        if not row.get('enchantData'):
            for alias in aliases.get(identities.get(key(row)),[]):
                alias_key=(alias['id'],alias['aux']);fallback=lookup.get(alias_key,{}).get('name',alias['id'])
                words.extend((alias['id'],names.get(alias_key,names.get(alias['id'],fallback))))
        entries.append((row,' '.join(words).lower(),source,(source+' '+row['mod_name']).lower()))
        if index%32==31:yield None
    yield {'search_entries':entries,'name_serial':name_serial,'queries':{}}


def build_steps(catalog,operations,metadata,visibility,previous,epoch):
    # Catalog provider versions and their row lists are immutable. Published
    # identity metadata is a separate immutable snapshot, never the live map.
    providers=dict(catalog._providers);source=catalog._items;lookup=catalog._item_lookup
    providers.update(visibility.get('_overlay_providers',{}))
    for hidden in hidden_keys_steps(providers):
        if hidden is None:yield None
    vis=dict(visibility);vis['ids']=set(visibility.get('ids',()));vis['registry_order']=dict(visibility.get('registry_order',{}))
    rows=[];seen=set();positions={}
    for index,row in enumerate(source):
        positions[key(row)]=len(rows);rows.append(row);seen.add(key(row))
        if index%32==31:yield None
    for index,row in enumerate(visibility.get('_overlay_items',())):
        k=key(row)
        if k in seen:
            rows[positions[k]]=row
        else:positions[k]=len(rows);rows.append(row);seen.add(k)
        if index%32==31:yield None
    extra=[]
    if operations is not None:
        values=operations.gallery_items_steps() if hasattr(operations,'gallery_items_steps') else iter(operations.items())
        for index,row in enumerate(values):
            if row is None:yield None;continue
            extra.append(row)
            if key(row) not in seen:rows.append(row);seen.add(key(row))
            if index%32==31:yield None
    alias_rows=list(rows)
    for index,k in enumerate(metadata):
        alias_rows.append({'id':k[0],'aux':k[1]})
        if index%32==31:yield None
    semantic_cache=dict(previous.get('semantic_cache',{}));resolved=None
    for value in resolve_identities_steps(alias_rows,metadata,semantic_cache,epoch[3][1]):
        if value is None:yield None
        else:resolved=value
    identities,stats=resolved;aliases={};alias_seen=set()
    for index,row in enumerate(alias_rows):
        if masked(row,hidden):
            if index%32==31:yield None
            continue
        identity=identities.get(key(row));alias_key=(identity,row['id'],row.get('aux',0))
        if alias_key not in alias_seen:
            alias_seen.add(alias_key);aliases.setdefault(identity,[]).append({'id':row['id'],'aux':row.get('aux',0)})
        if index%32==31:yield None
    explicit=set();displayed=set()
    for owner,provider in providers.items():
        if owner.startswith('recipe_viewer:'):continue
        for index,row in enumerate(added(provider)):
            displayed.add((row['id'],row['aux']))
            if index%32==31:yield None
        for index,row in enumerate(list(provider['items'])+list(added(provider))):
            explicit.add((row['id'],row.get('aux',0)))
            if index%32==31:yield None
        count=0
        for recipe in provider['recipes']:
            values=list(recipe['outputs'])
            for slot in recipe['inputs']:values.extend(slot['items'])
            for row in values:
                explicit.add((row['id'],row.get('aux',0)));count+=1
                if count%32==0:yield None
    visible=[];concrete=set()
    for index,row in enumerate(rows):
        if not masked(row,hidden) and (not vis.get('_scope_enabled',True) or gallery_visible(row,vis,metadata,explicit,displayed)):
            visible.append(row)
            if row.get('aux',0)!='*':concrete.add(row['id'])
        if index%32==31:yield None
    positions=[];unique={};preferences={}
    registered=vis['registry_order'] if vis.get('ready') else {}
    for index,row in enumerate(visible):
        if row.get('aux',0)=='*':
            if row['id'] in concrete:continue
            row=dict(row);row['aux']=0
        identity=identities.get(key(row))
        if identity is None:
            canonical=display_stack(row)
            identity=('stack',canonical[0],canonical[1],key(row)[2]) if canonical is not None else key(row)
        canonical=display_stack(row)
        preference=(0 if row['id'] in registered else 1,0 if canonical is None or canonical==(row['id'],row.get('aux',0)) else 1)
        if identity not in unique:positions.append(identity)
        if identity not in unique or preference<preferences[identity]:unique[identity]=row;preferences[identity]=preference
        if index%32==31:yield None
    created=None
    for value in creation_order_steps(providers,extra):
        if value is None:yield None
        else:created=value
    registry=vis['registry_order'] if vis.get('ready') else previous.get('registry_order',{})
    order_keys={};chunks=[];chunk=[]
    for index,identity in enumerate(positions):
        row=unique[identity];rank=created.get(key(row),(3,0,0,0,0))
        rank=creative_rank(row,aliases.get(identity,[]),rank,metadata,vis.get('creative_catalogs',{}))
        order_identity=(key(row),mod_name(row),rank);order=previous.get('order_keys',{}).get(order_identity)
        if order is None:order=item_order(row,created_index=rank)
        order_keys[order_identity]=order;chunk.append((order,index,row))
        if len(chunk)==32:chunk.sort();chunks.append(chunk);chunk=[];yield None
    if chunk:chunk.sort();chunks.append(chunk)
    ordered=[]
    for index,value in enumerate(heapq.merge(*chunks)):
        ordered.append(value[2])
        if index%32==31:yield None
    result={'key':epoch,'rows':ordered,'order_keys':order_keys,'aliases':aliases,
        'registry_order':registry,'identities':identities,'identity_stats':stats,'semantic_cache':semantic_cache,'hidden':hidden}
    names=dict(catalog._display_names);name_serial=catalog.name_serial
    for value in names_steps(ordered,aliases,identities,lookup,names,name_serial):
        if value is None:yield None
        else:result.update(value)
    yield result


def query_steps(entries,tokens,mod):
    plain=[t for t in tokens if not t.startswith('@')];mods=[t[1:] for t in tokens if t.startswith('@')];result=[]
    for index,(row,haystack,source,modtext) in enumerate(entries):
        if (mod is None or mod==source) and all(t in haystack for t in plain) and all(t in modtext for t in mods):result.append(row)
        if index%32==31:yield None
    yield {'rows':result}
