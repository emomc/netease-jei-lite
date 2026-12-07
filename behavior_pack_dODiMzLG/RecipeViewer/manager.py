# -*- coding: utf-8 -*-
"""One query-facing catalog, reusable source indexes, and pipeline readiness."""
from RecipeViewer.catalog import Catalog,ContractError

class RecipeManager(Catalog):
    def _merge_validated(self,sources):
        providers={};sizes={};candidates=[]
        for source,owner in sources:
            if not isinstance(source,Catalog) or owner in providers:raise ContractError('invalid validated source selection')
            providers[owner]=source._provider(owner);sizes[owner]=source._provider_sizes[owner]
            if source not in candidates:candidates.append(source)
        if set(providers)==set(self._providers) and all(self._providers[k] is p for k,p in providers.items()):return False
        source=next((s for s in candidates if s is not self and s._recipes and
            all(providers.get(o) is p for o,p in s._providers.items()) and
            all(not p['recipes'] for o,p in providers.items() if o not in s._providers)),None)
        self._commit(providers,sizes,index_source=source)
        return True

    def pipeline_state(self,status,receiver):
        if self._recipes:return 'ready'
        if getattr(receiver,'last_error',None):return 'error'
        if getattr(receiver,'_finish',None) is not None:return 'indexing'
        if getattr(receiver,'parts',None) or getattr(receiver,'_stream',None) is not None:return 'receiving'
        status=status or {}
        if status.get('state')=='loading':return 'discovering'
        if status.get('state')=='waiting':return 'waiting'
        if getattr(receiver,'ready',False):return 'error' if status.get('state')=='error' else 'empty'
        if status.get('state')=='ready':return 'receiving'
        if status.get('state')=='error':return 'error'
        return 'waiting'
