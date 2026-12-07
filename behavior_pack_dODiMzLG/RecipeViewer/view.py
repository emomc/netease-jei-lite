# -*- coding: utf-8 -*-
"""UI-independent browsing state. No gameplay or inventory API exists here."""
import copy
from RecipeViewer import gallery_build
from RecipeViewer.catalog import integer, text, INTEGER
from RecipeViewer.ordering import item_order,creation_order,mod_name,creative_rank
from RecipeViewer.gallery_identity import display_stack,semantic_stack,resolve_identities
from RecipeViewer.display import added,hidden_keys,masked,rule_count

from RecipeViewer.responsive import MAX_CELLS

def gallery_job_obsolete(job,epoch,catalog,operations):
    """Finish immutable append-only snapshots; removals/rules still invalidate.

    Startup item scans publish new batches faster than a cold gallery can build.
    Let that first valid subset commit, then build the newer desired snapshot.
    """
    if job.epoch[3][-2:]!=epoch[3][-2:]:return True
    if job.epoch[:2]==epoch[:2]:return False
    if getattr(job,'checked_epoch',None)==epoch:return job.obsolete
    old=job.providers;current=catalog._providers
    obsolete=set(old)!=set(current)
    if not obsolete:
        for owner,before in old.items():
            after=current[owner]
            if before is after:continue
            if (set(before)!=set(after) or
                    any(before[k]!=after[k] for k in before if k not in ('items','revision')) or
                    len(after['items'])<len(before['items']) or
                    after['items'][:len(before['items'])]!=before['items']):
                obsolete=True;break
    if not obsolete and job.epoch[1]!=epoch[1]:
        obsolete=operations is None or job.operation_items!=operations.items()
    job.checked_epoch=epoch;job.obsolete=obsolete
    return obsolete

