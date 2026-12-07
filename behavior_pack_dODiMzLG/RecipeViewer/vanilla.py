# -*- coding: utf-8 -*-
"""Read current enabled engine recipes; never register or execute gameplay recipes."""
import copy
import time
from collections import deque
from RecipeViewer.catalog import UNICODE, ContractError, encoded, identifier, integer, item, sequence, text,MAX_RECIPES
from RecipeViewer.hashing import recipe_fingerprint
from RecipeViewer.stations import COOKING_TAGS, potion_item, brewing_variants

OWNER = 'recipe_viewer:vanilla'
TYPES = {'crafting_table': {'id': OWNER + '/crafting_table', 'title': u'工作台',
                           'icon': {'id': 'minecraft:crafting_table'}},
         'furnace': {'id': OWNER + '/furnace', 'title': u'熔炉',
                     'icon': {'id': 'minecraft:furnace'}}}
for _tag, _title, _icon in (
        ('blast_furnace', u'高炉', 'blast_furnace'), ('smoker', u'烟熏炉', 'smoker'),
        ('campfire', u'营火', 'campfire'), ('soul_campfire', u'灵魂营火', 'soul_campfire'),
        ('brewing_stand', u'酿造台', 'brewing_stand'), ('stonecutter', u'切石机', 'stonecutter'),
        ('smithing_table', u'锻造台', 'smithing_table'), ('cartography_table', u'制图台', 'cartography_table')):
    TYPES[_tag] = {'id': OWNER + '/' + _tag, 'title': _title, 'icon': {'id': 'minecraft:' + _icon}}

def native_item(value, wildcard=False):
    if isinstance(value, (str, type(u''))):
        value = {'item': value}
    if not isinstance(value, dict):
        raise ContractError('unsupported native ingredient')
    name = value.get('item', value.get('id', value.get('fullItemName', value.get('itemName'))))
    if isinstance(name, list):
        return [native_item(dict(value, item=n), wildcard)[0] for n in sequence(name, 64, 1)]
    name = text(name, 160)
    typed = potion_item(name)
    if typed is not None:
        return [typed]
    if ':' not in name:
        name = 'minecraft:' + name
    aux = value.get('data', value.get('aux', value.get('auxValue', 0)))
    if name.count(':') > 1:
        prefix, suffix = name.rsplit(':', 1)
        if suffix.lstrip('-').isdigit():
            name, aux = prefix, int(suffix)
    if wildcard and aux in (-1, 32767):
        aux = '*'
    return [item({'id': name, 'aux': aux}, wildcard=wildcard)]

def ingredient(value):
    if not isinstance(value, dict):
        value = {'item': value}
    return {'role': 'ingredient', 'count': integer(value.get('count', value.get('num', 1)), 1),
            'items': native_item(value, True)}

def empty(value):
    if isinstance(value, dict):
        name = value.get('item', value.get('id', value.get('fullItemName')))
        return ('item' in value and name is None) or name in ('', 'minecraft:air', 'minecraft:air:0')
    return value is None or value == '' or value == {} or value in ('minecraft:air', 'minecraft:air:0')

