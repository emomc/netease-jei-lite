# -*- coding: utf-8 -*-
"""One-craft placement into empty native crafting grids; server-authoritative."""
import copy
from RecipeViewer.catalog import integer, INTEGER

def key(value):
    if not value or not value.get('count') or value.get('newItemName',value.get('itemName'))=='minecraft:air':return None
    return (value.get('newItemName',value.get('itemName')),value.get('newAuxValue',value.get('auxValue',0)))

def neutral_userdata(data):
    if not data:return True
    if not isinstance(data,dict):return False
    if set(data)==set(('__type__','__value__')) and data['__type__']==10:return neutral_userdata(data['__value__'])
    if set(data)!=set(('ench',)):return False
    value=data['ench']
    return value==[] or (isinstance(value,dict) and set(value)==set(('__type__','__value__')) and value['__type__']==9 and value['__value__']==[])

def plain(value):
    return key(value) is not None and isinstance(value.get('count'),INTEGER) and not isinstance(value['count'],bool) and 1<=value['count']<=64 and neutral_userdata(value.get('userData')) and not any(value.get(k) for k in
        ('enchantData','modEnchantData','customTips','extraId','durability'))

def same(a,b):
    return key(a)==key(b) and (key(a) is None or (a['count']==b['count'] and plain(a) and plain(b)))

def identity_resolver(comp):
    cache={}
    def resolve(name,aux):
        k=(name,aux)
        if k not in cache:
            try:info=comp.GetItemBasicInfo(name,aux) or {}
            except (AttributeError,RuntimeError,ValueError,TypeError):info={}
            value=info.get('id_aux')
            cache[k]=('native',value) if isinstance(value,INTEGER) and not isinstance(value,bool) and value>0 else k
        return cache[k]
    return resolve

def matches(value,option,resolver):
    name,aux=key(value);wanted=option.get('aux',0)
    if name==option['id'] and wanted in ('*',aux):return True
    return bool(resolver and resolver(name,aux)==resolver(option['id'],aux if wanted=='*' else wanted))

