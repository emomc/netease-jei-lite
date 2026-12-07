# API 1.7 接入接口与扩展

本页覆盖原缺项清单的全部接入接口与后半部分扩展。API 1.7 已完成原 JEI 测试组件的定向包同步，见 部署记录（本地开发记录未公开）。运行代码兼容网易 ModSDK Python 2.7；PC 和 Android 的实际效果按 [测试步骤](API_TESTING_ZH.md) 分别验收。API 1.6 调用保留，新字段要求两端查看器都支持 API 1.7。使用对应侧 ImportModule 可选发现 RecipeViewer.api，未安装时保留内容模组原玩法。

## 能力发现

`get_capabilities()` 返回独立字典，包含 api_version、features 和 limits，不要求 UI ready。标记说明代码支持该接口，不保证某台机器已登记适配器、材料充足或服务器已经批准。

features 包含 remove_container、invalidate_recipe_queries、recipe_visibility、remove_recipe_type、display_items、provider_layout、structured_missing_preview、partial_transfer_feedback、container_visibility_control、local_display_rules、player_display_rules、item_subtype_handlers、machine_transfer_backend 和 machine_transfer_capabilities。nbt_recipe_matching 与 nbt_transfer 显式为 False：展示身份可读取 NBT，共享配方匹配仍为 ID/aux，原生与共用填料仍只处理普通堆叠。

```python
module = serverApi.ImportModule('RecipeViewer.api')
if module is not None and hasattr(module, 'get_capabilities'):
    capabilities = module.get_capabilities()
    if capabilities['features']['recipe_visibility']:
        module.hide_recipes('example:filters', ['example:recipes/debug_recipe'])
```

limits 给出原目录限额，另有32个自定义容器、32个查询适配器、64个填料适配器、64个子类型适配器、64个共用机器后端、64名玩家的私有展示状态。私有规则合计至多1024项、262144字节，单个 NBT 栈至多16384字节。

## 容器注销与查询刷新

客户端 `remove_container(screen_definition)` 接收之前登记的完整 namespace.screen。成功返回 True，不存在或名称不匹配返回 False；非法路径与保留窗口拒绝。注销活动自定义容器时，移除 JEI 侧栏、中央层、隐藏控件配置和相关 UI 等待，保留原生机器窗口及其他容器。它不取消内容模组已经提交的库存事务，事务仍需内容模组确认容器状态。

客户端 `invalidate_recipe_queries(owner=None)` 使状态查询过期。指定 owner 时必须已登记适配器，不存在返回 False；省略 owner 更新当前活动查询。页面重新取得回调结果，保留已有物品列表缓存，不需要替换回调或制造库存事件。

```python
module = clientApi.ImportModule('RecipeViewer.api')
if module is not None and hasattr(module, 'invalidate_recipe_queries'):
    module.invalidate_recipe_queries('example:recipes')
    # 撤回模组窗口的接入，而不是每次关闭窗口都调用。
    module.remove_container('example_ui.mill_screen')
```

## 配方与分类控制

| 模块函数 | 行为 |
| --- | --- |
| `hide_recipes(owner, recipes, side='server', player_id=None)` | 登记配方 ID 隐藏规则 |
| `show_recipes(owner, recipes, side='server', player_id=None)` | 撤销该 owner 的匹配配方规则 |
| `hide_recipe_types(owner, types, side='server', player_id=None)` | 登记分类 ID 隐藏规则 |
| `show_recipe_types(owner, types, side='server', player_id=None)` | 撤销该 owner 的匹配分类规则 |
| `remove_recipe_type(owner, type_id, cascade=False)` | 服务端移除该提供方的目录分类 |

隐藏列表为合法 ID 字符串，重复或坏数据整次拒绝，可引用其他提供方的 ID，多个 owner 按并集生效。每 owner 配方隐藏至多8192项、分类隐藏至多2048项，仍受8MiB目录限制。get_display_rules 新增可选 recipes/types，clear_display_rules 同时清理这些规则。

隐藏覆盖分类列表、分类浏览、R/U、说明、动态查询和补查，不删除实际目录数据；find_recipes/find_uses 仍可读取。共享或服务端按玩家规则阻止对应查看器填料；客户端规则只控制本机入口，不能充当服务器交易鉴权。

remove_recipe_type 的 type_id 必须属于 owner。默认拒绝删除有关联配方的分类，cascade=True 才同时删其目录配方；不改变游戏配方表或物品元数据。其他分类和规则保留，不自动增加提供方 revision；后续 replace_catalog 仍按完整目录及更高修订号提交。

