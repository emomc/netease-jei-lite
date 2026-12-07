# -*- coding: utf-8 -*-
"""Data-only adaptation of JEI registration and reverse-query semantics.

Upstream references and MIT notice: ../../reference/jei, ../../NOTICE.md.
All caller-owned and returned data are detached. Updates validate before commit.
"""
import copy
import json
import math
import re
from itertools import islice

try:
    TEXT = basestring
    INTEGER = (int, long)
    UNICODE = unicode
except NameError:
    TEXT = str
    INTEGER = (int,)
    UNICODE = str

API_VERSION = (1, 7)
MAX_PROVIDERS = 32
MAX_RECIPES = 8192
MAX_ITEMS = 16384
MAX_SNAPSHOT_BYTES = 8388608
ID = re.compile(r'^[a-z0-9_.-]+:[a-z0-9_./-]+$')
ROLES = ('ingredient', 'tool', 'container', 'catalyst')

class ContractError(ValueError):
    pass

def text(value, maximum=256):
    if not isinstance(value, TEXT):
        raise ContractError('expected text')
    if not isinstance(value, UNICODE):
        try:
            value = value.decode('utf-8')
        except UnicodeError:
            raise ContractError('invalid UTF-8')
    if len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ContractError('text exceeds limit or contains controls')
    return value

def identifier(value):
    value = text(value, 160)
    if not ID.match(value) and value not in ('minecraft:muttonRaw','minecraft:muttonCooked'):
        raise ContractError('expected namespaced ID')
    return value

def integer(value, low=0, high=1000000):
    if isinstance(value, bool) or not isinstance(value, INTEGER) or not low <= value <= high:
        raise ContractError('integer outside allowed range')
    return value

def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, INTEGER + (float,)):
        raise ContractError('expected finite number')
    if not low <= value <= high or math.isnan(value) or math.isinf(value):
        raise ContractError('number outside allowed range')
    return value

def fields(row, allowed, required=()):
    if not isinstance(row, dict) or set(row) - set(allowed) or set(required) - set(row):
        raise ContractError('missing or unsupported fields')

def sequence(value, maximum, minimum=0):
    if not isinstance(value, (list, tuple)) or not minimum <= len(value) <= maximum:
        raise ContractError('list outside allowed size')
    return value

def item(row, wildcard=False, output=False, metadata=False):
    allowed = ['id', 'aux']
    if output:
        allowed += ['count', 'probability']
    if metadata:
        allowed += ['name', 'mod_name']
    fields(row, allowed, ['id'])
    result = {'id': identifier(row['id'])}
    aux = row.get('aux', 0)
    result['aux'] = aux if wildcard and aux == '*' else integer(aux, 0, 32767)
    if output:
        result['count'] = integer(row.get('count', 1), 1)
        result['probability'] = number(row.get('probability', 1), 0, 1)
    if metadata:
        result['name'] = text(row.get('name', result['id']))
        result['mod_name'] = text(row.get('mod_name', result['id'].split(':')[0]))
    return result

def owned(value, owner):
    value = identifier(value)
    if not value.startswith(owner + '/'):
        raise ContractError('ID must be under provider ID plus slash')
    return value

def encoded(snapshot):
    return json.dumps(snapshot, ensure_ascii=True, sort_keys=True, separators=(',', ':'))