def normalize_recipe(raw, tag):
    if not isinstance(raw, dict) or tag not in TYPES:
        raise ContractError('unsupported native recipe')
    body = raw; kind = ''
    for candidate in ('minecraft:recipe_shaped', 'minecraft:recipe_shapeless', 'minecraft:recipe_furnace',
                      'minecraft:recipe_brewing_mix', 'minecraft:recipe_brewing_container', 'minecraft:recipe_smithing_transform'):
        if candidate in raw:
            body = raw[candidate]; kind = candidate; break
    if not isinstance(body, dict):
        raise ContractError('native recipe body must be dict')
    # ModSDK brewing queries explicitly ignore tag/aux. Classify the returned body.
    if 'reagent' in body and 'input' in body and 'output' in body:tag='brewing_stand'
    kind = str(body.get('type', body.get('recipeType', kind))).lower()
    native_id = body.get('description', {}).get('identifier') if isinstance(body.get('description'), dict) else None
    native_id = native_id or body.get('identifier') or body.get('recipeId') or ''
    if native_id:
        native_id = text(native_id, 160)
    result = {'type': TYPES[tag]['id'], 'inputs': [], 'outputs': [], 'time': 0,
              'time_known': tag not in COOKING_TAGS and tag != 'brewing_stand', 'conditions': [],
              'note': u'引擎启用配方' + (u' · ' + native_id if native_id else u'')}
    outputs = body.get('result', body.get('output'))
    if not isinstance(outputs, list):
        outputs = [outputs]
    for value in sequence(outputs, 8, 1):
        choices = native_item(value)
        if len(choices) != 1:
            raise ContractError('ambiguous native output')
        output = choices[0]
        count = value.get('count', value.get('num', 1)) if isinstance(value, dict) else 1
        output.update(count=integer(count, 1), probability=1)
        result['outputs'].append(output)
    if tag in COOKING_TAGS:
        if 'input' not in body:
            raise ContractError('native furnace input missing')
        result['inputs'] = [ingredient(body['input'])]
        result['conditions'] = [u'需要点燃的营火' if 'campfire' in tag else u'需要燃料；按实际引擎耗时处理']
    elif tag == 'brewing_stand':
        if 'input' not in body or 'reagent' not in body:
            raise ContractError('native brewing input/reagent missing')
        result['inputs'] = [ingredient(body['input']), ingredient(body['reagent'])]
        result['conditions'] = [u'需要酿造台燃料；时间由原生界面决定']
    elif tag == 'smithing_table':
        if all(key in body for key in ('template', 'base', 'addition')):
            result['inputs'] = [ingredient(body[key]) for key in ('template', 'base', 'addition')]
        else:
            values = sequence(body.get('input', body.get('ingredients')), 3, 3)
            result['inputs'] = [ingredient(value) for value in values]
        result['conditions'] = [u'按模板、基础物品、材料顺序锻造']
    elif tag in ('stonecutter', 'cartography_table'):
        values = body.get('input', body.get('ingredients'))
        if not isinstance(values, (list, tuple)): values = [values]
        result['inputs'] = [ingredient(value) for value in sequence(values, 2, 1) if not empty(value)]
        result['conditions'] = [u'按原生界面处理；特殊物品数据以原生输出为准']
    elif 'pattern' in body and 'key' in body:
        pattern = sequence(body['pattern'], 3, 1); keys = body['key']
        if not isinstance(keys, dict):
            raise ContractError('native pattern key missing')
        grid = [None] * 9; grid_counts = [0] * 9; symbols = {}
        for y, line in enumerate(pattern):
            line = text(line, 3)
            for x, symbol in enumerate(line):
                if symbol == ' ':
                    continue
                if symbol not in keys:
                    raise ContractError('pattern references unknown ingredient')
                if symbol not in symbols:
                    symbols[symbol] = len(result['inputs'])
                    result['inputs'].append(ingredient(keys[symbol]))
                    result['inputs'][-1]['count'] = 0
                slot = symbols[symbol]
                result['inputs'][slot]['count'] += ingredient(keys[symbol])['count']
                grid[y * 3 + x] = slot
                grid_counts[y * 3 + x] = ingredient(keys[symbol])['count']
        result.update(grid=grid, grid_counts=grid_counts, shapeless=False)
        result['conditions'] = [u'有序合成：按 3×3 槽位摆放']
    else:
        values = body.get('ingredients', body.get('input'))
        values = sequence(values, 9, 1)
        matrix = any(isinstance(v, list) for v in values)
        shaped = matrix or ('shaped' in kind and 'shapeless' not in kind) or body.get('isShaped') is True
        if matrix:
            flat = []
            for row in sequence(values, 3, 1):
                flat.extend(list(sequence(row, 3)) + [None] * (3 - len(row)))
            values = flat
        grid = [None] * 9; grid_counts = [0] * 9; position = 0
        for index, value in enumerate(values):
            if empty(value):
                continue
            slot = ingredient(value)
            quantity = slot['count']
            # Shapeless SDK counts describe repeated ingredients, not one stack.
            # Bound expansion before allocating or changing the input totals.
            if not shaped and position + quantity > 9:
                raise ContractError('shapeless ingredients exceed crafting grid')
            # Preserve shaped positions; consolidate identities only in inputs.
            signature = encoded(slot['items'])
            previous = next((i for i, s in enumerate(result['inputs']) if encoded(s['items']) == signature), None)
            if previous is None:
                previous = len(result['inputs']); result['inputs'].append(slot)
            else:
                result['inputs'][previous]['count'] += slot['count']
            if shaped:
                grid[index] = previous
                grid_counts[index] = quantity
            else:
                for cell in range(position, position + quantity):
                    grid[cell] = previous
                    grid_counts[cell] = 1
                position += quantity
        result.update(grid=grid, grid_counts=grid_counts, shapeless=not shaped)
        result['conditions'] = [u'有序合成：按 3×3 槽位摆放' if shaped else u'无序合成：材料摆放不限']
    if not result['inputs']:
        raise ContractError('native recipe has no ingredients')
    for slot in result['inputs']:
        integer(slot['count'], 1)
    digest = recipe_fingerprint(encoded(result).encode('ascii'))
    result['id'] = OWNER + '/' + tag + '/' + digest
    return result