## 公共、本地与按玩家展示规则

原 add/replace/remove_display_items、hide/show_display_items 和 clear_display_rules 增加可选 side 与 player_id。默认 side='server' 且无 player_id 为公共世界目录；side='client' 为本机规则；side='server' 且 player_id 为当前 SDK 玩家 ID 时仅向其发布。客户端不能指定其他玩家。私有状态在卸载或离开时清理，不跨世界持久化。

只读私有请求采用 SDK 注入 __id__，不读取客户端声称的 player。分片、容量、计数和原子提交验证继续执行；私有通道拒绝分类、配方和普通目录 items，不接受 NBT、函数或客户端目录登记。

```python
# 服务端，只为真实 SDK 玩家准备规则。
module.add_display_items('example:guide', ['example:quest_token'], player_id=player_id)
module.hide_recipe_types('example:guide', ['example:recipes/locked'], player_id=player_id)

# 客户端，本地显示偏好。
client_module.hide_display_items('example:preferences', ['example:technical_part'], side='client')
client_module.clear_display_rules('example:preferences', side='client')
```

get_display_rules(owner, side='client') 返回该 owner 已收到的公共、按玩家和本地规则合并副本；get_local_display_rules(owner) 仅读本机，get_player_display_rules(owner) 仅读已收到的按玩家规则。服务端 get_display_rules(owner, player_id=...) 读取指定玩家规则。恢复只撤销所选范围里本 owner 的规则，不能强制绕过其他规则。

## NBT 子类型展示身份

客户端 `register_item_subtype_handler(owner, item_id, callback)` 登记可信本地身份函数。callback 接收独立的 id/aux/name/mod_name/stack，返回非空、至多160字符的稳定 UID。相同登记幂等，冲突要先 `remove_item_subtype_handler(owner, item_id)`；移除时撤回对应变体，其他物品保留。

只有 side='client' 的补充接受 stack。它须为实际栈的只读快照，ID/aux 与条目一致，count 为1–64整数；结构有界，拒绝函数、非有限数、大栈和过深结构。公共目录和按玩家通道继续拒绝它。

```python
def pot_subtype(row):
    # 内容模组读取的实际栈数据，不执行 extraId 中的表达式。
    return row['stack']['extraId']

module = clientApi.ImportModule('RecipeViewer.api')
if module is not None and hasattr(module, 'register_item_subtype_handler'):
    module.register_item_subtype_handler('example:variants', 'example:packed_pot', pot_subtype)
    module.add_display_items('example:variants', [{
        'id': 'example:packed_pot', 'name': u'携带厨锅',
        'stack': actual_item_stack}], side='client')
```

身份含 owner、ID、aux 和 UID，同 ID/aux 的不同 UID 不按图标、名称或原生渲染 ID 合并。返回的 subtype 已限定 owner；get_local_display_rules 的条目可交回 replace_display_items，subtype 必须仍与回调计算一致。

选中变体时，动态查询回调额外收到 subtype/stack；普通查询保持旧 ID/aux 形状。回调可据此生成允许的说明或配方，但应重新核对实际状态，展示快照不是库存或交易凭据。内容模组负责在栈变化时更新自己的本地清单。

原生 SetUiItem 按已有参数传入 userData 与附魔标记。锁定 SDK 明确灾厄旗帜和焰火之星等范围，任意 extraId/NBT 不自动获得专用图标；未知显示降级，列表身份与名称仍保留。ID/aux 的隐藏与撤回覆盖该范围全部 UID；单个变体通过替换完整本地清单撤回。

## 机器能力声明

transfer 新增可选 bool：supports_partial、supports_preview、supports_top_up。旧提供方省略时保留“未知”，不推断为 False。客户端 `get_recipe_transfer_capabilities(recipe_id, context)` 返回声明、contexts 和 available；提供方未声明的新增字段为 None。原生已有能力为 True，不能用这些新增元数据宣称内置能力不支持；supports_max 仍保留原来的可选控制。

available 不证明材料充足或执行成功。supports_preview=False 不调用本地预览。共用后端遵守 partial/top_up/max；内容模组自有后端也须遵守自身声明。

## 共用机器填料后端

