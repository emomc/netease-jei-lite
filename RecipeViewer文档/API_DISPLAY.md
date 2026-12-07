# API 1.7 物品展示管理（基础能力自 1.6 加入）

2026-10-08 按当前实现复核。完整参考见 [API 1.7 开发文档](API_REFERENCE_ZH.md)，本页集中说明物品展示规则。

物品展示贡献和隐藏规则独立于配方目录，按提供方 owner 管理。它们只控制 JEI 右栏与搜索，不修改引擎物品、配方、库存或机器逻辑。服务端发布规则，客户端经现有目录传输验证后更新展示；初次加载和大目录更新仍需等待接收、验证与后台列表构建完成。

调用入口是 `serverApi.ImportModule('RecipeViewer.api')`，在服务端加载完成后使用。先检查 `module.get_api_version() >= (1, 6)`。不带 side/player_id 的基础调用最低要求 API 1.6；本机层和按玩家参数要求两端 API 1.7，可用 get_capabilities 核对 local_display_rules/player_display_rules。manifest 0.1.35 不单独证明已包含本次源码扩展。原 JEI 测试组件已完成本批次定向包同步，其他安装副本须核对实际版本，详见 部署记录（本地开发记录未公开）。

## 接口与返回值

| 模块函数 | 行为 |
| --- | --- |
| `add_display_items(owner, items, side='server', player_id=None)` | 增量补充物品；同 ID/aux 更新本 owner 的展示元数据 |
| `replace_display_items(owner, items, side='server', player_id=None)` | 整体替换本 owner 的补充清单，保留隐藏规则、配方与目录元数据 |
| `remove_display_items(owner, items, side='server', player_id=None)` | 撤回本 owner 匹配的补充贡献 |
| `hide_display_items(owner, items, side='server', player_id=None)` | 增加本 owner 的隐藏规则，遮住任何来源的匹配候选 |
| `show_display_items(owner, items, side='server', player_id=None)` | 撤销本 owner 匹配的隐藏规则 |
| `clear_display_rules(owner, side='server', player_id=None)` | 清除本 owner 的补充、物品/配方/分类隐藏规则，不删除提供方、分类或配方 |
| `get_display_rules(owner, side='server', player_id=None)` | 规则副本；客户端合并公共、已接收玩家层与本地层 |

写调用改变了数据返回 `True`，没有变化返回 `False`。未知 owner 的空操作不创建提供方；首次非空写入自动登记 owner，版本为 display-v1、标题为 owner。已有提供方保留原身份。clear 后自动创建的空提供方仍占用提供方名额；不再需要它时可以使用服务端 catalog.remove_provider(owner)，但这会同时删除该 owner 的其他目录数据。

坏数据或容量超限抛 `ContractError`，属于 `ValueError`；整次更新拒绝，原规则和目录保留。查看器未安装或所选侧系统不可用时写调用返回 False，get 返回 None。查看器已可用但 owner 不存在时，get 返回 `{'items': [], 'hidden': []}`。

同名七个方法也在服务端 `get_api('server', 1)` 返回的 catalog 上，get_display_rules 在 catalog 上只接收 owner。客户端 catalog 用于读取发布结果；模块默认 side='server' 写公共目录，side='client' 写本机展示层，
服务端 player_id 指定真实在线玩家时写该玩家私有层。客户端不能指定其他玩家，没有客户端登记服务器目录的 RPC。
get_local_display_rules(owner) 仅读本机层，get_player_display_rules(owner) 仅读已收到的玩家层；两者都是客户端模块函数。

## 输入规则

公共/按玩家 add/replace 接受列表或元组，每项可以为 ID 字符串，或 `{'id': ID, 'aux': 0, 'name': 名称, 'mod_name': 来源}`。aux 默认为 0，只允许 0–32767 整数；name 和 mod_name 可省略，默认使用 ID 和命名空间。名称仍可能被可用的客户端原生本地化覆盖。

remove/hide/show 接受 ID 字符串或 `{'id': ID, 'aux': 数值或'*'}`。**字符串表示整个 ID 的全部 aux；字典省略 aux 时仅表示 aux 0。** 不接受 name/mod_name、NBT、extraId、代码或任意表达式。选择器按 ID/aux 匹配其下所有本机 UID。API 1.7 本地 add/replace 另外支持 stack/subtype，须登记子类型回调；公共和按玩家数据仍拒绝 NBT。详见完整参考的 NBT 子类型章节。

