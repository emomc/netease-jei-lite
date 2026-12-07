# -*- coding: utf-8 -*-
"""Trusted local read-only state adapters; no callbacks cross the catalog wire."""
import copy
from RecipeViewer.catalog import identifier,item,sequence,text

class QueryHandlers(object):
    def __init__(self):self.handlers={};self.serial=0
    def register(self,owner,callback):
        owner=identifier(owner)
        if not callable(callback):raise ValueError('query callback must be callable')
        if owner not in self.handlers and len(self.handlers)>=32:raise ValueError('too many query adapters')
        if self.handlers.get(owner)==callback:return False
        self.handlers[owner]=callback;self.invalidate();return True
    def remove(self,owner):
        owner=identifier(owner)
        if owner not in self.handlers:return False
        del self.handlers[owner];self.invalidate();return True
    def invalidate(self,owner=None):
        if owner is not None and identifier(owner) not in self.handlers:return False
        self.serial+=1;return True
    def find(self,catalog,value,mode):
        if mode not in ('recipes','uses'):raise ValueError('unknown query mode')
        target=item({'id':value['id'],'aux':value.get('aux',0)},wildcard=True)
        if value.get('subtype'):
            target['subtype']=text(value['subtype'],322)
            if 'stack' in value:target['stack']=copy.deepcopy(value['stack'])
        rows=[];seen=set(catalog._recipes)
        for owner,callback in sorted(self.handlers.items()):
            provider=catalog._providers.get(owner)
            if provider is None:continue
            try:
                types=set(t['id'] for t in provider['types'])
                candidates=[catalog._recipe(owner,r,types) for r in sequence(callback(copy.deepcopy(target),mode),32)]
                for row in candidates:
                    values=row['outputs'] if mode=='recipes' else [v for s in row['inputs'] for v in s['items']]
                    if row['id'] in seen or not any(v['id']==target['id'] and (v['aux']=='*' or target['aux']=='*' or v['aux']==target['aux']) for v in values):continue
                    row.setdefault('title',catalog.recipe_type(row['type'])['title'])
                    row['dynamic']=True;rows.append(row);seen.add(row['id'])
            except Exception:continue  # Optional adapter cannot interrupt query navigation.
        return copy.deepcopy(rows)