| 函数 | 用途 |
| --- | --- |
| `register_machine_transfer_backend(owner, type_id, backend)` | 服务端登记可信本地后端，最多64项 |
| `remove_machine_transfer_backend(owner, type_id)` | 撤回后端，保留目录；不存在返回 False |
| `plan_machine_transfer(recipe, inventory, inputs, slot_map, max_transfer=False, allow_partial=True)` | 两侧均可用的纯规划，不写库存 |
| `execute_machine_transfer(owner, recipe_id, event, context, target=None, max_transfer=False, allow_partial=True)` | 内容模组服务端 handler 中执行，使用已提交目录与已登记后端 |

没有新增远程后端登记或执行 RPC，网络目录不含函数。内容模组继续用自己的客户端请求与服务端事件。backend 必须有以下七个真实方法：

| 方法 | 内容模组职责 |
| --- | --- |
| `validate(player, target, recipe, event)` | 严格 True 才继续；核对机器、维度、距离、活跃容器、会话、权限及真实启用配方 |
| `read_state(player, target)` | 返回 inventory、inputs、slot_map；inventory 为36格，inputs 为1–64格真实输入空间 |
| `stack_limit(item_id, aux)` | 实际定义的1–64堆叠上限 |
| `write_inventory_slot(player, slot, value)` | 写本次涉及的背包槽，严格 True；不覆盖全背包 |
| `write_input_slot(player, target, slot, value)` | 写实际输入槽，严格 True；不能把输出等空间冒充输入 |
| `load_recovery(player, target)` | 读本模组持久化未完成凭据，存在时阻止新填料 |
| `store_recovery(player, target, receipt)` | 可靠持久化并确认；None 为清理，生产实现不能只存内存 |

slot_map 与 recipe.inputs 等长，将输入索引映射到真实 inputs 槽，不是 layout 坐标；不得重复映射。只有 catalyst 可用 None，不放入机器。需填工具或容器时也须真实映射，未映射空间里存在物品拒绝，不覆盖错位或复杂栈。

规划支持替代物、ID/aux、数量、已有匹配输入和堆叠上限；普通请求允许部分填入，最大放置取完整份数。共用后端只移动普通堆叠，不制作、不生成产物、不移动 NBT/extraId/带实际耐久的复杂栈；特殊材料可以继续走内容模组自有后端。

event 来自内容模组实际服务端事件，须含 SDK 注入 __id__ 和正整数 request；客户端自称 player 不被采用。按玩家、owner、分类去重、限频与排忙；UI ticket 不替代鉴权。target 须由 validate 核实，不能从显示布局猜测真实机器。

```python
# 服务端加载完成，目录已登记为 provider 分类。
module.register_machine_transfer_backend('example:recipes', 'example:recipes/mill', mill_backend)

def on_mill_fill(event):
    result = module.execute_machine_transfer(
        'example:recipes', event['recipe'], event, 'mill_screen',
        target=event['machine'], max_transfer=False, allow_partial=True)
    # 用本模组真实服务端回执返回 result 和关联 UI ticket。
    return result
```

共用执行在首次写入前保存凭据，只扣涉及的来源槽、写规划输入并回读确认。失败先确认目标已恢复再返还来源，不用旧全背包快照覆盖其他物品；无法确认时保留凭据并返回 recovery_required，不在重连后自动赠回材料。框架不能赋予引擎多次写入原子性。

结果 ok/code/missing_inputs 由内容模组真实回执确认后映射给 complete_recipe_transfer：placed_partial 成功用 True/placed_partial；placed 或 already_loaded 成功用 True/unavailable；缺料失败用 False/missing_items；恢复未确认用 False/recovery_required；其他失败用 False/unavailable。内部 code 不可全部原样传入只接受固定反馈码的 UI 接口，旧 UI ticket 失效时不要重发库存事务。

注册后端不会自动改造现有厨锅，它的旧适配继续运行。新增或迁移机器必须实现并验收七个真实方法，仅提供目录、名字或坐标不能实现机器执行。

## 核对入口

源码见 [api.py](../behavior_pack/RecipeViewer/api.py)、[capabilities.py](../behavior_pack/RecipeViewer/capabilities.py)、[overlays.py](../behavior_pack/RecipeViewer/overlays.py)、[machine_transfer.py](../behavior_pack/RecipeViewer/machine_transfer.py) 和 [transfer.py](../behavior_pack/RecipeViewer/transfer.py)。场景见 [接入接口测试](../tests/test_api_completion.py)、[展示层测试](../tests/test_display_overlays.py)、[机器后端测试](../tests/test_machine_backend.py)。真实库存、UI、网络和图像效果仍须 PC/Android 验收。