class VanillaProvider(object):
    def __init__(self, catalog, component, jobs, logger=None, progressive=True):
        self.catalog, self.component, self.logger = catalog, component, logger
        self.jobs = list(jobs);self._checkpoints=set(); self.index = 0; self.rows = {}; self.rejected = 0
        self.done = False; self.state = 'loading'; self._samples = set(); self.failures = []
        self.returned = 0; self.parse_rejected = 0; self.query_errors = 0
        self.revision = 0; self.published_count = 0; self._last_publish = -100
        self.progressive = progressive
        self._seen_raw = set(); self._pending_rows = deque(); self.duplicates = 0
        self._published_ids=set()
        self._query_records={};self._job_directions={};self._probe_keys=set()
        self._query_cache={};self._raw_ids={}
        self.coverage_run=str(int(time.time()*1000000))
        self.stations = dict((tag, {'scanned': 0, 'returned': 0, 'recipes': 0, 'rejected': 0}) for tag in TYPES)
        catalog.register_provider(OWNER, 'engine-3.9.0.401155', 1, u'引擎配方')
        for definition in TYPES.values():
            catalog.register_recipe_type(OWNER, definition)

    def extend_queries(self,ids):
        from RecipeViewer.stations import supplemental_queries
        jobs=supplemental_queries(self.jobs,ids)
        if len(jobs)==len(self.jobs):return False
        self._checkpoints.add(len(self.jobs))
        for i in range(len(self.jobs),len(jobs)-1):
            if jobs[i][1].split(':',1)[0]!=jobs[i+1][1].split(':',1)[0]:self._checkpoints.add(i+1)
        self.jobs=jobs;self.done=False;self.state='loading'
        return True

    def step(self, budget=2):
        if self.done:
            return
        start = time.time()
        for unused in range(integer(budget, 1, 64)):
            if not self._pending_rows:
                if self.index >= len(self.jobs): break
                job_index=self.index;tag,name,aux = self.jobs[self.index];self.index += 1
                direction=self._job_directions.get(job_index,'result')
                audit={'tag':tag,'item':name,'aux':aux,'direction':direction,'state':'empty','returned':0,'accepted':0,'rejected':0,'duplicates':0}
                self._query_records[job_index]=audit
                query_key=(tag,name,aux,direction)
                previous=self._query_cache.get(query_key)
                reuse=bool(previous and previous['complete'] and not previous['failed'] and time.time()-previous.get('time',0)<60)
                cached={'ids':list(previous['ids']) if reuse else [],'complete':False,'failed':False};self._query_cache[query_key]=cached
                station=self.stations[tag];station['scanned'] += 1
                try:
                    native_name=name.encode('utf-8') if UNICODE is not str and not isinstance(name,str) else name
                    method=self.component.GetRecipesByInput if direction=='input' else self.component.GetRecipesByResult
                    native_rows=[] if reuse else method(native_name,tag,aux,-1)
                    if reuse:
                        audit['duplicates']=len(cached['ids']);self.duplicates+=audit['duplicates']
                        audit['state']='duplicate' if cached['ids'] else 'empty'
                    for raw in sequence(native_rows or [],MAX_RECIPES):
                        audit['returned']+=1
                        self.returned+=1;station['returned']+=1
                        if tag not in self._samples and self.logger is not None:
                            self._samples.add(tag);self.logger('native_sample',{'tag':tag,'recipe':raw})
                        signature=(tag,encoded(raw))
                        if signature in self._seen_raw:
                            if signature not in self._raw_ids:cached['failed']=True
                            cached['ids'].extend(self._raw_ids.get(signature,[]))
                            self.duplicates+=1;audit['duplicates']+=1
                            if audit['state']=='empty':audit['state']='duplicate'
                            continue
                        if len(signature[1])>16384:raise ContractError('native recipe sample too large')
                        if len(self._seen_raw)>=MAX_RECIPES:raise ContractError('native recipe capacity exceeded')
                        self._seen_raw.add(signature)
                        effective='brewing_stand' if isinstance(raw,dict) and 'reagent' in raw and 'input' in raw else tag
                        for variant in brewing_variants(raw,effective):
                            if len(self._pending_rows)>=MAX_RECIPES:raise ContractError('pending native recipe capacity exceeded')
                            self._pending_rows.append((tag,name,aux,copy.deepcopy(variant),job_index,signature))
                except (ContractError,RuntimeError,TypeError,ValueError,AttributeError) as error:
                    audit.update(state='query_error',query_failed=True,reason=str(error)[:256])
                    cached['failed']=True
                    self.rejected+=1;self.query_errors+=1;station['rejected']+=1
                    if len(self.failures)<8:self.failures.append({'tag':tag,'item':name,'reason':str(error)})
            if self._pending_rows:
                tag,name,aux,raw,job_index,signature=self._pending_rows.popleft();station=self.stations[tag]
                audit=self._query_records[job_index]
                cached=self._query_cache[(tag,name,aux,self._job_directions.get(job_index,'result'))]
                try:
                    row=normalize_recipe(raw,tag)
                    previous=self.rows.get(row['id'])
                    if previous is not None and previous!=row:raise ContractError('native recipe identity collision')
                    if previous is None:station['recipes']+=1
                    self.rows[row['id']]=row
                    cached['ids'].append(row['id']);self._raw_ids.setdefault(signature,[]).append(row['id'])
                    audit['accepted']+=1;audit['state']='partial' if audit['rejected'] or audit.get('query_failed') else 'accepted'
                except (ContractError,TypeError,UnicodeError,ValueError,RuntimeError,AttributeError) as error:
                    cached['failed']=True
                    audit['rejected']+=1;audit['state']='partial' if audit['accepted'] else 'parse_rejected';audit['reason']=str(error)[:256]
                    self.rejected+=1;self.parse_rejected+=1;station['rejected']+=1
                    if len(self.failures)<8:self.failures.append({'tag':tag,'item':name,'aux':aux,'reason':str(error),'recipe':raw})
            if not self._pending_rows:cached.update(complete=True,time=time.time())
            if self.index in self._checkpoints and not self._pending_rows:break
            if time.time() - start > 0.004:
                break  # Never start another native lookup after the per-update budget.
        finishing = self.index >= len(self.jobs) and not self._pending_rows
        checkpoint=self.index in self._checkpoints and not self._pending_rows
        if finishing or checkpoint or (self.progressive and self.rows and (self.revision == 0 or
                (len(self.rows)-self.published_count >= 64 and time.time()-self._last_publish >= 1))):
            if self.revision == 0 or len(self.rows) != self.published_count:
                try:
                    new_ids=set(self.rows)-self._published_ids
                    self.catalog._append_recipes(OWNER,self.revision+1,[self.rows[k] for k in sorted(new_ids)])
                    self._published_ids.update(new_ids)
                    self.revision += 1; self.published_count = len(self.rows); self._last_publish = time.time()
                except ContractError as error:
                    self.state = 'error'; self.failures.append({'reason': str(error)})
        if checkpoint:self._checkpoints.discard(self.index)
        if finishing:
            self.done = True
            if self.state != 'error':
                self.state = 'ready' if self.rows else ('error' if self.rejected else 'empty')
            if self.logger is not None:
                self.logger('vanilla_complete', self.status())
                for failure in self.failures:
                    self.logger('vanilla_rejected', failure)

    def status(self):
        return {'state': self.state, 'scanned': self.index, 'total': len(self.jobs),
                'recipes': len(self.rows) if self.state != 'error' else 0, 'rejected': self.rejected,
                'returned': self.returned, 'parse_rejected': self.parse_rejected,
                'query_errors': self.query_errors, 'published': self.published_count,
                'revision': self.revision, 'duplicates':self.duplicates,'pending_rows':len(self._pending_rows),
                'stations': copy.deepcopy(self.stations)}

    def coverage_page(self,offset=0,limit=128):
        return [dict(self._query_records.get(i,{'tag':job[0],'item':job[1],'aux':job[2],'direction':self._job_directions.get(i,'result'),'state':'unqueried'}))
            for i,job in enumerate(self.jobs[offset:offset+limit],offset)]

    def coverage_report(self):
        rows=self.coverage_page(0,len(self.jobs));counts={}
        for row in rows:counts[row['state']]=counts.get(row['state'],0)+1
        return {'scope':'planned query targets, not proof of all engine recipes','queries':rows,'counts':counts,
            'published':self.published_count,'state':self.state}

    def queue_probe(self,name,aux,direction='input'):
        from RecipeViewer.catalog import identifier
        from RecipeViewer.stations import MAX_QUERY_JOBS,AUTO_RECIPE_TAGS
        name=identifier(name);aux=integer(aux,0,32767)
        if direction not in ('input','result'):raise ContractError('invalid probe direction')
        key=(name,aux,direction)
        if key in self._probe_keys or len(self._probe_keys)>=512:return False
        retryable=('empty','query_error','parse_rejected','partial')
        existing=set(job for i,job in enumerate(self.jobs) if self._job_directions.get(i,'result')=='result' and
            self._query_records.get(i,{}).get('state') not in retryable) if direction=='result' else set()
        additions=[(tag,name,aux) for tag in AUTO_RECIPE_TAGS if (tag,name,aux) not in existing]
        if len(self.jobs)+len(additions)>MAX_QUERY_JOBS:raise ContractError('query capacity exceeded')
        self._probe_keys.add(key)
        for job in additions:self._job_directions[len(self.jobs)]=direction;self.jobs.append(job)
        if additions:self.done=False;self.state='loading'
        return bool(additions)
