# -*- coding: utf-8 -*-
"""Read-only process diagrams; no item creation or predicted dynamic NBT."""
from RecipeViewer.catalog import INTEGER

# Mojang: Block of the Month: Composter, 2023-03-23. Only documented examples.
# None means the source confirms eligibility but does not provide a probability.
COMPOST={'beetroot_seeds':30,'hay_block':85,'glow_lichen':None,'azalea':None,
         'moss_block':None,'shroomlight':None,'nether_wart':None}

def build(metadata):
    from RecipeViewer.operations import row
    rows=[]
    for (name,aux),info in sorted(metadata.items()):
        item={'id':name,'aux':aux,'count':1,'probability':1};suffix=name.replace(':','_')+'_'+str(aux)
        duration=info.get('fuelDuration',0)
        if isinstance(duration,INTEGER+(float,)) and not isinstance(duration,bool) and 0<duration<1000000:
            fuel=row('fueling',[item],item,u'燃料',u'原生燃烧时长：'+str(duration)+u' 秒\n用于熔炉、高炉或烟熏炉。\n实际可烧炼数量取决于工作站和配方耗时。',suffix)
            fuel['outputs']=[];fuel['time']=duration;fuel['time_known']=True;rows.append(fuel)
        short=name.split(':',1)[1]
        if name.startswith('minecraft:') and short in COMPOST:
            chance=COMPOST[short]
            note=(u'每次投入增加一层的概率：'+str(chance)+u'%' if chance is not None else u'可用于堆肥；当前接口未提供成功率。')
            note+=u'\n多次投入，堆肥桶填满并成熟后取出骨粉。\n图示为完整过程，不是单个材料直接变成骨粉。'
            compost=row('composting',[item],{'id':'minecraft:bone_meal','aux':0,'count':1,'probability':1},u'堆肥过程',note,suffix)
            compost['example']=True;rows.append(compost)
        durability=info.get('maxDurability',0)
        if name.startswith('minecraft:') and isinstance(durability,INTEGER) and not isinstance(durability,bool) and durability>0:
            for station,title in (('anvil',u'铁砧 · 同类物品修复'),('grindstone',u'砂轮 · 同类物品修复')):
                repair=row(station,[item,item],item,title,u'将两件同类的受损物品放入输入槽。\n耐久、附魔保留与经验以原生预览为准。\n此图示不预测任意已有附魔的合并结果。','repair_'+suffix)
                repair['example']=True;rows.append(repair)
    # Target Bedrock recipe is tag-driven and has no fixed output identifier.
    groups={tag:[] for tag in ('minecraft:trim_templates','minecraft:trimmable_armors','minecraft:trim_materials')}
    for (name,aux),info in sorted(metadata.items()):
        for tag in groups:
            if tag in info.get('tags',[]):groups[tag].append({'id':name,'aux':aux})
    templates=groups['minecraft:trim_templates'];materials=groups['minecraft:trim_materials']
    if templates and materials:
        for base in groups['minecraft:trimmable_armors']:
            output=dict(base,count=1,probability=1)
            trim=row('smithing_trim',[templates[0],base,materials[0]],output,u'盔甲纹饰',
                u'模板＋护甲＋纹饰材料。\n模板和材料可轮换查看。\n底图为基础护甲；纹样与颜色在原生锻造台预览。',base['id'].replace(':','_')+'_'+str(base['aux']))
            trim['inputs'][0]['items']=templates;trim['inputs'][2]['items']=materials;trim['example']=True;rows.append(trim)
    return rows