公共/按玩家同一调用内重复 ID/aux 拒绝；本机子类型按 owner、ID、aux、UID 区分。跨调用相同数据可幂等登记。ID 遵循既有目录校验。公开规则禁止使用 recipe_viewer 命名空间的 owner，避免覆盖查看器内置提供方；物品 ID 本身可为原版或其他内容模组。

公共目录每个 owner 的补充条目和物品隐藏条目分别至多 16384 项，提供方总量仍为 32，整体目录仍受 8 MiB 限制。规则不计为配方，不占用 8192 条配方额度，但占用目录字节。修订号保持原配方 revision，不要求内容模组为规则更新增加配方 revision；查看器内部目录 serial 会变化并触发发布和缓存更新。

## 补充与撤回

```python
import server.extraServerApi as serverApi

module = serverApi.ImportModule('RecipeViewer.api')
if module is not None and module.get_api_version() >= (1, 6):
    module.add_display_items('example:gallery', [
        {'id': 'example:token', 'aux': 0, 'name': u'代币'},
        {'id': 'example:token', 'aux': 3, 'name': u'特殊代币'}])
    module.remove_display_items('example:gallery', [
        {'id': 'example:token', 'aux': 3}])
```

补充允许已经注册的非创造栏第三方物品和非技术原版物品进入展示候选，之后仍做原有子类型和别名归并。原版 air、屏障、命令方块等技术过滤继续生效；隐藏规则的优先级高于补充。未知 ID 不会被创建，图标不可用时继续按既有机制降级。

remove 只撤回本接口添加的贡献，不删除 `replace_catalog(..., items=...)` 元数据或配方引用。如果创造栏、目录、其他提供方或操作视图仍贡献同一 ID/aux，它仍可能显示；要主动从右栏遮住它应使用 hide。

## 隐藏与恢复

```python
# 沿用上面取得的服务端 module。
if module is not None and module.get_api_version() >= (1, 6):
    module.hide_display_items('example:gallery', ['example:internal_part'])
    module.hide_display_items('example:gallery', [
        {'id': 'example:token', 'aux': 3}])
    module.show_display_items('example:gallery', [
        {'id': 'example:token', 'aux': 3}])
    module.show_display_items('example:gallery', ['example:internal_part'])
```

多个 owner 的隐藏规则按并集生效。show 不会撤销其他 owner 的隐藏，也不会强行显示技术过滤项；若本 owner 同时登记了某 ID 的通配隐藏，恢复单个 aux 不会移除该通配规则，需要用 ID 字符串或 aux='*' 撤销。show 的 ID 字符串会移除该 owner 对该 ID 的所有匹配隐藏规则。

隐藏只影响右栏列表、分页及列表搜索，不删除目录元数据、分类、配方或用途索引。点击配方中被隐藏的材料仍能反查；`catalog.find_recipes`、find_uses、search_items 和 all_items 仍读取目录，不将列表隐藏误当成数据删除。

大列表和大隐藏清单沿用协作式构建：旧显示快照暂时保留，构建完成后原子替换；中途收到新规则会取消旧构建。清单变小时自动校正当前页码。公共规则随 owner 发布给该世界客户端；API 1.7 支持按玩家与本机规则，各层隐藏叠加，show 只撤销所选层本 owner 的规则。私有规则不跨世界自动保存。
私有普通规则跨 owner 合计至多 1024 项、256 KiB；本地 NBT 变体另至多 1024 项，仍与普通本地规则共享 256 KiB 总编码额度。

## 验证入口

源码入口为 [api.py](../behavior_pack/RecipeViewer/api.py)、[display.py](../behavior_pack/RecipeViewer/display.py)、[catalog.py](../behavior_pack/RecipeViewer/catalog.py)、[view.py](../behavior_pack/RecipeViewer/view.py)、[gallery_build.py](../behavior_pack/RecipeViewer/gallery_build.py) 和 [streaming.py](../behavior_pack/RecipeViewer/streaming.py)。[展示接口测试](../tests/test_display_api.py) 覆盖提供方隔离、坏数据拒绝、三种传输、搜索分页、隐藏物品反查、后台构建取消和实际 JSON UI fixture。主机检查不代替 PC 或 Android 实机验收。