def plan(recipe,inventory,context,allow_partial=False,resolver=None,existing=None,max_transfer=False,max_stack=None,native_crafting=False):
    if not isinstance(native_crafting,bool):raise ValueError('invalid transfer capability')
    if context not in ('crafting_screen','inventory_screen') or (not native_crafting and not recipe['type'].endswith('/crafting_table')):
        raise ValueError('unsupported_station')
    if native_crafting and not all(slot.get('role','ingredient')=='ingredient' for slot in recipe['inputs']):raise ValueError('unsupported_recipe')
    if len(inventory)!=36 or recipe.get('grid') is None:raise ValueError('unsupported_recipe')
    if not isinstance(max_transfer,bool):raise ValueError('invalid maximum flag')
    grid=recipe['grid'];occupied=[i for i,v in enumerate(grid) if v is not None]
    if not occupied:raise ValueError('unsupported_recipe')
    width=3 if context=='crafting_screen' else 2;start=32 if width==3 else 28
    minx=min(i%3 for i in occupied);miny=min(i//3 for i in occupied);shapeless=bool(recipe.get('shapeless'))
    # Refuse stale/provider compressed layouts before any native inventory write.
    # Batch size belongs to max_transfer, never to a one-craft shapeless cell.
    if shapeless and any(recipe['grid_counts'][i]!=1 for i in occupied):
        raise ValueError('unsupported_recipe')
    if (shapeless and len(occupied)>width*width) or (not shapeless and (max(i%3 for i in occupied)-minx>=width or max(i//3 for i in occupied)-miny>=width)):
        raise ValueError('grid_too_small')
    layout=[(cell,start+ordinal if shapeless else start+(cell//3-miny)*width+cell%3-minx) for ordinal,cell in enumerate(occupied)]
    slots=list(range(start,start+width*width));existing=copy.deepcopy(existing or {});mapped=dict((slot,cell) for cell,slot in layout)
    for slot,value in existing.items():
        if key(value) is None:continue
        if slot not in mapped or not plain(value) or not any(matches(value,o,resolver) for o in recipe['inputs'][grid[mapped[slot]]]['items']):
            raise ValueError('grid_not_matching')
    def attempt(mult,partial):
        after=copy.deepcopy(inventory);targets={};reservations={};missing=[]
        for cell,slot in layout:
            ingredient=recipe['inputs'][grid[cell]];old=existing.get(slot);held=old['count'] if key(old) else 0
            desired=max(held,integer(recipe['grid_counts'][cell],1,64)*mult);needed=desired-held
            if needed==0:
                targets[slot]=copy.deepcopy(old);reservations[slot]=[];continue
            selected=None;best=[];available=0
            for option in ingredient['items']:
                candidates=[i for i,v in enumerate(after) if plain(v) and matches(v,option,resolver) and (not held or key(v)==key(old))]
                for identity in sorted(set(key(after[i]) for i in candidates)):
                    usable=[i for i in candidates if key(after[i])==identity];total=sum(after[i]['count'] for i in usable)
                    limit=max_stack(*identity) if max_stack else 64
                    if desired>limit:continue
                    if total>available:best=usable;available=total
                    if total>=needed:selected=usable;break
                if selected is not None:break
            if selected is None:
                if not partial:raise ValueError('missing_items')
                option=ingredient['items'][0]
                missing.append({'id':option['id'],'aux':option.get('aux',0),'count':needed-available,'cell':cell})
                if not best:
                    if held:targets[slot]=copy.deepcopy(old);reservations[slot]=[]
                    continue
                selected=best;needed=available
            target=copy.deepcopy(old if held else after[selected[0]]);target['count']=held+needed;targets[slot]=target
            remaining=needed;reservations[slot]=[]
            for i in selected:
                used=min(remaining,after[i]['count']);after[i]['count']-=used;remaining-=used;reservations[slot].append((i,used))
                if not remaining:break
        return {'before':copy.deepcopy(inventory),'after':after,'grid':targets,'reservations':reservations,'slots':slots,
                'missing':missing,'ui_before':existing,'sets':mult}
    if max_transfer:
        low=1;high=64;best=None
        while low<=high:
            mid=(low+high)//2
            try:trial=attempt(mid,False)
            except ValueError:high=mid-1
            else:best=trial;low=mid+1
        if best is not None:return best
    return attempt(1,allow_partial)

def execute(comp,player,recipe,context,max_transfer=False,native_crafting=False):
    try:
        inventory=comp.GetPlayerAllItems(0,True)
        slots=range(32,41) if context=='crafting_screen' else range(28,32)
        existing=dict((slot,comp.GetPlayerUIItem(player,slot,True)) for slot in slots)
        def limit(name,aux):
            try:return integer((comp.GetItemBasicInfo(name,aux) or {}).get('maxStackSize',64),1,64)
            except AttributeError:return 64
        p=plan(recipe,inventory,context,allow_partial=True,resolver=identity_resolver(comp),existing=existing,max_transfer=max_transfer,max_stack=limit,native_crafting=native_crafting)
        if not p['grid']:return {'ok':False,'code':'missing_items','diagnostic':{'nonempty_stacks':sum(key(v) is not None for v in inventory),'eligible_stacks':sum(plain(v) for v in inventory)}}
        for value in p['grid'].values():
            if value['count']>1:
                info=comp.GetItemBasicInfo(key(value)[0],key(value)[1])
                if not info or value['count']>info.get('maxStackSize',0):return {'ok':False,'code':'unsupported_count'}
        if not all(same(comp.GetPlayerUIItem(player,s,True),existing.get(s)) for s in p['slots']):return {'ok':False,'code':'grid_changed'}
        empty_slot=next((s for s in p['slots'] if key(existing.get(s)) is None),None)
        if empty_slot is not None and not comp.SetPlayerUIItem(player,empty_slot,None,False):return {'ok':False,'code':'container_closed'}
    except (ValueError,RuntimeError,AttributeError,TypeError) as error:return {'ok':False,'code':str(error)}
    changed=set(i for refs in p['reservations'].values() for i,n in refs)
    placed=set();attempted=set();debit_started=False
    try:
        current=comp.GetPlayerAllItems(0,True)
        if not all(same(current[i],p['before'][i]) for i in changed):return {'ok':False,'code':'inventory_changed'}
        debit_started=True
        comp.SetPlayerAllItems(dict(((0,i),p['after'][i]) for i in changed))
        actual=comp.GetPlayerAllItems(0,True)
        if not all(same(actual[i],p['after'][i]) for i in changed):raise ValueError('debit_failed')
        for slot in sorted(p['grid']):
            if same(p['grid'][slot],existing.get(slot)):continue
            if not same(comp.GetPlayerUIItem(player,slot,True),existing.get(slot)):raise ValueError('grid_changed')
            attempted.add(slot)
            if not comp.SetPlayerUIItem(player,slot,p['grid'][slot],False):raise ValueError('placement_failed')
            if not same(comp.GetPlayerUIItem(player,slot,True),p['grid'][slot]):raise ValueError('placement_not_confirmed')
            placed.add(slot)
        return {'ok':True,'code':'placed_partial' if p['missing'] else 'placed'}
    except (ValueError,RuntimeError,AttributeError,TypeError):
        if not debit_started:return {'ok':False,'code':'unchanged'}
        # Clear only our exact inserted stacks. Never overwrite changed native items.
        retained=set()
        for slot in attempted:
            try:
                current=comp.GetPlayerUIItem(player,slot,True)
                if same(current,p['grid'][slot]):
                    if not comp.SetPlayerUIItem(player,slot,existing.get(slot),False) or not same(comp.GetPlayerUIItem(player,slot,True),existing.get(slot)):retained.add(slot)
                elif same(current,existing.get(slot)):pass
                elif key(current) is not None or slot in placed:retained.add(slot)
            except (RuntimeError,AttributeError,TypeError):retained.add(slot)
        refunds={i:p['before'][i]['count']-p['after'][i]['count'] for i in changed}
        for slot in retained:
            for i,n in p['reservations'][slot]:refunds[i]-=n
        receipt={'targets':[]}
        for i in changed:
            target=copy.deepcopy(p['before'][i]);target['count']=p['after'][i]['count']+refunds[i]
            receipt['targets'].append({'slot':i,'expected':p['after'][i],'target':target})
        try:
            actual=comp.GetPlayerAllItems(0,True);restore={}
            for i in changed:
                if same(actual[i],p['after'][i]):
                    value=copy.deepcopy(p['before'][i]);value['count']=p['after'][i]['count']+refunds[i];restore[(0,i)]=value
                elif not same(actual[i],p['before'][i]):return {'ok':False,'code':'recovery_required','recovery':receipt}
            if restore:comp.SetPlayerAllItems(restore)
            actual=comp.GetPlayerAllItems(0,True)
            if any(not same(actual[i],v) for (pos,i),v in restore.items()):return {'ok':False,'code':'recovery_required','recovery':receipt}
            return {'ok':False,'code':'partial_in_grid' if retained else 'restored'}
        except (RuntimeError,AttributeError,TypeError):return {'ok':False,'code':'recovery_required','recovery':receipt}

def recover(comp,receipt):
    """Retry only exact known post-debit slots; never overwrite changed stacks."""
    from RecipeViewer.catalog import fields,sequence,identifier
    fields(receipt,('targets',),('targets',));targets=sequence(receipt['targets'],36)
    used=set()
    for row in targets:
        fields(row,('slot','expected','target'),('slot','expected','target'))
        slot=integer(row['slot'],0,35)
        if slot in used:raise ValueError('duplicate recovery slot')
        used.add(slot)
        expected=row['expected'];target=row['target']
        if not isinstance(expected,dict) or not isinstance(target,dict):raise ValueError('invalid recovery stack')
        identity=identifier(target.get('newItemName',target.get('itemName')))
        if identity!=expected.get('newItemName',expected.get('itemName')):raise ValueError('recovery identity changed')
        aux=integer(target.get('newAuxValue',target.get('auxValue',0)),0,32767)
        if aux!=integer(expected.get('newAuxValue',expected.get('auxValue',0)),0,32767):raise ValueError('recovery variant changed')
        integer(target.get('count'),0,64);integer(expected.get('count'),0,target['count'])
        if target['count'] and not plain(target):raise ValueError('complex recovery stack')
    inventory=comp.GetPlayerAllItems(0,True)
    for row in targets:
        slot=integer(row['slot'],0,35);target=row['target'];expected=row['expected']
        if not same(inventory[slot],target):
            if not same(inventory[slot],expected):return False
            comp.SetPlayerAllItems({(0,slot):target})
            if not same(comp.GetPlayerAllItems(0,True)[slot],target):return False
    return True

def save_recovery(factory,player,receipt):
    return factory.CreateExtraData(player).SetExtraData('recipe_viewer:transfer_refund',receipt or {},True)


def execute_machine_plan(backend,player,target,recipe,event,planned):
    """Invoke trusted content-mod writers only; retain uncertain persistent receipts."""
    from RecipeViewer.machine_transfer import state
    inventory=dict((i,(before,planned['inventory'][i])) for i,before in enumerate(planned['before_inventory']) if not same(before,planned['inventory'][i]))
    inputs=dict((i,(before,planned['inputs'][i])) for i,before in enumerate(planned['before_inputs']) if not same(before,planned['inputs'][i]))
    receipt={'recipe':recipe['id'],'request':event['request'],'target':copy.deepcopy(target),
             'inventory':copy.deepcopy(inventory),'inputs':copy.deepcopy(inputs),'phase':'prepared'}
    uncertain={'ok':False,'code':'recovery_required','missing_inputs':planned['missing_inputs']}
    current=state(backend,player,target)
    if current['slot_map']!=planned['slot_map'] or any(not same(current['inventory'][i],v[0]) for i,v in inventory.items()) or any(not same(current['inputs'][i],v[0]) for i,v in inputs.items()):
        return {'ok':False,'code':'state_changed','missing_inputs':[]}
    if backend.validate(player,target,copy.deepcopy(recipe),copy.deepcopy(event)) is not True:return {'ok':False,'code':'container_closed','missing_inputs':[]}
    if backend.store_recovery(player,target,receipt) is not True:return uncertain
    try:
        for i,pair in sorted(inventory.items()):
            if backend.write_inventory_slot(player,i,copy.deepcopy(pair[1])) is not True:raise ValueError('inventory write failed')
        current=state(backend,player,target)
        if any(not same(current['inventory'][i],v[1]) for i,v in inventory.items()):raise ValueError('inventory write not confirmed')
        if backend.validate(player,target,copy.deepcopy(recipe),copy.deepcopy(event)) is not True:raise ValueError('container closed')
        if current['slot_map']!=planned['slot_map'] or any(not same(current['inputs'][i],v[0]) for i,v in inputs.items()):raise ValueError('input changed')
        for i,pair in sorted(inputs.items()):
            if backend.write_input_slot(player,target,i,copy.deepcopy(pair[1])) is not True:raise ValueError('input write failed')
        current=state(backend,player,target)
        if any(not same(current['inputs'][i],v[1]) for i,v in inputs.items()) or any(not same(current['inventory'][i],v[1]) for i,v in inventory.items()):raise ValueError('final write not confirmed')
        if backend.validate(player,target,copy.deepcopy(recipe),copy.deepcopy(event)) is not True:raise ValueError('container closed after write')
        if backend.store_recovery(player,target,None) is not True:return uncertain
        return {'ok':True,'code':planned['code'],'missing_inputs':planned['missing_inputs']}
    except Exception:
        try:
            current=state(backend,player,target)
            if current['slot_map']!=planned['slot_map']:return uncertain
            for i,pair in sorted(inputs.items()):
                value=current['inputs'][i]
                if same(value,pair[0]):continue
                if not same(value,pair[1]):return uncertain
                backend.write_input_slot(player,target,i,copy.deepcopy(pair[0]))
            current=state(backend,player,target)
            if any(not same(current['inputs'][i],v[0]) for i,v in inputs.items()):return uncertain
            for i,pair in sorted(inventory.items()):
                value=current['inventory'][i]
                if same(value,pair[0]):continue
                if not same(value,pair[1]):return uncertain
                backend.write_inventory_slot(player,i,copy.deepcopy(pair[0]))
            current=state(backend,player,target)
            if any(not same(current['inventory'][i],v[0]) for i,v in inventory.items()):return uncertain
            if backend.store_recovery(player,target,None) is not True:return uncertain
            return {'ok':False,'code':'restored','missing_inputs':planned['missing_inputs']}
        except Exception:return uncertain