class Catalog(object):
    def __init__(self):
        self._providers = {}
        self._recipes = {}
        self._by_type={}
        self._items = []
        self._item_lookup={}
        self._inputs = {}
        self._outputs = {}
        self._display_names = {}
        self.serial = 0; self.name_serial = 0
        self._provider_sizes = {};self._snapshot_bytes=len(encoded({'api':1,'providers':[]}))
        self._recipe_versions={};self._recipe_items={}
        self._recipe_masks=(set(),set(),set())

    def get_api_version(self):
        return API_VERSION

    def add_display_items(self, owner, items):
        from RecipeViewer.display import update
        return update(self, owner, 'add', items)

    def replace_display_items(self, owner, items):
        from RecipeViewer.display import update
        return update(self, owner, 'replace', items)

    def remove_display_items(self, owner, items):
        from RecipeViewer.display import update
        return update(self, owner, 'remove', items)

    def hide_display_items(self, owner, items):
        from RecipeViewer.display import update
        return update(self, owner, 'hide', items)

    def show_display_items(self, owner, items):
        from RecipeViewer.display import update
        return update(self, owner, 'show', items)

    def clear_display_rules(self, owner):
        from RecipeViewer.display import update
        return update(self, owner, 'clear')

    def get_display_rules(self, owner):
        from RecipeViewer.display import describe
        return describe(self, owner)

    def hide_recipes(self,owner,recipes):
        from RecipeViewer.display import update
        return update(self,owner,'hide_recipes',recipes)

    def show_recipes(self,owner,recipes):
        from RecipeViewer.display import update
        return update(self,owner,'show_recipes',recipes)

    def hide_recipe_types(self,owner,types):
        from RecipeViewer.display import update
        return update(self,owner,'hide_types',types)

    def show_recipe_types(self,owner,types):
        from RecipeViewer.display import update
        return update(self,owner,'show_types',types)

    def is_recipe_visible(self,recipe):
        from RecipeViewer.display import visible_recipe
        return visible_recipe(recipe,self._recipe_masks)

    def register_provider(self, owner, version, api_major=1, title=None):
        owner = identifier(owner)
        if integer(api_major, 1, 99) != API_VERSION[0]:
            raise ContractError('unsupported API major version')
        version = text(version, 64)
        if not version:
            raise ContractError('provider version must not be empty')
        title = text(title if title is not None else owner)
        existing = self._providers.get(owner)
        if existing:
            if (existing['version'], existing['title']) != (version, title):
                raise ContractError('remove provider before changing identity')
            return False
        if len(self._providers) >= MAX_PROVIDERS:
            raise ContractError('too many providers')
        candidate = dict(self._providers)
        candidate[owner] = {'owner': owner, 'version': version, 'title': title,
                            'types': [], 'revision': -1, 'recipes': [], 'items': []}
        self._commit(candidate)
        return True

    def _normalize_type(self, owner, definition):
        fields(definition, ('id', 'title', 'icon', 'description', 'layout', 'transfer'), ('id', 'title'))
        normalized = {'id': owned(definition['id'], owner), 'title': text(definition['title']),
                      'description': text(definition.get('description', ''))}
        if 'icon' in definition:
            normalized['icon'] = item(definition['icon'])
        if 'layout' in definition:
            from RecipeViewer.layouts import validate_layout
            normalized['layout'] = validate_layout(definition['layout'])
        if 'transfer' in definition:
            from RecipeViewer.transfer_api import validate_transfer
            normalized['transfer'] = validate_transfer(definition['transfer'])
        return normalized

    def register_recipe_type(self, owner, definition):
        provider = self._provider(owner)
        normalized = self._normalize_type(owner, definition)
        for current in provider['types']:
            if current['id'] == normalized['id']:
                if current != normalized:
                    raise ContractError('conflicting recipe type')
                return False
        if len(provider['types']) >= 64:
            raise ContractError('too many recipe types')
        candidate = dict(self._providers)
        candidate[owner] = dict(provider)
        candidate[owner]['types'] = provider['types'] + [normalized]
        self._commit(candidate)
        return True

    def replace_recipe_type(self, owner, definition):
        """Atomically upgrade type presentation, retaining the committed recipes."""
        provider = self._provider(owner)
        normalized = self._normalize_type(owner, definition)
        current = next((t for t in provider['types'] if t['id'] == normalized['id']), None)
        if current is None:
            return self.register_recipe_type(owner, definition)
        if current == normalized:
            return False
        candidate = dict(self._providers)
        candidate[owner] = dict(provider)
        candidate[owner]['types'] = [normalized if t['id'] == normalized['id'] else t for t in provider['types']]
        self._commit(candidate)
        return True

    def remove_recipe_type(self,owner,type_id,cascade=False):
        provider=self._provider(owner);type_id=owned(type_id,owner)
        if not isinstance(cascade,bool):raise ContractError('cascade must be bool')
        if not any(t['id']==type_id for t in provider['types']):return False
        dependent=[r for r in provider['recipes'] if r['type']==type_id]
        if dependent and not cascade:raise ContractError('recipe type still has recipes')
        p=dict(provider);p['types']=[t for t in p['types'] if t['id']!=type_id]
        if dependent:p['recipes']=[r for r in p['recipes'] if r['type']!=type_id]
        candidate=dict(self._providers);candidate[owner]=p;self._commit(candidate);return True

    def _provider(self, owner):
        owner = identifier(owner)
        if owner not in self._providers:
            raise ContractError('provider not registered')
        return self._providers[owner]

    def _recipe(self, owner, row, types):
        fields(row, ('id', 'type', 'inputs', 'outputs', 'time', 'time_known', 'grid', 'grid_counts', 'shapeless', 'conditions', 'note', 'experience', 'information', 'title'),
               ('id', 'type', 'inputs', 'outputs'))
        type_id = owned(row['type'], owner)
        if type_id not in types:
            raise ContractError('unknown recipe type')
        result = {'id': owned(row['id'], owner), 'type': type_id, 'inputs': [],
                  'outputs': [], 'time': number(row.get('time', 0), 0, 86400),
                  'conditions': [text(c) for c in sequence(row.get('conditions', []), 16)],
                  'note': text(row.get('note', ''), 1024)}
        if 'experience' in row:
            result['experience'] = number(row['experience'], 0, 1000000)
        if 'information' in row:
            if not isinstance(row['information'],bool):raise ContractError('information must be bool')
            result['information']=row['information']
        if 'title' in row:result['title']=text(row['title'],160)
        elif result.get('information'):
            result['title']=next(t['title'] for t in self._provider(owner)['types'] if t['id']==type_id)
        for slot in sequence(row['inputs'], 12, 1):
            fields(slot, ('role', 'count', 'items'), ('items',))
            role = slot.get('role', 'ingredient')
            if role not in ROLES:
                raise ContractError('unsupported ingredient role')
            alternatives = [item(i, wildcard=True) for i in sequence(slot['items'], 64, 1)]
            result['inputs'].append({'role': role, 'count': integer(slot.get('count', 1), 1),
                                      'items': alternatives})
        result['outputs'] = [item(i, output=True) for i in sequence(row['outputs'], 8, 1)]
        if not isinstance(row.get('time_known', True), bool) or not isinstance(row.get('shapeless', False), bool):
            raise ContractError('recipe flags must be bool')
        result['time_known'] = row.get('time_known', True)
        if 'grid' in row:
            result['grid'] = [None if cell is None else integer(cell, 0, len(result['inputs']) - 1)
                              for cell in sequence(row['grid'], 9, 9)]
            result['shapeless'] = row.get('shapeless', False)
            counts = row.get('grid_counts', [1 if cell is not None else 0 for cell in result['grid']])
            result['grid_counts'] = [integer(c, 0) for c in sequence(counts, 9, 9)]
            for index, slot in enumerate(result['inputs']):
                if sum(result['grid_counts'][i] for i, cell in enumerate(result['grid']) if cell == index) != slot['count']:
                    raise ContractError('crafting grid count differs from ingredients')
            if any(result['grid_counts'][i] != 0 for i, cell in enumerate(result['grid']) if cell is None):
                raise ContractError('empty crafting slot has quantity')
        return result

    def replace_catalog(self, owner, revision, recipes, items=()):
        provider = self._provider(owner)
        revision = integer(revision, 0, 2147483647)
        if revision < provider['revision']:
            raise ContractError('stale catalog revision')
        known_types = set(t['id'] for t in provider['types'])
        rows = [self._recipe(owner, r, known_types) for r in sequence(recipes, MAX_RECIPES)]
        if len(set(r['id'] for r in rows)) != len(rows):
            raise ContractError('duplicate recipe ID')
        metadata = [item(i, metadata=True) for i in sequence(items, MAX_ITEMS)]
        if len(set((i['id'], i['aux']) for i in metadata)) != len(metadata):
            raise ContractError('duplicate item metadata')
        if revision == provider['revision']:
            if provider['recipes'] != rows or provider['items'] != metadata:
                raise ContractError('same revision with different content')
            return False
        candidate = dict(self._providers)
        candidate[owner] = dict(provider)
        candidate[owner].update(revision=revision, recipes=rows, items=metadata)
        self._commit(candidate)
        return True

    def register_recipes(self,owner,recipes,title=None,icon=None,revision=None,items=()):
        """Optional one-call registration for a custom machine; atomic per provider."""
        from RecipeViewer.hashing import recipe_fingerprint
        owner=identifier(owner);current=self._providers.get(owner);stage=Catalog()
        if current is not None:stage._merge_validated([(self,owner)])
        else:stage.register_provider(owner,'1',title=title)
        type_id=owner+'/default'
        definition=stage.recipe_type(type_id) or {'id':type_id,'title':title or stage._provider(owner)['title']}
        if title is not None:definition['title']=text(title)
        if icon is not None:definition['icon']=icon
        stage.register_recipe_type(owner,definition)
        types=set(t['id'] for t in stage._provider(owner)['types']);rows=[]
        for source in sequence(recipes,MAX_RECIPES):
            if not isinstance(source,dict):raise ContractError('recipe must be a dictionary')
            row=copy.deepcopy(source);automatic='id' not in row
            row.setdefault('id',owner+'/pending');row.setdefault('type',type_id)
            row['inputs']=[{'items':[{'id':x}]} if isinstance(x,TEXT) else x for x in sequence(row.get('inputs'),64)]
            row['outputs']=[{'id':x} if isinstance(x,TEXT) else x for x in sequence(row.get('outputs'),8)]
            row=stage._recipe(owner,row,types)
            if automatic:
                identity=dict(row);identity.pop('id')
                row['id']=owner+'/recipe/'+recipe_fingerprint(encoded(identity).encode('ascii'))
            rows.append(row)
        next_revision=(current['revision']+1 if current else 0) if revision is None else revision
        stage.replace_catalog(owner,next_revision,rows,items)
        candidate=stage._provider(owner)
        if current and all(current[k]==candidate[k] for k in ('types','recipes','items')) and revision is None:return False
        providers=dict(self._providers);providers[owner]=candidate
        self._commit(providers,{owner:stage._provider_sizes[owner]});return True

    def remove_provider(self, owner):
        identifier(owner)
        if owner not in self._providers:
            return False
        candidate = dict(self._providers)
        del candidate[owner]
        self._commit(candidate)
        return True

    def _append_recipes(self,owner,revision,recipes):
        provider=self._provider(owner);revision=integer(revision,0,2147483647)
        if revision <= provider['revision']:raise ContractError('stale native batch')
        rows=[self._recipe(owner,r,set(t['id'] for t in provider['types'])) for r in sequence(recipes,MAX_RECIPES)]
        ids=set(r['id'] for r in provider['recipes'])
        for r in rows:
            if r['id'] in ids:raise ContractError('duplicate recipe ID')
            ids.add(r['id'])
        candidate=dict(self._providers);candidate[owner]=dict(provider)
        candidate[owner].update(recipes=provider['recipes']+rows,revision=revision)
        added=sum(len(encoded(r)) for r in rows)+max(0,len(rows)-(0 if provider['recipes'] else 1))
        size=self._provider_sizes[owner]+added+len(str(revision))-len(str(provider['revision']))
        self._commit(candidate,{owner:size})
        return True

    def _append_items(self,owner,revision,items):
        provider=self._provider(owner);revision=integer(revision,0,2147483647)
        if revision<=provider['revision']:raise ContractError('stale item batch')
        rows=[item(i,metadata=True) for i in sequence(items,MAX_ITEMS)]
        if len(rows)+len(provider['items'])>MAX_ITEMS:raise ContractError('too many items')
        keys=set((i['id'],i['aux']) for i in provider['items'])
        for i in rows:
            k=(i['id'],i['aux'])
            if k in keys:raise ContractError('duplicate item metadata')
            keys.add(k)
        candidate=dict(self._providers);candidate[owner]=dict(provider)
        candidate[owner].update(items=provider['items']+rows,revision=revision)
        extra=sum(len(encoded(i)) for i in rows)+max(0,len(rows)-(0 if provider['items'] else 1))
        size=self._provider_sizes[owner]+extra+len(str(revision))-len(str(provider['revision']))
        self._commit(candidate,{owner:size});return True

    def _commit(self, providers, size_hints=None, index_source=None):
        if len(providers) > MAX_PROVIDERS:
            raise ContractError('too many providers')
        if sum(len(p['recipes']) for p in providers.values()) > MAX_RECIPES:
            raise ContractError('total recipes exceeds limit')
        sizes={}
        for owner,provider in providers.items():
            if size_hints is not None and owner in size_hints:sizes[owner]=size_hints[owner]
            elif self._providers.get(owner) is provider:sizes[owner]=self._provider_sizes[owner]
            else:sizes[owner]=len(encoded(provider))
        total=len(encoded({'api':1,'providers':[]}))+sum(sizes.values())+max(0,len(providers)-1)
        if total > MAX_SNAPSHOT_BYTES:
            raise ContractError('catalog exceeds transport size limit')
        self._providers = providers
        self._provider_sizes=sizes;self._snapshot_bytes=total
        if index_source is None:self._reindex()
        else:
            # Source versions and their indexes are immutable. Metadata is a local overlay.
            from RecipeViewer.display import recipe_masks_steps
            for self._recipe_masks in recipe_masks_steps(providers):pass
            self._recipes=index_source._recipes;self._inputs=index_source._inputs;self._outputs=index_source._outputs
            self._by_type=index_source._by_type
            self._recipe_versions=dict((o,(p['recipes'],p['types'])) for o,p in providers.items())
            known=dict(index_source._recipe_items)
            for owner,p in providers.items():
                if owner in index_source._providers:continue
                for definition in p['types']:
                    if 'icon' in definition:
                        value=definition['icon'];key=(value['id'],value.get('aux',0))
                        if key not in known:known[key]={'id':key[0],'aux':key[1],'name':key[0],'mod_name':key[0].split(':')[0]}
            self._recipe_items=dict(known)
            for owner in sorted(providers):
                for row in providers[owner]['items']:known[(row['id'],row['aux'])]=row
                for row in providers[owner].get('display',{}).get('items',[]):known[(row['id'],row['aux'])]=row
            self._item_lookup=known;self._items=[known[k] for k in sorted(known,key=lambda k:(k[0],str(k[1])))]
        self.serial += 1

    def _provider_info(self):
        return dict((owner,(p['revision'],len(p['recipes']))) for owner,p in self._providers.items())

    def _merge_validated(self, sources):
        # Internal catalogs already own validated immutable provider versions.
        # Public queries/exports still return copies. Changing a provider creates
        # a new version, so identical selected references need no serialization.
        providers = {};sizes={}
        for source,owner in sources:
            if not isinstance(source,Catalog) or owner in providers:
                raise ContractError('invalid validated source selection')
            providers[owner] = source._provider(owner)
            sizes[owner]=source._provider_sizes[owner]
        if (set(providers)==set(self._providers) and
                all(self._providers[k] is value for k,value in providers.items())):
            return False
        self._commit(providers,sizes)
        return True

    def _reindex(self):
        for unused in self._reindex_steps():pass

    def _reindex_steps(self):
        from RecipeViewer.display import recipe_masks_steps
        for masks in recipe_masks_steps(self._providers):
            if masks is None:yield None
        self._recipe_masks=masks
        versions=dict((o,(p['recipes'],p['types'])) for o,p in self._providers.items())
        same=(set(versions)==set(self._recipe_versions) and all(v[0] is self._recipe_versions[o][0] and v[1] is self._recipe_versions[o][1] for o,v in versions.items()))
        if same:
            known=dict(self._recipe_items)
            for owner in sorted(self._providers):
                provider=self._providers[owner]
                for metadata in provider['items']:known[(metadata['id'],metadata['aux'])]=metadata
                for metadata in provider.get('display',{}).get('items',[]):known[(metadata['id'],metadata['aux'])]=metadata
            self._items=[known[k] for k in sorted(known,key=lambda k:(k[0],str(k[1])))]
            self._item_lookup=known
            return
        self._recipe_versions=versions
        self._recipes = {}; self._inputs = {}; self._outputs = {};self._by_type={}
        known = {}
        def remember(value):
            key = (value['id'], value.get('aux', 0))
            if key not in known:
                known[key] = {'id': key[0], 'aux': key[1], 'name': key[0],
                              'mod_name': key[0].split(':')[0]}
        for owner in sorted(self._providers):
            provider = self._providers[owner]
            for definition in provider['types']:
                if 'icon' in definition:
                    remember(definition['icon'])
            for number,recipe in enumerate(provider['recipes']):
                self._recipes[recipe['id']] = recipe
                self._by_type.setdefault(recipe['type'],[]).append(recipe)
                for slot in recipe['inputs']:
                    for ingredient in slot['items']:
                        remember(ingredient)
                        self._inputs.setdefault(ingredient['id'], set()).add(recipe['id'])
                for output in recipe['outputs']:
                    remember(output)
                    self._outputs.setdefault(output['id'], set()).add(recipe['id'])
                if number%16==15:yield None
        for rows in self._by_type.values():rows.sort(key=lambda r:r['id'])
        self._recipe_items=dict(known)
        for owner in sorted(self._providers):
            for metadata in self._providers[owner]['items']:
                known[(metadata['id'], metadata['aux'])] = metadata
            for metadata in self._providers[owner].get('display',{}).get('items',[]):
                known[(metadata['id'], metadata['aux'])] = metadata
        self._items = [known[k] for k in sorted(known, key=lambda k: (k[0], str(k[1])))]
        self._item_lookup=known

    def set_display_names(self, names):
        # Localized SDK names are a client-only overlay, never exported as recipes.
        normalized = {}
        for key, value in names.items():
            if isinstance(key, tuple) and len(key) == 2:
                identity = item({'id': key[0], 'aux': key[1]}, wildcard=True)
                key = (identity['id'], identity['aux'])
            else:
                key = identifier(key)
            normalized[key] = text(value)
        if normalized != self._display_names:
            self._display_names = normalized
            self.serial += 1; self.name_serial += 1

    def _update_display_names(self,names):
        normalized={}
        for key,value in names.items():
            identity=item({'id':key[0],'aux':key[1]},wildcard=True)
            normalized[(identity['id'],identity['aux'])]=text(value)
        if any(self._display_names.get(k)!=v for k,v in normalized.items()):
            self._display_names.update(normalized);self.serial+=1;self.name_serial+=1

    def _matching_items(self, query='', mod=None):
        query = text(query, 128).lower().strip()
        if mod is not None:
            mod = text(mod, 128).lower()
        tokens = query.split()
        for row in self._items:
            name = self._display_names.get((row['id'], row['aux']), self._display_names.get(row['id'], row['name']))
            source = row['id'].split(':')[0]
            if mod is not None and mod != source:
                continue
            haystack = (row['id'] + ' ' + name).lower()
            if not all((token[1:] in (source + ' ' + row['mod_name']).lower()
                        if token.startswith('@') else token in haystack) for token in tokens):
                continue
            visible = copy.deepcopy(row); visible['name'] = name
            yield visible

    def search_items(self, query='', mod=None, offset=0, limit=100):
        integer(offset, 0, 1000000); integer(limit, 1, 100)
        return list(islice(self._matching_items(query, mod), offset, offset + limit))

    def matching_items(self, query='', mod=None):
        return list(self._matching_items(query, mod))

    def all_items(self):
        return copy.deepcopy(self._items)

    def describe_item(self, query):
        normalized = item(query, wildcard=True)
        result = copy.deepcopy(self._item_lookup.get((normalized['id'],normalized['aux']),normalized))
        result['name'] = self._display_names.get((result['id'], result['aux']),
                          self._display_names.get(result['id'], result.get('name', result['id'])))
        return result

    def _find(self, query, output, detached=True):
        if isinstance(query, TEXT):
            name = identifier(query); aux = None
        else:
            normalized = item(query, wildcard=True)
            name, aux = normalized['id'], normalized['aux']
        index = self._outputs if output else self._inputs
        results = []
        for rid in sorted(index.get(name, ())):
            row = self._recipes[rid]
            choices = row['outputs'] if output else [i for s in row['inputs'] for i in s['items']]
            if any(i['id'] == name and (aux in (None, '*') or i['aux'] in (aux, '*')) for i in choices):
                results.append(copy.deepcopy(row) if detached else row)
        return results

    def find_recipes(self, query):
        return self._find(query, True)

    def find_uses(self, query):
        return self._find(query, False)

    def recipe_type(self, type_id):
        for provider in self._providers.values():
            for definition in provider['types']:
                if definition['id'] == type_id:
                    return copy.deepcopy(definition)
        return None

    def recipe_types(self):
        return [copy.deepcopy(t) for p in self._providers.values() for t in p['types']]

    def populated_types(self):
        return set(self._by_type)

    def recipes_for_type(self, type_id):
        return copy.deepcopy(self._recipes_for_type_ref(type_id))

    def _recipes_for_type_ref(self,type_id):
        return self._by_type.get(type_id,[])

    def export_snapshot(self):
        return copy.deepcopy({'api': 1, 'providers': [self._providers[k] for k in sorted(self._providers)]})

    def import_snapshot(self, snapshot):
        fields(snapshot, ('api', 'providers'), ('api', 'providers'))
        if integer(snapshot['api'], 1, 99) != 1:
            raise ContractError('unsupported snapshot version')
        other = Catalog()
        for provider in sequence(snapshot['providers'], MAX_PROVIDERS):
            fields(provider, ('owner', 'version', 'title', 'types', 'revision', 'recipes', 'items', 'display'),
                   ('owner', 'version', 'title', 'types', 'revision', 'recipes', 'items'))
            owner = provider['owner']
            if owner in other._providers:
                raise ContractError('duplicate provider in snapshot')
            other.register_provider(owner, provider['version'], 1, provider['title'])
            for definition in sequence(provider['types'], 64):
                if not other.register_recipe_type(owner, definition):
                    raise ContractError('duplicate type in snapshot')
            integer(provider['revision'], -1, 2147483647)
            if provider['revision'] == -1:
                if provider['recipes'] or provider['items']:
                    raise ContractError('unpublished provider contains content')
            else:
                other.replace_catalog(owner, provider['revision'], provider['recipes'], provider['items'])
            if 'display' in provider:
                from RecipeViewer.display import validate
                rules=validate(provider['display'])
                if owner.startswith('recipe_viewer:'):raise ContractError('reserved display provider')
                candidate=dict(other._providers);candidate[owner]=dict(candidate[owner],display=rules)
                other._commit(candidate)
        if other.export_snapshot() == self.export_snapshot():
            return False
        self._commit(other._providers)
        return True

    def import_snapshot_steps(self,snapshot,consume=False):
        """Validate/index in private stages. Publish only after the whole import succeeds."""
        fields(snapshot,('api','providers'),('api','providers'))
        if integer(snapshot['api'],1,99)!=1:raise ContractError('unsupported snapshot version')
        other=Catalog();providers={};sizes={};recipe_count=0
        for source in sequence(snapshot['providers'],MAX_PROVIDERS):
            keys=('owner','version','title','types','revision','recipes','items')
            fields(source,keys+('display',),keys);owner=identifier(source['owner'])
            if owner in providers:raise ContractError('duplicate provider in snapshot')
            # Build type definitions in a small isolated catalog, without rebuilding old rows.
            meta=Catalog();meta.register_provider(owner,source['version'],1,source['title'])
            for definition in sequence(source['types'],64):
                if not meta.register_recipe_type(owner,definition):raise ContractError('duplicate type in snapshot')
            revision=integer(source['revision'],-1,2147483647)
            if revision==-1 and (source['recipes'] or source['items']):raise ContractError('unpublished provider contains content')
            p=dict(meta._provider(owner));types=set(t['id'] for t in p['types']);rows=[];ids=set();metadata=[];items=set()
            for i,raw in enumerate(sequence(source['recipes'],MAX_RECIPES)):
                row=other._recipe(owner,raw,types)
                if row['id'] in ids:raise ContractError('duplicate recipe ID')
                previous=self._recipes.get(row['id'])
                if previous is not None and row==previous:row=previous
                ids.add(row['id']);rows.append(row)
                if consume and isinstance(source['recipes'],list):source['recipes'][i]=None
                if i%8==7:yield None
            for i,raw in enumerate(sequence(source['items'],MAX_ITEMS)):
                row=item(raw,metadata=True);key=(row['id'],row['aux'])
                if key in items:raise ContractError('duplicate item metadata')
                items.add(key);metadata.append(row)
                if consume and isinstance(source['items'],list):source['items'][i]=None
                if i%16==15:yield None
            p.update(revision=revision,recipes=rows,items=metadata)
            if 'display' in source:
                from RecipeViewer.display import validate_steps
                if owner.startswith('recipe_viewer:'):raise ContractError('reserved display provider')
                for rules in validate_steps(source['display']):
                    if rules is None:yield None
                p['display']=rules
            providers[owner]=p
            recipe_count+=len(rows)
            if recipe_count>MAX_RECIPES:raise ContractError('total recipes exceeds limit')
            # Exact normalized JSON size without walking every JSON token in
            # Python. Each bounded row uses the encoder's fast whole-row path.
            header=dict(p);header.update(types=[],recipes=[],items=[])
            if 'display' in p:header['display']=dict((k,[]) for k in p['display'])
            size=len(encoded(header));work_bytes=0
            for kind in ('types','recipes','items'):
                for i,row in enumerate(p[kind]):
                    length=len(encoded(row));size+=length+(1 if i else 0);work_bytes+=length
                    if i%8==7 or work_bytes>=8192:
                        yield None;work_bytes=0
            for values in p.get('display',{}).values():
                for i,row in enumerate(values):
                    size+=len(encoded(row))+(1 if i else 0)
                    if i%16==15:yield None
            sizes[owner]=size
        total=len(encoded({'api':1,'providers':[]}))+sum(sizes.values())+max(0,len(providers)-1)
        if total>MAX_SNAPSHOT_BYTES:raise ContractError('catalog exceeds transport size limit')
        if providers==self._providers:return
        other._providers=providers
        for unused in other._reindex_steps():yield None
        # Atomic reference replacement, preserving this client's localized-name overlay.
        for key in ('_providers','_recipes','_inputs','_outputs','_items','_item_lookup','_recipe_versions','_recipe_items','_by_type','_recipe_masks'):
            setattr(self,key,getattr(other,key))
        self._provider_sizes=sizes;self._snapshot_bytes=total;self.serial+=1
