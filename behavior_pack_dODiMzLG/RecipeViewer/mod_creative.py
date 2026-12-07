# -*- coding: utf-8 -*-
"""Bounded, client-local creative metadata; no item discovery or gameplay writes."""
import time
from collections import deque
from RecipeViewer.catalog import TEXT, ContractError, fields, identifier, integer, item, sequence, text

MAX_NAMESPACES=128
MAX_STACKS=16384
MAX_TOTAL_STACKS=32768


def catalog_steps(namespace,document):
    fields(document,('format_version','categories'),('format_version','categories'))
    integer(document['format_version'],1,1)
    positions={};bases={};names=set();groups=set();count=0
    for category_index,category in enumerate(sequence(document['categories'],128)):
        fields(category,('name','groups'),('name','groups'))
        name=text(category['name'],128)
        if not name or name in names:raise ContractError('duplicate or empty creative category')
        names.add(name)
        for group_index,group in enumerate(sequence(category['groups'],256)):
            fields(group,('group_name','icon','list'),('group_name','list'))
            group_name=text(group['group_name'],128)
            if not group_name or group_name in groups:raise ContractError('duplicate or empty creative group')
            groups.add(group_name)
            if len(groups)>1024:raise ContractError('creative group limit exceeded')
            if 'icon' in group:identifier(group['icon'])
            for index,value in enumerate(sequence(group['list'],MAX_STACKS)):
                count+=1
                if count>MAX_STACKS:raise ContractError('creative catalog exceeds stack limit')
                if isinstance(value,TEXT):
                    value=text(value,166)
                    if value.count(':')==2:
                        value,aux=value.rsplit(':',1)
                        if not aux.isdigit():raise ContractError('invalid creative aux')
                        value={'id':value,'aux':int(aux)}
                    else:value={'id':value}
                row=item(value)
                if row['id'].split(':',1)[0]!=namespace:raise ContractError('foreign creative namespace')
                key=(row['id'],row['aux'])
                if key in positions:raise ContractError('duplicate creative stack')
                rank=(category_index,group_index,index)
                positions[key]=rank;bases.setdefault(row['id'],rank)
                if count%32==0:yield None
            # Also yield for empty groups, so malformed-but-large documents
            # cannot make all category/group traversal a single update.
            yield None
        yield None
    yield {'positions':positions,'bases':bases}


def position(row,catalogs):
    data=catalogs.get(row['id'].split(':',1)[0],{})
    return data.get('positions',{}).get((row['id'],row.get('aux',0)),data.get('bases',{}).get(row['id']))


def semantic_group(info):
    def label(key):
        value=info.get(key,'')
        return value.lower() if isinstance(value,TEXT) and len(value)<=128 else ''
    category=label('itemCategory');kind=label('customItemType') or label('itemType')
    if not category and not kind:return None
    categories={'construction':0,'nature':1,'equipment':2,'items':3,'custom':4}
    return (categories.get(category,5),category,kind)


class Discovery(object):
    def __init__(self):
        self.seen=set();self.pending=deque();self.current=None
        self.catalogs={};self.revision=0;self.errors=0

    def enqueue(self,name):
        try:namespace=identifier(name).split(':',1)[0]
        except (ValueError,TypeError):return False
        if namespace=='minecraft' or namespace in self.seen or len(self.seen)>=MAX_NAMESPACES:return False
        self.seen.add(namespace);self.pending.append(namespace);return True

    def advance(self,read,max_steps=2,budget_ms=1):
        start=time.time();changed=False
        if self.current is None and self.pending:
            namespace=self.pending.popleft()
            try:
                document=read('modconfigs/recipe_viewer_creative/'+namespace+'.json')
                if document:self.current=(namespace,catalog_steps(namespace,document))
            except (RuntimeError,ValueError,TypeError,AttributeError):self.errors+=1
            # At most one SDK file lookup per update, including missing files.
        for unused in range(max_steps):
            if self.current is None or (time.time()-start)*1000>=budget_ms:break
            namespace,iterator=self.current
            try:value=next(iterator)
            except (StopIteration,ValueError,TypeError,AttributeError):
                self.errors+=1;self.current=None;break
            if value is not None:
                count=sum(len(c['positions']) for name,c in self.catalogs.items() if name!=namespace)
                if count+len(value['positions'])>MAX_TOTAL_STACKS:
                    self.errors+=1;self.current=None;break
                catalogs=dict(self.catalogs);catalogs[namespace]=value
                self.catalogs=catalogs;self.revision+=1;self.current=None;changed=True;break
        return changed
