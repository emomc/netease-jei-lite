# -*- coding: utf-8 -*-
"""Conditional book-application diagrams from the loaded enchantment registry."""
import copy
from RecipeViewer.information import ENCHANT_IDS, enchant_name
from RecipeViewer.operations import row

SLOT_BITS={'armor_head':1,'armor_torso':2,'armor_feet':4,'armor_legs':8,'sword':16,'bow':32,
    'hoe':64,'shears':128,'flintsteel':256,'axe':512,'pickaxe':1024,'shovel':2048,'fishing_rod':4096,
    'carrot_stick':8192,'elytra':16384,'spear':32768,'trident':32768,'crossbow':65536,'shield':131072,
    'brush':2097152,'heavy_weapon':4194304,'mace':4194304,'all':4294967295,'g_armor':15,
    'g_tool':131520,'g_digging':3648}

def book_examples(value,info,enchants):
    mask=info.get('enchant_slot_type',0)
    if value['id']=='minecraft:book':mask=4294967295
    if not isinstance(mask,(int,type(1<<40))) or isinstance(mask,bool):return []
    result=[]
    for enchant in enchants:
        name=enchant_name(enchant.get('identifier',''))
        if name not in ENCHANT_IDS:continue
        slots=enchant.get('primary_slots',[])
        if not isinstance(slots,(list,tuple)) or not any(mask&SLOT_BITS.get(s,0) for s in slots):continue
        level=enchant.get('max_level',1)
        if not isinstance(level,int) or isinstance(level,bool) or not 1<=level<=10:continue
        for n in range(1,level+1):
            source=dict(value,count=1,probability=1)
            book={'id':'minecraft:enchanted_book','aux':0,'count':1,'probability':1,'enchantData':[(ENCHANT_IDS.index(name),n)]}
            output=copy.deepcopy(source);output['enchantData']=list(book['enchantData'])
            if value['id']=='minecraft:book':output['id']='minecraft:enchanted_book'
            example=row('anvil',[source,book],output,u'铁砧 · 附魔书应用',
                u'适用示例：基础物品没有已有附魔。\n费用、已有附魔冲突与操作惩罚以原生铁砧为准。',
                'book_'+value['id'].replace(':','_')+'_'+name+'_'+str(n))
            example['example']=True;result.append(example)
    return result