class Browser(object):
    def __init__(self, catalog, page_size=12, deferred=False):
        self.catalog = catalog
        self.page_size = integer(page_size, 1, MAX_CELLS)
        self.query = ''; self.mod = None; self.item_page = 0
        self.selected = None; self.mode = 'recipes'; self.category = None
        self.recipe_index = 0; self.alternative = 0
        self._results = []; self._rows = []; self._serial = -1; self._data_serial = -1
        self.information = {}
        self.operations = None; self._operation_serial = -1
        self.query_handlers=None;self._query_serial=-1
        self.display_overlay=None
        self.item_metadata = {}; self.visibility = None;self.shared_cache=None;self._base_cache={}
        self._recipes_rows=None;self._recipes_category=None;self._recipes_cache=[]
        self.lookup_results={};self._aliases={};self._identities={};self.build_pending=False
        self._cache_version=-1;self._last_query=None
        if not deferred:self.refresh()

    def refresh(self):
        operation_serial = self.operations.serial if self.operations is not None else -1
        query_serial=self.query_handlers.serial if self.query_handlers is not None else -1
        query_changed=query_serial!=self._query_serial
        visibility=self.visibility or {}
        metadata_version=(visibility.get('identity_size',len(self.item_metadata)),visibility['identity_revision']) if 'identity_revision' in visibility else (len(self.item_metadata),visibility.get('metadata_revision',0))
        metadata_epoch=metadata_version+(visibility.get('ready'),len(visibility.get('ids',())),len(visibility.get('registry_order',{})),visibility.get('creative_revision',0),self.display_overlay.serial if self.display_overlay is not None else 0)
        cache=self.shared_cache if self.shared_cache is not None else self._base_cache
        extra_count=self.display_overlay.item_count() if self.display_overlay is not None else 0
        if cache.get('cooperative') and (len(self.catalog._items)+extra_count>=gallery_build.THRESHOLD or rule_count(self.catalog._providers)>=gallery_build.THRESHOLD or cache.get('job')):
            return self._refresh_cooperative(cache,operation_serial,query_serial,metadata_epoch)
        metadata_changed=metadata_epoch!=getattr(self,'_metadata_epoch',None)
        if self._serial == self.catalog.serial and self._operation_serial == operation_serial and not metadata_changed and not query_changed:
            return False
        data_serial=self.catalog.serial-self.catalog.name_serial
        if self._serial>=0 and self._data_serial==data_serial and self._operation_serial==operation_serial and not self.query and not metadata_changed and not query_changed:
            self._serial=self.catalog.serial
            return False  # Names do not affect ID/category ordering or unfiltered membership.
        recipes_changed=self._data_serial!=data_serial or self._operation_serial!=operation_serial or metadata_changed or query_changed
        self._query_serial=query_serial
        self._metadata_epoch=metadata_epoch
        self._serial = self.catalog.serial;self._data_serial=data_serial
        self._operation_serial = operation_serial
        # One bounded pass, rather than re-filtering the full catalog for each page.
        cache=self.shared_cache if self.shared_cache is not None else self._base_cache
        visibility=self.visibility or {}
        epoch=(data_serial,operation_serial,id(self.item_metadata),metadata_epoch)
        if cache.get('key')!=epoch:
            # Borrow immutable internal rows; only the current public page is
            # copied by items(). Sorting/filtering changes this list, never rows.
            self._results=list(self.catalog._items)
            providers=dict(self.catalog._providers)
            if self.display_overlay is not None:
                providers.update(self.display_overlay.providers())
                positions=dict((self._key(row),i) for i,row in enumerate(self._results))
                for row in self.display_overlay.items():
                    k=self._key(row)
                    if k in positions:self._results[positions[k]]=row
                    else:positions[k]=len(self._results);self._results.append(row)
            hidden=hidden_keys(providers)
            operation_items=self.operations.items() if self.operations is not None else []
            if self.operations is not None:
                keys=set(self._key(i) for i in self._results)
                for row in operation_items:
                    if self._key(row) not in keys:self._results.append(row);keys.add(self._key(row))
            alias_rows=self._results+[{'id':key[0],'aux':key[1]} for key in self.item_metadata]
            semantic_cache=cache.get('semantic_cache',{})
            self._identities,identity_stats=resolve_identities(alias_rows,self.item_metadata,semantic_cache,metadata_version[1])
            aliases={};alias_seen=set()
            for row in alias_rows:
                if masked(row,hidden):continue
                identity=self._identity(row);key=(identity,row['id'],row.get('aux',0))
                if key not in alias_seen:
                    alias_seen.add(key);aliases.setdefault(identity,[]).append({'id':row['id'],'aux':row.get('aux',0)})
            if self.visibility is not None:
                from RecipeViewer.visibility import gallery_visible
                explicit=set();displayed=set()
                for owner,provider in providers.items():
                    if owner.startswith('recipe_viewer:'):continue
                    displayed.update((v['id'],v['aux']) for v in added(provider))
                    values=list(provider['items'])+list(added(provider))
                    for recipe in provider['recipes']:
                        values.extend(recipe['outputs'])
                        for slot in recipe['inputs']:values.extend(slot['items'])
                    explicit.update((v['id'],v.get('aux',0)) for v in values)
                self._results=[r for r in self._results if gallery_visible(r,self.visibility,self.item_metadata,explicit,displayed)]
            self._results=[r for r in self._results if not masked(r,hidden)]
            # Alias IDs may render the exact same native item. Do not merge by name/icon.
            concrete=set(r['id'] for r in self._results if r.get('aux',0)!='*')
            display=[]
            for row in self._results:
                if row.get('aux',0)=='*':
                    if row['id'] in concrete:continue
                    row=dict(row);row['aux']=0  # A matcher is not another creative stack.
                display.append(row)
            self._results=display
            positions=[];unique={};preferences={}
            registered=visibility.get('registry_order',{}) if visibility.get('ready') else {}
            for row in self._results:
                key=self._identity(row)
                canonical=display_stack(row)
                preference=(0 if row['id'] in registered else 1,
                            0 if canonical is None or canonical==(row['id'],row.get('aux',0)) else 1)
                if key not in unique:positions.append(key)
                if key not in unique or preference<preferences[key]:
                    unique[key]=row;preferences[key]=preference
            self._results=[unique[key] for key in positions]
            previous_order=cache.get('order_keys',{});order_keys={}
            created=creation_order(self.catalog._providers,operation_items)
            registry_order=dict(visibility.get('registry_order',{})) if visibility.get('ready') else cache.get('registry_order',{})
            def order(row):
                rank=created.get(self._key(row),(3,0,0,0,0))
                rank=creative_rank(row,self._aliases_for_order(row,aliases),rank,self.item_metadata,visibility.get('creative_catalogs',{}))
                identity=(self._key(row),mod_name(row),rank)
                value=previous_order.get(identity)
                if value is None:value=item_order(row,created_index=rank)
                order_keys[identity]=value
                return value
            self._results.sort(key=order)
            cooperative=cache.get('cooperative',False)
            cache.clear();cache.update(cooperative=cooperative,key=epoch,rows=self._results,order_keys=order_keys,aliases=aliases,registry_order=registry_order,identities=self._identities,identity_stats=identity_stats,semantic_cache=semantic_cache,hidden=hidden)
        self._aliases=cache.get('aliases',{})
        self._identities=cache.get('identities',{})
        # Normalize display text once per name/catalog version, not once per keypress.
        if cache.get('name_serial')!=self.catalog.name_serial:
            entries=[]
            for row in cache['rows']:
                source=row['id'].split(':')[0]
                name=row['name'] if row.get('enchantData') or row.get('subtype') else self.catalog._display_names.get((row['id'],row.get('aux',0)),self.catalog._display_names.get(row['id'],row['name']))
                search_text=[row['id'],name]
                if not row.get('enchantData'):
                    for alias in self._aliases.get(self._identity(row),[]):
                        alias_key=(alias['id'],alias['aux'])
                        fallback=self.catalog._item_lookup.get(alias_key,{}).get('name',alias['id'])
                        search_text.extend((alias['id'],self.catalog._display_names.get(alias_key,self.catalog._display_names.get(alias['id'],fallback))))
                entries.append((row,' '.join(search_text).lower(),source,(source+' '+row['mod_name']).lower()))
            cache.update(name_serial=self.catalog.name_serial,search_entries=entries,queries={})
        tokens=tuple(self.query.lower().strip().split());query_key=(tokens,self.mod)
        results=cache['queries'].get(query_key)
        if results is None:
            plain=[t for t in tokens if not t.startswith('@')]
            if not tokens and self.mod is None:results=cache['rows']
            else:
                plain=[t for t in tokens if not t.startswith('@')];mods=[t[1:] for t in tokens if t.startswith('@')]
                results=[r for r,haystack,source,modtext in cache['search_entries']
                    if (self.mod is None or self.mod==source) and all(t in haystack for t in plain) and all(t in modtext for t in mods)]
            if len(cache['queries'])>=16:cache['queries'].clear()
            cache['queries'][query_key]=results
        self._results=results
        self.item_page = min(self.item_page, self.item_pages() - 1)
        if self.selected and not any(self._key(i) == self._key(self.selected) for i in self._results):
            identity=self._identity(self.selected)
            replacement=next((i for i in self._results if self._identity(i)==identity),None)
            if replacement is None and masked(self.selected,cache.get('hidden',set())):
                replacement=self.catalog._item_lookup.get((self.selected['id'],self.selected.get('aux',0)))
            self.selected = copy.deepcopy(replacement);recipes_changed=True
        if recipes_changed:self._reload_recipes()
        return True

    def _aliases_for_order(self,row,aliases):
        return aliases.get(self._identity(row),[])

    def _refresh_cooperative(self,cache,operation_serial,query_serial,metadata_epoch):
        data_serial=self.catalog.serial-self.catalog.name_serial
        epoch=(data_serial,operation_serial,id(self.item_metadata),metadata_epoch)
        visibility=dict(self.visibility or {});visibility['_scope_enabled']=self.visibility is not None
        if self.display_overlay is not None:visibility.update(_overlay_items=self.display_overlay.items(),_overlay_providers=self.display_overlay.providers())
        metadata=visibility.get('identity_metadata',self.item_metadata)
        cache['desired']=(epoch,self.catalog,self.operations,metadata,visibility)
        job=cache.get('job')
        if job is not None and gallery_job_obsolete(job,epoch,self.catalog,self.operations):cache.pop('job',None)
        self._aliases=cache.get('aliases',{});self._identities=cache.get('identities',{})
        tokens=tuple(self.query.lower().strip().split());query_key=(tokens,self.mod)
        name_dirty=bool(cache.get('rows') is not None and cache.get('name_serial')!=self.catalog.name_serial)
        cache['query_target']=(cache.get('version',0),cache.get('name_serial'),query_key)
        results=cache.get('queries',{}).get(query_key)
        if not tokens and self.mod is None:results=cache.get('rows',[])
        if results is None:results=self._results if self._last_query==query_key else []
        else:self._last_query=query_key
        self.build_pending=cache.get('key')!=epoch or name_dirty or bool(tokens and query_key not in cache.get('queries',{}))
        cache['pending']=self.build_pending
        version=cache.get('version',0)
        changed=results is not self._results or version!=self._cache_version
        recipes_changed=self._data_serial!=data_serial or self._operation_serial!=operation_serial or self._query_serial!=query_serial or version!=self._cache_version
        self._serial=self.catalog.serial;self._data_serial=data_serial;self._operation_serial=operation_serial
        self._query_serial=query_serial;self._metadata_epoch=metadata_epoch;self._cache_version=version
        self._results=results;self.item_page=min(self.item_page,self.item_pages()-1)
        if self.selected and changed and not any(self._key(i)==self._key(self.selected) for i in results):
            identity=self._identity(self.selected)
            replacement=next((i for i in results if self._identity(i)==identity),None)
            if replacement is None and masked(self.selected,cache.get('hidden',set())):
                replacement=self.catalog._item_lookup.get((self.selected['id'],self.selected.get('aux',0)))
            self.selected=copy.deepcopy(replacement);recipes_changed=True
        if recipes_changed:self._reload_recipes()
        return changed

    def request_background(self):
        cache=self.shared_cache if self.shared_cache is not None else self._base_cache
        visibility=dict(self.visibility or {});visibility['_scope_enabled']=self.visibility is not None
        if self.display_overlay is not None:visibility.update(_overlay_items=self.display_overlay.items(),_overlay_providers=self.display_overlay.providers())
        version=(visibility.get('identity_size',len(self.item_metadata)),visibility['identity_revision']) if 'identity_revision' in visibility else (len(self.item_metadata),visibility.get('metadata_revision',0))
        metadata_epoch=version+(visibility.get('ready'),len(visibility.get('ids',())),len(visibility.get('registry_order',{})),visibility.get('creative_revision',0),self.display_overlay.serial if self.display_overlay is not None else 0)
        operation_serial=self.operations.serial if self.operations is not None else -1
        epoch=(self.catalog.serial-self.catalog.name_serial,operation_serial,id(self.item_metadata),metadata_epoch)
        cache['desired']=(epoch,self.catalog,self.operations,visibility.get('identity_metadata',self.item_metadata),visibility)

    def advance_background(self,max_steps=64,budget_ms=2):
        cache=self.shared_cache if self.shared_cache is not None else self._base_cache
        desired=cache.get('desired')
        if not desired:return 0
        epoch,catalog,operations,metadata,visibility=desired
        if epoch[:2]!=(catalog.serial-catalog.name_serial,operations.serial if operations is not None else -1):
            self.request_background();desired=cache['desired'];epoch,catalog,operations,metadata,visibility=desired
        job=cache.get('job')
        if job is not None and gallery_job_obsolete(job,epoch,catalog,operations):cache.pop('job',None);job=None
        if cache.get('key')!=epoch or job is not None:
            if job is None:
                previous=dict((n,cache.get(n,{})) for n in ('semantic_cache','registry_order','order_keys'))
                job=gallery_build.Job(gallery_build.build_steps(catalog,operations,metadata,visibility,previous,epoch),epoch)
                job.providers=dict(catalog._providers)
                job.operation_items=operations.items() if operations is not None else []
                cache['job']=job
            used=job.advance(max_steps,budget_ms)
            if job.done:
                cache.update(job.result);cache['version']=cache.get('version',0)+1;cache.pop('job',None)
                cache.pop('names_job',None);cache.pop('query_job',None)
            return used
        version=cache.get('version',0)
        if cache.get('name_serial')!=catalog.name_serial or cache.get('names_job'):
            job=cache.get('names_job')
            if job is None:
                steps=gallery_build.names_steps(cache['rows'],cache['aliases'],cache['identities'],
                    catalog._item_lookup,dict(catalog._display_names),catalog.name_serial)
                job=gallery_build.Job(steps,(version,catalog.name_serial));cache['names_job']=job
            used=job.advance(max_steps,budget_ms)
            if job.done:
                cache.update(job.result);cache.pop('names_job',None);cache.pop('query_job',None)
            return used
        target=cache.get('query_target')
        if not target:return 0
        query_key=target[2]
        if (not query_key[0] and query_key[1] is None) or query_key in cache.get('queries',{}):return 0
        actual=(version,cache.get('name_serial'),query_key)
        job=cache.get('query_job')
        if job is None or job.epoch!=actual:
            job=gallery_build.Job(gallery_build.query_steps(cache['search_entries'],*query_key),actual);cache['query_job']=job
        used=job.advance(max_steps,budget_ms)
        if job.done:
            if len(cache['queries'])>=16:cache['queries'].clear()
            cache['queries'][query_key]=job.result['rows'];cache.pop('query_job',None)
        return used

    def _key(self, row):
        return gallery_build.key(row)

    def _identity(self,row):
        resolved=self._identities.get(self._key(row))
        if resolved is not None:return resolved
        ench=tuple(tuple(e) for e in row.get('enchantData',[]))
        semantic=semantic_stack(row,self.item_metadata)
        if semantic is not None:return ('semantic',semantic,ench)
        canonical=display_stack(row)
        if canonical is not None:return ('stack',canonical[0],canonical[1],ench)
        native=self.item_metadata.get((row['id'],row.get('aux',0)),{}).get('id_aux')
        return ('native',native,ench) if isinstance(native,INTEGER) and not isinstance(native,bool) and native>0 else self._key(row)

    def search(self, query, mod=None):
        self.query = text(query, 128); self.mod = mod
        self.item_page = 0; self._serial = -1
        self.refresh()

    def items(self):
        self.refresh()
        start = self.item_page * self.page_size
        rows=copy.deepcopy(self._results[start:start + self.page_size])
        for row in rows:
            key=(row['id'],row.get('aux',0))
            base=self.catalog._item_lookup.get(key,row)
            if not row.get('enchantData') and not row.get('subtype'):row['name']=self.catalog._display_names.get(key,self.catalog._display_names.get(row['id'],base['name']))
        return rows

    def item_pages(self):
        return max(1, (len(self._results) + self.page_size - 1) // self.page_size)

    def turn_items(self, step):
        self.item_page = (self.item_page + step) % self.item_pages()

    def select(self, value):
        self._browse_type = None
        target = value if isinstance(value, dict) else {'id': value, 'aux': 0}
        found = next((i for i in self._results if self._key(i) == self._key(target)), None)
        if found is None and target.get('aux')=='*':
            found=next((i for i in self._results if i['id']==target['id']),None)
        if found is None:
            identity=self._identity(target)
            found=next((i for i in self._results if self._identity(i)==identity),None)
        available=False
        if found is None:
            existing=self.catalog._item_lookup.get((target['id'],target.get('aux',0)))
            available=existing is not None and self._key(existing)==self._key(target)
            if not available and self.operations is not None:
                available=any(self._key(i)==self._key(target) for i in self.operations.items())
        if found is None and available:
            # Clicking a recipe ingredient navigates even when the old search hides it.
            self.search('')
            found = next((i for i in self._results if self._identity(i) == self._identity(target)), existing or self.catalog.describe_item(target))
        self.selected = copy.deepcopy(found)
        self.category = None; self.recipe_index = 0; self.alternative = 0
        self._reload_recipes()

    def set_mode(self, mode):
        self._browse_type = None
        if mode not in ('recipes', 'uses'):
            raise ValueError('unsupported browsing mode')
        self.mode = mode; self.category = None; self.recipe_index = 0
        self._reload_recipes()

    def try_select(self,value,mode=None):
        candidate=copy.copy(self)
        candidate.refresh()
        if mode is not None:candidate.set_mode(mode)
        candidate.select(value)
        if not candidate.recipes():return False
        self.__dict__.update(candidate.__dict__)
        return True

    def _reload_recipes(self):
        if getattr(self, '_browse_type', None):
            self._rows = self.catalog._recipes_for_type_ref(self._browse_type) + copy.deepcopy(self.information.get(self._browse_type, []))
            if self.operations is not None: self._rows = self.operations.for_type(self._browse_type) + self._rows
            self._rows=[r for r in self._rows if self._visible_recipe(r)]
            self.category = self._browse_type
            self.recipe_index = min(self.recipe_index, max(0, len(self._rows) - 1))
            return
        if self.selected:
            query = {k: self.selected[k] for k in ('id', 'aux')}
            self._rows = self.catalog._find(query,self.mode=='recipes',detached=False)
            if not self.selected.get('enchantData'):
                aliases=self._aliases.get(self._identity(self.selected),[])
                known=set(r['id'] for r in self._rows)
                for alias in aliases:
                    for r in self.catalog._find(alias,self.mode=='recipes',detached=False):
                        if r['id'] not in known:self._rows.append(r);known.add(r['id'])
            if self.operations is not None: self._rows = self.operations.find(self.selected, self.mode) + self._rows
            if self.query_handlers is not None:self._rows=self.query_handlers.find(self.catalog,self.selected,self.mode)+self._rows
            known=set(r['id'] for r in self._rows)
            targets=[query]+self._aliases.get(self._identity(self.selected),[])
            for target in targets:
                key=(target['id'],target['aux'],'input' if self.mode=='uses' else 'result')
                for row in self.lookup_results.get(key,[]):
                    if row['id'] not in known:self._rows.append(row);known.add(row['id'])
        else:
            self._rows = []
        self._rows=[r for r in self._rows if self._visible_recipe(r)]
        categories = self.categories()
        if self.category not in categories:
            self.category = categories[0] if categories else None
        self.recipe_index = min(self.recipe_index, max(0, len(self.recipes()) - 1))

    def categories(self):
        return sorted(set(r['type'] for r in self._rows))

    def _visible_recipe(self,row):
        return self.catalog.is_recipe_visible(row) and (self.display_overlay is None or self.display_overlay.recipe_visible(row))

    def visible_types(self):
        if self.selected:
            used = set(r['type'] for r in self._rows)
        else:
            used = set(r['type'] for r in self.catalog._recipes.values() if self._visible_recipe(r))
            if self.operations is not None:
                used.update(t['id'] for t in self.catalog.recipe_types() if self.operations.has_type(t['id']))
        hidden=set(self.catalog._recipe_masks[1])
        if self.display_overlay is not None:hidden.update(self.display_overlay.catalog._recipe_masks[1]);hidden.update(self.display_overlay.server_catalog._recipe_masks[1])
        return [t for t in self.catalog.recipe_types() if t['id'] in used and t['id'] not in hidden]

    def cycle_category(self, step=1):
        if getattr(self, '_browse_type', None):
            types = sorted(t['id'] for t in self.visible_types())
            if self.category in types:
                self.browse_type(types[(types.index(self.category) + step) % len(types)])
            elif types:
                self.browse_type(types[0])
            return
        choices = self.categories()
        if choices:
            self.category = choices[(choices.index(self.category) + step) % len(choices)]
        self.recipe_index = 0; self.alternative = 0

    def recipes(self):
        if self._recipes_rows is self._rows and self._recipes_category==self.category:return self._recipes_cache
        def order(row):
            from RecipeViewer.crafting_display import compact_grid
            compact = compact_grid(row)
            output = row['outputs'][0] if row['outputs'] else {}
            priority=0 if row.get('dynamic') else (2 if row.get('information') else 1)
            return (priority,0 if compact else 1, output.get('id',''), output.get('aux',0), row['id'])
        self._recipes_rows=self._rows;self._recipes_category=self.category
        self._recipes_cache=sorted([r for r in self._rows if r['type'] == self.category], key=order)
        return self._recipes_cache

    def browse_type(self, type_id):
        self._browse_type = type_id; self.selected = None
        self.category = type_id; self.recipe_index = 0; self.alternative = 0
        self._reload_recipes()

    def turn_recipes(self, step):
        self.recipe_index = max(0, min(max(0, len(self.recipes()) - 1), self.recipe_index + step))
        self.alternative = 0

    def recipe(self):
        rows = self.recipes()
        return copy.deepcopy(rows[self.recipe_index]) if rows else None

    def cycle_alternatives(self):
        self.alternative += 1

    def slots(self):
        row = self.recipe()
        if not row:
            return []
        slots = []
        for ingredient in row['inputs']:
            slots.append({'item': ingredient['items'][self.alternative % len(ingredient['items'])],
                          'role': ingredient['role'], 'count': ingredient['count'],
                          'alternatives': len(ingredient['items']), 'probability': 1})
        for output in row['outputs']:
            slots.append({'item': copy.deepcopy(output) if row.get('dynamic') else {'id': output['id'], 'aux': output['aux']}, 'role': 'output',
                          'count': output['count'], 'alternatives': 1, 'probability': output['probability']})
        return slots

    def snapshot(self):
        active=self.recipe()
        return self._snapshot(active)

    def cached_snapshot(self):
        """No filtering, provider callbacks or native queries during UI teardown."""
        index=self.recipe_index
        active=self._rows[index] if 0 <= index < len(self._rows) else None
        return self._snapshot(active)

    def _snapshot(self,active):
        return {'query':self.query,'mod':self.mod,'selected':copy.deepcopy(self.selected),
            'mode':self.mode,'category':self.category,'browse_type':getattr(self,'_browse_type',None),
            'recipe_id':active['id'] if active else None,'item_page':self.item_page}

    def restore(self,state):
        if not state:return
        self.search(state.get('query',''),state.get('mod'));self.mode=state.get('mode','recipes')
        self.selected=copy.deepcopy(state.get('selected'));self._browse_type=state.get('browse_type')
        self.category=state.get('category');self._reload_recipes()
        self.recipe_index=next((i for i,r in enumerate(self.recipes()) if r['id']==state.get('recipe_id')),0)
        self.item_page=min(max(0,state.get('item_page',0)),self.item_pages()-1)
