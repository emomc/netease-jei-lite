# JEI API 1.7 完整开发文档

文档版本：1.7。实现复核日期：2026 年 10 月 8 日。

本文面向网易版 Minecraft 内容模组开发者，说明配方查看器 `RecipeViewer.api` 的完整接入契约。运行脚本使用 Python 2.7 与网易 ModSDK。它采用 JEI 的查询与展示设计，不能直接使用 Java JEI 的插件接口。

API 版本与附加包 manifest 版本是不同概念。接入时以 `get_api_version()` 和 `get_capabilities()` 为准。使用新增字段时，服务端与客户端查看器都应支持相应版本。

## 目录

1. [功能边界与自动处理](#功能边界与自动处理)
2. [发现接口与版本协商](#发现接口与版本协商)
3. [提供方与配方目录](#提供方与配方目录)
4. [数据结构](#数据结构)
5. [目录查询](#目录查询)
6. [物品与配方显示规则](#物品与配方显示规则)
7. [自定义配方布局](#自定义配方布局)
8. [窗口与容器](#窗口与容器)
9. [说明页与动态查询](#说明页与动态查询)
10. [NBT 子类型展示身份](#nbt-子类型展示身份)
11. [填料能力与客户端接口](#填料能力与客户端接口)
12. [自定义机器共用后端](#自定义机器共用后端)
13. [能力报告与容量](#能力报告与容量)
14. [生命周期与错误处理](#生命周期与错误处理)
15. [排序数据扩展](#排序数据扩展)
16. [兼容性与已知限制](#兼容性与已知限制)
17. [接入验收清单](#接入验收清单)
18. [高级目录方法](#高级目录方法)
19. [完整签名索引](#完整签名索引)

## 功能边界与自动处理

JEI 负责发现、登记、检索和展示配方，以及提供填料入口。游戏物品注册、真实配方、机器加工、消耗规则和产物生成由引擎或内容模组负责。

| 需求 | 自动完成的部分 | 内容模组需要提供的部分 |
| --- | --- | --- |
| 普通物品列表 | 读取各命名空间创造栏 ID、名称与可用图标，应用默认技术状态过滤 | 正常注册物品及创造栏；通常无需 API |
| 模组物品排序 | 按模组集中；自动发现的物品按已缓存 SDK 分类／类型归组，显式提供方顺序保留 | 精确保留原生创造分组时，在构建流程接入一次通用导出命令；复用已有配置，不维护第二份排序表，见[排序数据扩展](#排序数据扩展) |
| 标准工作站配方 | 自动查询工作台、熔炉、切石机、高炉、烟熏炉、营火、灵魂营火 | 按引擎标准注册配方；通常无需 API |
| 搜索、分页、R/U | 名称、ID、模组筛选、配方和用途查询、替代材料轮换 | 无需重复实现检索 UI |
| 私有机器配方 | 登记后建立分类、输入和产物反查 | 从实际启用的玩法数据发布目录 |
| 材料角色、耗时、经验、概率 | 按已取得的数据展示 | 引擎未提供的信息须显式声明 |
| 自定义布局 | 绑定槽位、图像、提示和交互，超出布局能力时使用通用页面 | 分类 layout 与本地资源纹理 |
| 物品补充、隐藏与恢复 | 应用规则、更新列表和搜索 | 调用显示规则接口 |
| 私有状态与 NBT 身份 | 保留本机变体、调用状态查询适配器 | 真实栈快照、稳定 UID 和查询回调 |
| 原生 2×2／3×3 填料 | 现有普通材料匹配、数量规划、写入与回读恢复 | 使用内置分类，或为自定义分类显式声明 native_crafting |
| 自定义机器填料 | 按钮、预览、回执；可选共用规划与执行 | 真实容器、鉴权、读写及持久化适配器 |

自动发现以创造栏 ID、已知查询种子和按需补查为范围，不等于枚举全部引擎配方。私有脚本配方、任意 NBT 组合和未被发现的特殊产物不会自动补齐。酿造、锻造、制图以及动态原生操作另有有限适配，不能套用七类标准工作站的自动覆盖承诺。

附魔选项和铁砧／砂轮操作视图属于原生状态与会话信息，不是任意组合的完整配方表。显示侧栏也不代表该工作站支持填料。

## 发现接口与版本协商

下文 `rv` 表示 `RecipeViewer.api` 模块，`catalog` 表示 `get_api()` 返回的目录对象。

服务端在 `LoadServerAddonScriptsAfter` 后接入，客户端使用对应客户端 SDK，在脚本加载完成后接入；打开 UI 还需等待 UI ready。不要在内容模组模块顶层硬导入查看器。

```python
# 内容模组服务端加载完成回调内
import server.extraServerApi as serverApi

rv = serverApi.ImportModule('RecipeViewer.api')
catalog = rv.get_api('server', 1) if rv is not None else None
if catalog is not None:
    version = rv.get_api_version()  # (1, 7)
    capabilities = rv.get_capabilities()
```

客户端使用 `client.extraClientApi.ImportModule('RecipeViewer.api')` 与 `get_api('client', 1)`。side 是本地调用侧的选择，不是跨端执行通道；客户端要发布服务器规则，必须走内容模组自己的服务端逻辑。

| 模块函数 | 返回与约束 |
| --- | --- |
| `get_api_version()` | 当前为 `(1, 7)` |
| `get_capabilities()` | 独立能力与容量字典；不证明某台机器可执行 |
| `get_api(side='server', required_major=1)` | 对应目录对象；系统不存在或主版本不兼容返回 None；side 为 server/client |

没有查看器时 ImportModule 可能返回 None。模块存在也不代表对应系统或目录已准备好。带新增字段的提供方应先协商版本；未知字段会被拒绝，不会自动忽略。

| 最低 API | 能力 |
| --- | --- |
| 1.0 | 提供方、分类、整体目录替换与查询 |
| 1.1 | 一次调用登记 register_recipes |
| 1.2 | 分类布局、经验字段、分类定义替换 |
| 1.3 | 自定义容器登记与扩大后的目录容量 |
| 1.4 | 填料声明、客户端请求适配器与回执 |
| 1.5 | 说明页与本地状态查询 |
| 1.6 | 独立物品展示规则 |
| 1.7 | 容器注销、查询刷新、分类控制、能力报告、私有规则、NBT 身份及共用机器后端 |

## 提供方与配方目录

### 一次调用登记

```python
# 接上面的服务端发现代码；example 中的物品须由内容模组自行注册。
if catalog is not None:
    rv.register_recipes('example:mill', [{
        'id': 'example:mill/flour',
        'inputs': ['minecraft:wheat'],
        'outputs': ['example:flour'],
        'time': 5}], title=u'磨坊', icon={'id': 'example:mill'})
```

`rv.register_recipes(owner, recipes, title=None, icon=None, revision=None, items=())` 自动准备提供方及 `owner + '/default'` 分类。输入／输出允许 ID 字符串简写。省略配方 id 时按内容生成稳定 ID；内容变化会改变自动 ID，需要持久引用时自行指定 id。

每次调用替换该 owner 的整份配方和目录物品元数据，不是逐条追加。省略 revision 时自动递增，相同内容不更新；失败保留旧目录。已有分类标题或图标冲突时不会隐式改写，应使用 replace_recipe_type 或完整登记流程。

### 多分类登记

```python
if catalog is not None:
    catalog.register_provider('example:recipes', '1.0', 1, u'示例模组')
    catalog.register_recipe_type('example:recipes', {
        'id': 'example:recipes/mill', 'title': u'磨坊',
        'icon': {'id': 'example:mill'}, 'description': u'小麦加工'})
    catalog.replace_catalog('example:recipes', 1, [{
        'id': 'example:recipes/flour', 'type': 'example:recipes/mill',
        'inputs': [{'role': 'ingredient', 'count': 3,
                    'items': [{'id': 'minecraft:wheat'}]}],
        'outputs': [{'id': 'example:flour', 'count': 2}],
        'time': 5, 'conditions': [u'机器运转中']}],
        items=[{'id': 'example:flour', 'name': u'面粉', 'mod_name': u'示例模组'}])
```

下列为 `catalog` 方法。公开发布在服务端进行，客户端目录用于读取已接收的结果。

| 方法 | 行为 |
| --- | --- |
| `register_provider(owner, version, api_major=1, title=None)` | 新登记 True；完全一致 False；身份冲突拒绝 |
| `register_recipe_type(owner, definition)` | 新分类 True；相同定义 False；同 ID 冲突拒绝 |
| `replace_recipe_type(owner, definition)` | 整体替换分类，保留配方；不存在则登记；相同定义 False |
| `remove_recipe_type(owner, type_id, cascade=False)` | 不存在 False；有关联配方时默认拒绝，cascade=True 才连同目录配方删除 |
| `replace_catalog(owner, revision, recipes, items=())` | 原子替换该提供方完整配方和目录元数据 |
| `register_recipes(owner, recipes, title=None, icon=None, revision=None, items=())` | 与模块便捷登记一致 |
| `remove_provider(owner)` | 删除该目录对象中的提供方、分类、配方、元数据与展示规则；不存在 False |

模块也提供 `rv.remove_recipe_type(owner, type_id, cascade=False)`，路由到服务端目录。

revision 为0–2147483647整数。更高修订可替换；相同修订且内容相同返回 False；旧修订、相同修订不同内容拒绝。删除分类和更改显示规则不自动提高配方 revision，后续完整目录更新仍应提高它。

提供方version为非空文本，至多64字符，title至多256字符。分类登记、替换、删除以及replace_catalog都要求owner已登记；删除分类的“不存在False”指该已登记owner下的分类不存在。

分类定义是整体替换：更新 layout 时要带上需保留的 icon、description、transfer 等字段。改变提供方 version/title 身份时先移除再登记，期间该提供方不可用。不要每帧发布目录。

这些操作只更改 JEI 数据，不调用引擎的物品或配方注册／删除接口。删除服务器提供方也不自动注销内容模组客户端的回调或所有私有规则，应分别清理。

## 数据结构

### ID 与所有权

ID 通常为小写 `namespace:path`，至多160字符，允许字母、数字、下划线、点、斜线和连字符。当前兼容例外仅有 minecraft:muttonRaw、minecraft:muttonCooked。

owner 如 `example:recipes`；其配方和分类必须以 `example:recipes/` 开头。物品可以引用原版或其他模组。展示规则的 owner 不得使用保留的 recipe_viewer 命名空间；建议为显示策略另设 `example:display`，避免自动创建的展示提供方与配方提供方身份冲突。

### 分类定义

| 字段 | 约束 |
| --- | --- |
| id | 必填，属于 owner 的分类 ID |
| title | 必填，至多256字符 |
| icon | 可选，物品 id/aux 字典 |
| description | 可选，至多256字符，默认空字符串 |
| layout | 可选，声明式布局，见后文 |
| transfer | 可选，填料声明，见后文 |

### 配方

| 字段 | 约束与默认值 |
| --- | --- |
| id、type | 完整接口必填；归属同一 owner，type 已登记 |
| inputs | 必填，1–12个输入槽 |
| outputs | 必填，1–8个输出槽 |
| time | 有限秒数0–86400，默认0，只影响展示 |
| time_known | bool，默认True；未知时传False，显示耗时由引擎决定 |
| conditions | 至多16条，每条至多256字符 |
| note | 至多1024字符，默认空字符串 |
| experience | 可选，有限数值0–1000000 |
| grid | 可选，恰好9项，输入槽索引或None，按3×3从左上到右下排列 |
| grid_counts | 可选，恰好9个非负整数；空格必须0，按输入索引汇总必须等于对应 count |
| shapeless | bool，默认False；配合 grid 使用 |
| information | 可选bool，True表示说明页 |
| title | 可选，至多160字符；说明页省略时采用分类标题 |

grid_counts 省略时，每个非空格默认1。一个输入槽可出现在多个 grid 位置，其总数量必须与该输入 count 一致。shapeless/grid_counts 应与 grid 一起使用；单独提供不会建立合成格。

### 输入、输出与元数据

```python
input_slot = {
    'role': 'ingredient', 'count': 3,
    'items': [{'id': 'minecraft:wheat', 'aux': 0},
              {'id': 'example:flour', 'aux': 0}]}
output_slot = {'id': 'example:bread', 'aux': 0, 'count': 1, 'probability': 1}
item_metadata = {'id': 'example:bread', 'aux': 0, 'name': u'面包', 'mod_name': u'示例模组'}
```

| 结构 | 字段与语义 |
| --- | --- |
| 输入槽 | items必填，1–64个替代材料；role默认ingredient，另有tool/container/catalyst；count默认1 |
| 输入物品 | id必填，aux默认0，允许0–32767或 `'*'` |
| 输出物品 | id必填；aux默认0且必须为具体整数；count默认1；probability默认1、范围0–1 |
| 目录元数据 | id/aux/name/mod_name；aux必须具体；名称缺省为ID，模组名缺省为命名空间 |

数量为1–1000000整数，bool不当作数值。输入 items 表示“任选其一”；多个输入槽表示同时需要。标签由提供方展开为有限列表，不传表达式，不展开替代项笛卡尔积。

物品元数据name和mod_name各至多256字符。

工具损耗、容器消耗与返还、催化条件须以条件／说明明确；返还物可列作输出，但角色本身不执行玩法。物品名称可能被可用的原生本地化覆盖，身份不按名称合并。

未知字段直接拒绝。普通目录文本不允许控制字符或换行；说明可拆入 conditions 或用连续文本。传入和公开查询返回的数据分离，修改返回副本不会修改原目录。

## 目录查询

下列是 `catalog` 的读取方法，读取已提交目录。显示掩码、玩家私有层和动态回调不是这些查询的过滤依据；浏览 UI 会另行应用它们。

| 方法 | 返回 |
| --- | --- |
| `find_recipes(query)` | 以产物匹配的配方列表副本 |
| `find_uses(query)` | 以输入匹配的配方列表副本，包含工具／容器／催化剂关联 |
| `search_items(query='', mod=None, offset=0, limit=100)` | 物品元数据分页副本；limit为1–100，offset为0–1000000 |
| `matching_items(query='', mod=None)` | 相同搜索规则下的全部结果，注意大目录开销 |
| `all_items()` | 所有目录物品元数据副本 |
| `describe_item(query)` | 接收id/aux字典；未知条目以ID名称降级 |
| `recipe_type(type_id)` | 分类副本，不存在为None |
| `recipe_types()` | 全部分类副本列表 |
| `populated_types()` | 有已提交配方的分类ID集合 |
| `recipes_for_type(type_id)` | 分类配方列表副本，不存在为[] |
| `is_recipe_visible(recipe)` | 对带id/type的配方字典检查该目录的显式隐藏规则；不验证配方存在，也不代表可填料 |
| `export_snapshot()` | 当前目录完整副本，结构为 api 与 providers |

find_recipes/find_uses 的字符串 query 匹配该 ID 全部 aux；`{'id': ID, 'aux': 3}` 精确匹配，省略aux为0，aux='*'匹配全部。搜索按名称和ID不区分大小写，空格分词取交集，`@来源`匹配命名空间或mod_name；mod参数严格按ID命名空间筛选。搜索文本和mod至多128字符。

```python
recipes = catalog.find_recipes('example:flour')
uses = catalog.find_uses({'id': 'minecraft:wheat', 'aux': 0})
page = catalog.search_items('@example 面粉', offset=0, limit=20)
```

## 物品与配方显示规则

### 范围

| 参数 | 调用侧与作用域 |
| --- | --- |
| side='server'，不传player_id | 服务端公共目录，面向该世界客户端 |
| side='client'，不传player_id | 当前客户端本地层 |
| side='server'，player_id=SDK玩家ID | 仅向该实际在线玩家下发 |

客户端不能通过player_id操作其他玩家。side不会替代内容模组的跨端请求与服务器逻辑。公共隐藏、玩家层隐藏与本地隐藏叠加，添加条目不能覆盖其他层的隐藏。

### 物品规则函数

| 模块函数 | 行为 |
| --- | --- |
| `add_display_items(owner, items, side='server', player_id=None)` | 增量补充；同ID/aux更新本owner元数据，本地变体还区分UID |
| `replace_display_items(owner, items, side='server', player_id=None)` | 整体替换本owner补充清单，保留其隐藏规则及配方 |
| `remove_display_items(owner, items, side='server', player_id=None)` | 撤回本owner匹配的补充贡献 |
| `hide_display_items(owner, items, side='server', player_id=None)` | 隐藏匹配展示条目，不删除配方或游戏物品 |
| `show_display_items(owner, items, side='server', player_id=None)` | 撤销所选作用域内本owner的匹配隐藏规则 |
| `clear_display_rules(owner, side='server', player_id=None)` | 清除本owner的物品贡献及物品／配方／分类隐藏规则 |
| `get_display_rules(owner, side='server', player_id=None)` | 独立规则副本；客户端返回该owner已接收公共、玩家及本地层的合并数据 |
| `get_local_display_rules(owner)` | 客户端，仅取本机层 |
| `get_player_display_rules(owner)` | 客户端，仅取已收到的服务器按玩家层 |

add/replace 接受ID字符串或id/aux/name/mod_name字典，字符串代表aux=0。remove/hide/show 接受字符串或id/aux选择器，**此处字符串代表该ID全部aux**，字典省略aux代表0，aux='*'代表全部。相同调用内重复项拒绝。

写调用变化成功为True，无变化为False；对应系统不可用时为False。读调用系统不可用为None，owner不存在时通常为 `{'items': [], 'hidden': []}`。首次非空公共写入可自动登记展示提供方，身份为version='display-v1'、title=owner；clear不删除提供方名额。

remove不删除创造栏、其他提供方或配方关联贡献，所以撤回后可能仍显示；主动隐藏应使用hide。show只撤销本owner规则，其他owner仍隐藏时不会强制显示。需要恢复通配隐藏时使用ID字符串或aux='*'。

补充允许非创造栏第三方物品和非技术原版物品进入候选；原版技术过滤及既有身份归并继续生效。未知物品只会降级显示，接口不会创建它。

### 配方和分类规则函数

| 模块函数 | 行为 |
| --- | --- |
| `hide_recipes(owner, recipes, side='server', player_id=None)` | 增加配方ID隐藏 |
| `show_recipes(owner, recipes, side='server', player_id=None)` | 撤销本owner配方ID隐藏 |
| `hide_recipe_types(owner, types, side='server', player_id=None)` | 增加分类ID隐藏 |
| `show_recipe_types(owner, types, side='server', player_id=None)` | 撤销本owner分类ID隐藏 |

recipes/types为合法ID字符串列表，可引用其他提供方的ID。规则影响分类浏览、R/U、说明页、动态查询和补查结果；公共及服务端玩家规则也阻止对应查看器填料请求。本地规则不是服务器交易权限。规则不会移除真实配方，目录读取方法仍能返回被隐藏的数据。

规则副本包含 items、hidden，以及有值时的 recipes/types。客户端合并读取用于诊断，不应不加区分地当作本地层写回；精确修改本机层先用get_local_display_rules。

```python
# 服务端公共规则
rv.add_display_items('example:display', [{'id': 'example:token', 'name': u'代币'}])
rv.hide_recipes('example:display', ['example:recipes/debug'])
rv.show_recipes('example:display', ['example:recipes/debug'])

# 服务端，只对当前在线玩家生效
rv.hide_display_items('example:display', ['example:token'], player_id=player_id)

# 客户端自己的规则；client_rv通过客户端ImportModule取得
client_rv.hide_display_items('example:preferences', ['example:technical'], side='client')
client_rv.clear_display_rules('example:preferences', side='client')
```

catalog也有上述add/replace/remove/hide/show/clear/get、hide/show_recipes、hide/show_recipe_types方法，参数去掉side/player_id，仅影响该目录对象。要操作本机层或服务器玩家层，应使用模块函数。数据随目录异步下发，大列表在后台构建后提交，不保证调用当帧立刻出现在UI。

## 自定义配方布局

layout是分类定义的一部分，不是可执行UI脚本，也不定义真实机器库存槽。

| layout字段 | 约束 |
| --- | --- |
| size | 必填 `[宽,高]`；宽18–164，高18–96，整数 |
| slots | 必填，1–20个槽位声明 |
| background | 可选，本地纹理裁切 |
| images | 0–8个装饰或提示图片 |
| hidden_roles | 可选，仅允许 `['catalyst']` |
| center_outputs | bool，默认False，实际产物在已声明的产物区域内居中 |

| 槽位字段 | 约束 |
| --- | --- |
| role | ingredient/tool/container/catalyst/output |
| index | **同角色内序号**，从0开始；输入角色0–11，产物0–7 |
| position | 必填 `[x,y]`，整数，位于画布内 |
| size | 默认 `[18,18]`，每边16–26，必须完全落在画布内 |
| background | 可选纹理 |
| chance_background | 可选，用于非100%概率产物 |

纹理结构包含texture、uv_size和可选uv（默认[0,0]）。texture为textures/下的小写本地资源路径，不带扩展名，不接受URL、绝对路径、空段或路径跳转。每个UV坐标及裁切终点不超过4096，uv_size各边为1–4096。

图片在纹理结构上增加必填position/size，可选tooltip（256字符）、metric（time/experience）和animation_seconds（0.1–60有限秒数）。经验为0时不显示经验图示；动画为横向循环揭示，不改变完整提示区域。

```python
definition = catalog.recipe_type('example:recipes/mill')
definition['layout'] = {
    'size': [80, 36],
    'slots': [
        {'role': 'ingredient', 'index': 0, 'position': [0, 9]},
        {'role': 'output', 'index': 0, 'position': [62, 9]}],
    'images': []}
catalog.replace_recipe_type('example:recipes', definition)
```

所有实际食材、工具、容器和产物必须绑定；扩展配方超出布局能力时回到通用页面，不静默省略。重复显示同一输出不代表额外产量。紧凑布局可复用每页两条配方展示。资源纹理由内容模组自己的资源包提供。

## 窗口与容器

| 模块函数 | 调用侧与返回 |
| --- | --- |
| `open_viewer(item=None, mode='recipes', context=None)` | 客户端；成功打开或更新已有页为True；未ready、系统不存在或其他菜单占焦点时False |
| `register_container(screen_definition, hide_when_visible=None)` | 客户端；登记自己的原生容器画布，成功True；同定义重复可为True |
| `remove_container(screen_definition)` | 客户端；移除完整匹配登记为True，不存在False |

open_viewer的mode为recipes/uses，item可用ID或id/aux字典。本地子类型导航可传浏览条目。context是路由值，不能凭字符串抢占其他原生菜单；容器内入口通常使用已登记画布的侧栏。UI ready和目录准备完成是两个状态。

screen_definition必须为小写namespace.screen，短窗口名不能与其他登记冲突，内置窗口保留。hide_when_visible是已有控件相对路径，只含字母、数字、下划线与分隔斜线；可见时隐藏该宿主的JEI层，恢复时保留浏览状态。
重复登记同一画布可更新非空hide_when_visible；省略或传None会保留旧配置，不会清除。需要清除时先remove_container，再不带该参数重新登记。

注销活动容器会移除JEI层、隐藏配置及关联UI等待，保留原生窗口与其他容器。它不取消内容模组已经发出的服务器事务；服务器仍须核对实际容器。

```python
client_rv.register_container('example_ui.mill_screen',
                             hide_when_visible='main_panel/recipe_book')
# 内容模组撤回这项接入时调用
client_rv.remove_container('example_ui.mill_screen')
```

内置侧栏支持背包、工作台、熔炉、高炉、烟熏炉、酿造、铁砧、附魔、切石、锻造、制图、砂轮、织布机、大小箱子、木桶、漏斗、投掷器和发射器。原生填料仍只支持2×2／3×3。

## 说明页与动态查询

说明页使用普通配方结构，设置information=True、title与note，仍需非空输入输出建立查询关联。它不创建物品。information本身不会撤销所属分类的transfer声明，说明页应使用独立且不带transfer的分类。

| 模块函数 | 行为 |
| --- | --- |
| `register_recipe_query_handler(owner, callback)` | 客户端；同回调重复False，新回调可以替换该owner旧回调 |
| `remove_recipe_query_handler(owner)` | 客户端；删除成功True，不存在False |
| `invalidate_recipe_queries(owner=None)` | 客户端；主动刷新活动状态查询，无相应适配器False |

callback签名为 `(item, mode)`，mode为recipes/uses。普通item含id/aux；选中本地子类型时增加subtype及可用stack。参数与返回结果均分离，返回至多32条完整配方结构，空结果返回[]。

登记回调时只校验owner格式和回调契约，不要求目录已经到达；真正执行查询时owner必须存在于当前目录，使用其已登记类型和所属配方ID；不能覆盖已提交配方ID。产物或输入必须匹配本次目标，不匹配／重复项跳过；结构错误、异常、超限会隔离本次回调结果。动态数据不写回公共目录或反向索引，也不能直接成为已提交配方的填料请求。

```python
def query_current_state(item, mode):
    # 读取本机真实状态，返回该owner的完整配方字典。
    return []

client_rv.register_recipe_query_handler('example:recipes', query_current_state)
# 机器状态变化时主动调用
client_rv.invalidate_recipe_queries('example:recipes')
```

库存变化会使查询过期。指定owner的主动刷新会检查该owner是否已登记；当前实现使活动查询整体过期，因此其他已登记回调也可能重新读取。物品列表缓存可以继续使用。回调应快速、只读，不把显示结果当成库存或权限凭据。

## NBT 子类型展示身份

| 模块函数 | 行为 |
| --- | --- |
| `register_item_subtype_handler(owner, item_id, callback)` | 客户端；登记可信本地UID函数；相同登记False，冲突须先移除 |
| `remove_item_subtype_handler(owner, item_id)` | 客户端；只允许匹配owner移除；同时撤回该物品已登记的本地变体 |

callback接收包含id/aux/name/mod_name/stack的独立副本，返回非空、最多160字符的稳定UID。相同内容应返回相同UID；不要使用随机值或时间戳。每个item_id同时只能有一个身份适配器。

本地add/replace_display_items允许附加stack与可选subtype。stack是实际物品快照，newItemName/itemName与条目id一致，newAuxValue/auxValue与aux一致，count为1–64。允许有界数据：嵌套深度不超过8，每层对象或数组最多128项，总ASCII JSON不超过16384字节；禁止函数和非有限数。公共及服务器按玩家目录不接受stack。

```python
def subtype_uid(item):
    # 示例约定：真实栈extraId是至多160字符的稳定状态键。
    return item['stack']['extraId']

client_rv.register_item_subtype_handler('example:variants', 'example:charged_item', subtype_uid)
client_rv.add_display_items('example:variants', [{
    'id': 'example:charged_item', 'name': u'充能物品',
    'stack': actual_item_snapshot}], side='client')
```

最终身份包含owner、ID、aux及UID。同ID/aux的不同UID不因同名、同图标或同原生渲染ID合并。读取结果的subtype已限定owner；get_local_display_rules中的条目可以交回replace_display_items，提供的subtype必须与当前回调结果一致。

ID/aux选择器覆盖范围内全部UID，单个变体可通过替换完整本地清单撤回。栈变化后由内容模组更新清单，不会自动遍历所有可能NBT实例。世界卸载时本地数据与回调清理。

查看器可把userData及附魔标记传给原生SetUiItem。锁定SDK明确支持灾厄旗帜、焰火之星等情形，不保证任意extraId/NBT都有专用图像。NBT展示身份不扩展公共配方匹配格式，也不授予复杂栈填料能力。

## 填料能力与客户端接口

### 类型声明

| transfer字段 | 约束与默认 |
| --- | --- |
| handler | 必填：native_crafting或provider |
| contexts | 1–8个唯一上下文；native默认背包和工作台，provider必须提供非空列表 |
| supports_max | bool；native默认True，provider默认False |
| supports_partial | 可选bool；provider省略为未知 |
| supports_preview | 可选bool；False时不调用提供方预览回调 |
| supports_top_up | 可选bool；provider省略为未知 |

native_crafting只接受inventory_screen/crafting_screen，需grid及合法grid_counts，全部输入角色为ingredient。新增partial/preview/top_up字段在native模式只能省略或为True，不能用元数据宣称内置能力不支持。

provider上下文可以是合法短名、namespace.screen或命名空间ID；应与实际调用上下文完全一致，登记的原生画布通常以短名路由。上下文不等于容器权限。

```python
definition = catalog.recipe_type('example:recipes/mill')
definition['transfer'] = {
    'handler': 'provider', 'contexts': ['mill_screen'],
    'supports_max': False, 'supports_partial': True,
    'supports_preview': True, 'supports_top_up': True}
catalog.replace_recipe_type('example:recipes', definition)
```

### 客户端函数

| 模块函数 | 返回与作用 |
| --- | --- |
| `register_recipe_transfer_handler(owner, type_id, request, preview=None)` | 登记本地请求与预览；同一组回调False，冲突先移除 |
| `remove_recipe_transfer_handler(owner, type_id)` | 移除成功True，不存在False |
| `can_transfer(recipe_id, context)` | 当前有能力绑定及所需适配器为True，不代表材料充足 |
| `get_recipe_transfer_capabilities(recipe_id, context)` | 能力副本或None；补充available和新增标记，未声明的provider标记为None |
| `request_recipe_transfer(recipe_id, context, max_transfer=False)` | True仅表示请求被接受，实际结果异步确认 |
| `complete_recipe_transfer(owner, request, ok, code='unavailable')` | 用真实服务器回执完成UI等待；不执行库存写入 |

原生内置工作台具有默认填料能力，普通点击请求一份、Shift请求最大完整份数，可补足匹配输入及部分填入。代码直接调用request_recipe_transfer默认max_transfer=False，不自动读取Shift。

can_transfer和request_recipe_transfer遇到非法配方ID返回False；get_recipe_transfer_capabilities会校验ID，非法值可抛ValueError。后者的available也不代表服务器已确认当前容器或库存。

自定义分类必须声明能力；名称像工作台、拥有grid或登记侧栏都不能单独启用执行。自定义机器没有本地适配器时不显示对应「＋」。

### 请求与预览回调

request签名：`request(recipe_id, context, maximum, ticket)`。严格返回True表示接受；False或异常释放等待。ticket仅关联UI，不是服务器事务认证。等待约5秒超时后释放，不能通过重发库存事务来修复旧ticket。

preview签名：`preview(recipe_id, context)`，返回至多512字符单行文本，或 `{'text': 文本, 'missing_inputs': [索引]}`。missing_inputs是完整recipe.inputs的总列表索引，从0开始，**不是layout的同角色序号**。JEI映射到实际显示槽，悬停「＋」时画红底，移开或切页时清除。

```python
def request_fill(recipe_id, context, maximum, ticket):
    # 在此通过内容模组自己的客户端系统发送服务器请求。
    # target来自真实活动机器；为事务维护独立request/nonce。
    # 仅在确实接受或发出请求后返回True。
    return False  # 接入原型，尚未连接机器。

def preview_fill(recipe_id, context):
    return {'text': u'缺少第二种材料，可放入已有材料', 'missing_inputs': [1]}

client_rv.register_recipe_transfer_handler(
    'example:recipes', 'example:recipes/mill', request_fill, preview_fill)
```

只有该配方确有inputs[1]时，上面的预览索引才合法。适配器应缓存真实材料视图；没有可靠快照时显示“核对中”，不要虚构缺料。预览不会被当作可执行材料参数。

### UI完成回执

ok必须为bool，request为原ticket，owner须匹配当前待处理请求。仅接受下列code：

| 组合 | 含义与UI行为 |
| --- | --- |
| True / unavailable | 实际成功；同一页面、配方、容器仍匹配时关闭当前查询层 |
| True / placed_partial | 实际部分填入成功；关闭查询层并提示仍缺料 |
| False / missing_items | 缺料失败，保留页面 |
| False / container_closed | 容器条件失效，保留页面并提示 |
| False / recovery_required | 库存状态待核对，保留页面 |
| False / unavailable | 其他不可用情形，保留页面 |

旧接口的False/placed_partial也按已实际写入兼容处理，新接入应传True。过期、重复、错误owner的票号返回False，旧回执不会关闭新页面。available、请求接受和执行成功是三个不同状态。

## 自定义机器共用后端

### 公共函数

| 模块函数 | 作用 |
| --- | --- |
| `register_machine_transfer_backend(owner, type_id, backend)` | 服务端登记本地后端对象；相同对象重复False，冲突须先移除 |
| `remove_machine_transfer_backend(owner, type_id)` | 服务端撤回后端，保留目录；不存在False |
| `plan_machine_transfer(recipe, inventory, inputs, slot_map, max_transfer=False, allow_partial=True)` | 纯规划；两侧可用，不调用机器或写库存 |
| `execute_machine_transfer(owner, recipe_id, event, context, target=None, max_transfer=False, allow_partial=True)` | 服务端按已提交配方、声明与已登记后端执行 |

共用后端不新增远程登记／执行后端的RPC。内容模组使用自己的服务端事件调用execute；查看器原生RPC不会从目录执行提供方函数。请求适配器、后端对象和显示目录分别登记。

event须包含SDK注入的__id__及正整数request（1–2147483647）。仅接受当前真实玩家；按玩家、owner、分类检查单调请求号、忙状态及至少0.25秒间隔。target为内容模组的数据描述，编码至多4096字节，权限与真实位置由validate核实。

### 后端对象的七个方法

| 方法签名 | 必须满足的契约 |
| --- | --- |
| `validate(player, target, recipe, event)` | 严格True才继续；检查真实机器、维度、距离、活跃容器、会话、权限、实际启用配方 |
| `read_state(player, target)` | 返回独立状态字典，恰有inventory、inputs、slot_map，至多131072字节 |
| `stack_limit(item_id, aux)` | 实际物品堆叠上限，整数1–64 |
| `write_inventory_slot(player, slot, value)` | 仅写指定背包槽，成功严格True；不可替换整个背包 |
| `write_input_slot(player, target, slot, value)` | 仅写真实输入槽，成功严格True；不可把输出或其他空间冒充输入 |
| `load_recovery(player, target)` | 读取未完成恢复凭据；存在则阻止新填料 |
| `store_recovery(player, target, receipt)` | 可靠持久化并严格返回True；None表示清理，生产实现不能仅存内存 |

```python
machine_state = {
    'inventory': [None] * 36,
    'inputs': [None, None],
    'slot_map': [0, 1]}
plain_stack = {'newItemName': 'minecraft:wheat', 'newAuxValue': 0, 'count': 3}
machine_state['inventory'][0] = plain_stack
```

inventory恰36格，inputs为1–64格真实输入空间。slot_map与recipe.inputs等长，把每个输入索引映射到真实inputs槽；不可重复，只有catalyst可为None。未映射输入空间有物品时拒绝。

共用规划的每个实际输入count限1–64，不能把目录允许的更大展示数量直接视为单槽可填数量。共用后端按精确ID/aux及输入通配aux匹配，不承诺原生别名的自动转换。

普通栈可采用newItemName/newAuxValue或itemName/auxValue，count为1–64；空格用None或引擎的合法空栈。非空extraId、附魔、自定义提示、实际durability和非中性userData不参与共用填料。它不会自动实施工具损耗、容器返还或制作逻辑。

纯规划使用副本，按输入和背包顺序选择材料；没有已有输入时优先取首先匹配的替代物，不承诺复杂替代组合的全局最优解。公开纯规划默认以64为堆叠上限，真实执行会调用backend.stack_limit，因此预览不能代替最终规划。max_transfer=True只取完整份数；supports_partial=False会禁用共用执行的部分放置，supports_top_up=False拒绝已有输入。

### 结果与恢复

结果包含ok、code、missing_inputs；成功且确有材料移动的纯规划还包含inventory、inputs、before_inventory、before_inputs、slot_map，均为规划副本。execute仅返回执行结果，不把这些数组交给客户端作为写入凭据。

| code | 含义 |
| --- | --- |
| placed | 已确认放入材料 |
| placed_partial | 已确认部分放入，missing_inputs为仍缺的输入索引 |
| already_loaded | 当前输入已满足本次要求，没有新移动 |
| missing_items | 材料不足且本次未执行放置 |
| grid_not_matching | 目标错位、冲突或复杂输入 |
| stack_limit | 规划超过实际堆叠容量 |
| state_changed | 规划后回读状态与预期不一致，未开始本次写入 |
| container_closed | 写入前容器条件失效 |
| restored | 写入失败后本次涉及槽位已恢复 |
| recovery_required | 恢复或持久化状态无法确认，保留凭据并阻止新请求 |
| unavailable | 其他不满足前提、限频、重复请求、后端缺失或异常 |

纯规划要求规范化配方与合法数组，参数错误可抛ValueError等异常；execute在其执行边界捕获异常并返回失败。检查ok，不要仅凭某个code或回调已经执行就认定成功。

执行在首次写入前保存凭据，扣来源槽、写目标槽并回读确认。失败先确认目标恢复，才返还来源；不能确认则保留凭据，不覆盖其他槽，不在重连后自动赠回物品。引擎多步写入不是原子事务。

```python
# 服务端，backend由内容模组实现上述七个方法。
rv.register_machine_transfer_backend('example:recipes', 'example:recipes/mill', backend)

def handle_fill(event):
    # event来自本内容模组真正的服务器事件，__id__由SDK注入。
    return rv.execute_machine_transfer(
        'example:recipes', event['recipe_id'], event, 'mill_screen',
        target=event['target'], max_transfer=event.get('maximum', False),
        allow_partial=True)

def ui_feedback(result):
    if result['ok']:
        return True, 'placed_partial' if result['code'] == 'placed_partial' else 'unavailable'
    if result['code'] == 'recovery_required':
        return False, 'recovery_required'
    if result['code'] == 'missing_items':
        return False, 'missing_items'
    if result['code'] == 'container_closed':
        return False, 'container_closed'
    return False, 'unavailable'
```

通过内容模组真实服务器回执把结果送回对应客户端，再将ui_feedback结果传给complete_recipe_transfer。UI ticket和事务request应分别管理。不要直接把全部共用后端code原样传给UI接口，也不要因ticket过期重发已执行的事务。

## 能力报告与容量

get_capabilities返回三部分：api_version为(1,7)，features为布尔字典，limits为数值字典。每次返回独立对象。

| features键 | 当前值 |
| --- | --- |
| remove_container、invalidate_recipe_queries、recipe_visibility、remove_recipe_type | True |
| display_items、provider_layout、structured_missing_preview、partial_transfer_feedback | True |
| container_visibility_control、local_display_rules、player_display_rules | True |
| item_subtype_handlers、machine_transfer_backend、machine_transfer_capabilities | True |
| nbt_recipe_matching、nbt_transfer | False |

| limits键 | 当前值 |
| --- | --- |
| providers | 32，包含内置及自动登记的提供方 |
| recipes | 8192，所有提供方共享总额度 |
| items_per_provider | 16384 |
| snapshot_bytes | 8388608，即8MiB规范化ASCII JSON |
| types_per_provider | 64 |
| custom_containers | 32 |
| query_handlers | 32 |
| transfer_handlers | 64 |
| private_display_bytes | 262144，即256KiB |
| private_display_rules | 1024 |
| subtype_handlers | 64 |
| machine_backends | 64 |
| subtype_stack_bytes | 16384 |
| display_players | 64 |

补充限制：每个公共owner的补充项与物品隐藏项各至多16384；配方隐藏8192、分类隐藏2048。私有普通规则跨owner合计1024；本地NBT变体另外至多1024，且本地普通目录与变体编码合计仍受256KiB限制。一次本地add/replace输入列表最多1024项。自动发现至多16384个创造栏ID、131072个查询任务。布局等更小限额以对应结构为准。

这些是拒绝上限，不是推荐的单帧调用量。重复调用登记、每帧重新读取整个背包或发布目录会增加负担，应仅在内容或状态发生变化时更新。

## 生命周期与错误处理

推荐顺序：加载完成 → 可选发现 → 协商能力 → 服务端提供方和类型 → 完整目录 → 客户端容器／查询／填料／子类型接入 → 等待UI与数据可用。

加载画面期间已可准备物品目录、名称和列表缓存；实际 UI 创建/图标绘制仍需 UI ready。
服务器尚未发送的配方、迟到的物品信息和后续动态注册仍会更新，打开页面不代表目录已完整。
当前上架兼容包不再自行写入 recipe_viewer_*.jsonl 或 _coverage.jsonl；诊断使用限额内存记录，
已有引擎控制台错误仍保留。内存诊断不是公开稳定 API，也不跨会话持久保存。

典型清理包括remove_recipe_query_handler、remove_recipe_transfer_handler、remove_item_subtype_handler、remove_container、remove_machine_transfer_backend，以及各作用域clear_display_rules。停用整个内容提供方时，再由服务端remove_provider。不要把注销显示入口当作取消已经提交的库存事务。

登记和结构验证通常抛ContractError，它继承ValueError；读取或便捷入口在系统不存在时按表返回None/False。回调异常会按相应查询或填料契约隔离；后端execute返回失败，未确认恢复应保留凭据。大目录、分片或新版本数据验证完成前保留旧有效状态。

```python
try:
    changed = rv.add_display_items('example:display', [{'id': 'example:token'}])
except ValueError as error:
    # 记录本提供方错误，保留自身玩法；不要清空其他提供方。
    print('JEI display registration failed: ' + str(error))
```

server/client参数不能取代权限校验；本地回调是受信任的模组代码，目录与网络只是数据。真实玩家身份、机器位置、距离、维度、会话和实际配方必须在内容模组服务端确认。

## 排序数据扩展

### 是否需要额外接入

普通物品显示与 SDK 类型归组无需额外接入。要精确保留模组自己的创造分类、分组与组内位置，
需要在构建流程中接入一次排序数据导出，并将生成的 JSON 随资源包发布。
这不要求作者再给 JEI 排一遍物品：后续继续维护已有创造配置，构建时重新导出即可；
不要另建第二份需要逐件维护的排序列表。未接入导出的模组继续使用 SDK 归组回退，
不能保证与其原生创造栏完全同序。

### 推荐接入：通用转换工具

`tools/export_creative_catalog.py` 是 **Python 3 构建工具**，不在游戏中运行。
它只依赖标准库，不要求导入 RecipeViewer 或内容模组脚本；游戏运行脚本仍使用 Python 2.7。
从查看器工程目录执行下列命令，也可把该单个脚本复制到内容模组自己的 tools 目录：

```powershell
# 默认只读预览，检查输入、输出路径及警告
python tools/export_creative_catalog.py --project-root "D:/MyMod"

# 原有内容生成器完成后，生成排序元数据
python tools/export_creative_catalog.py --project-root "D:/MyMod" --write

# 发布前或 CI 中检查生成文件是否漏更新；有差异则失败退出
python tools/export_creative_catalog.py --project-root "D:/MyMod" --check
```

一次性接入指把 --write 命令加入原有构建流程；它仍需在后续构建中执行。
生成文件位于 `resource_pack/modconfigs/recipe_viewer_creative/<namespace>.json`，
默认按命名空间拆分，并随内容模组资源包发布。不需要调用新的 Python 排序登记接口。
导出只负责工程内生成物重建，不执行包同步，不访问 Minecraft／Studio 运行目录或世界。

| 参数 | 说明 |
| --- | --- |
| `--project-root PATH` | 必填，内容模组工程目录 |
| `--behavior-pack BP`、`--resource-pack RP` | 可选，工程内包目录名称；默认 behavior_pack／resource_pack |
| `--namespace NAME` | 可选，只导出该命名空间；可重复指定；省略时自动拆分全部可导出命名空间 |
| `--write` | 显式生成工程内排序 JSON；省略时只读预览 |
| `--check` | 只检查是否与当前配置一致；与 --write 互斥 |
| `--report PATH` | 可选，保存来源 SHA256、警告及输出清单 |

工具读取 netease_tab、netease_group、物品／方块定义，以及可用的 menu_category／item_catalog
显式数据，保留分类、组内顺序和 aux，过滤明确隐藏的状态。
启用 sort_by_identifier 的分页，按“分组首项 ID／未分组物品 ID”排列外层，组内列表不重排。
行为包／资源包分类矛盾、重复或未知引用、容量超限、越界路径、来源漂移及并发导出会停止，
不会通过猜测物品名称补出顺序。

多个配置文件之间的引擎注册顺序没有已核对保证，工具采用稳定文件顺序并报告警告。
完全由脚本生成的私有菜单、未声明分类或缺少明确位置规则的条目，不能从 JSON 恢复精确顺序，
仍保留 SDK 回退。详细规则、失败处理与构建用法见[通用转换工具说明](CREATIVE_EXPORT.md)。

### 排序元数据格式

排序位置不通过上述Python显示规则登记。需要复现内容模组原生创造分组时，可在资源包提供 `modconfigs/recipe_viewer_creative/<namespace>.json`：

```json
{
  "format_version": 1,
  "categories": [{
    "name": "example",
    "groups": [{
      "group_name": "itemGroup.name.example.tools",
      "icon": "example:wooden_tool",
      "list": ["example:wooden_tool", "example:iron_tool", {"id": "example:colored_tool", "aux": 3}]
    }]
  }]
}
```

数组顺序提供分类、组及组内位置；icon可省略。list支持ID、namespace:item:aux或id/aux字典，只能声明本文件命名空间的物品。每命名空间最多128分类、每分类256组、合计1024组／16384栈；所有模组位置合计32768栈，每生命周期最多探测128个命名空间。

它只提供排序，不增加物品、不覆盖隐藏、不修改游戏创造栏。未发布时可按已缓存SDK分类／类型归组，再使用既有顺序；不能保证还原所有第三方原生分组。重复栈、越界及未知字段拒绝。

## 兼容性与已知限制

1. 标准配方可自动发现，但没有“任意模组全配方枚举”保证。动态机器必须自己发布真实数据。
2. NBT UID用于展示；公共配方的任意NBT／流体匹配、自动枚举全部实例、通用NBT图像和复杂栈共用填料均不在当前支持范围。
3. 私有规则不跨世界持久化，没有单UID独立掩码；逐个变体可用完整本地清单替换管理。
4. 模组必须提供真实机器读写、鉴权及持久化；只登记名字、布局或transfer不能自动接管机器。
5. **当前共用执行的复杂栈限制**：背包里即使是非目标槽的复杂栈，也可能令execute_machine_transfer返回state_changed且不写入。例如无关槽存在非空extraId。复杂物品混合背包应视为当前接入限制，不能仅凭规划成功认为可执行；可继续使用内容模组自己的机器后端。
6. 能力标记描述支持范围；回调登记、按钮出现、请求接受和实际成功必须分别判断。工作台与机器实际行为仍须在目标客户端验证。

## 接入验收清单

- 用两侧get_api_version确认版本；打开、搜索、翻页、R/U和材料反查正常。
- 注册、更新、隐藏、恢复和清理自己的目录；坏数据不会污染旧目录或其他owner。
- 两个客户端验证按玩家规则与本地规则隔离；反复更新后能收到最终状态。
- 同ID/aux不同UID保持独立，变体更新与撤回正确；真实NBT读取与人工快照测试分别记录。
- 自定义容器注销只移除JEI层；真实容器仍可用。
- 真机器检查材料齐全、缺料、最大放置、已有输入、异物、关闭窗口、重复请求、写失败和重连凭据。逐项核对物品守恒，不只看成功提示。

主机契约测试与文件哈希不能替代PC／Android的真实UI、网络与库存验收。若需要示例测试入口，可参照同仓库的 [测试步骤](API_TESTING_ZH.md) 与 [可选测试提供方](../examples/api17_probe.py)。

## 高级目录方法

下列无下划线方法也存在于目录对象，但属于本地工具／接收层能力；普通提供方应优先使用前文发布接口，不应通过它们覆盖共享或客户端权威目录。

| 方法 | 契约 |
| --- | --- |
| `get_api_version()` | 与模块版本一致 |
| `set_display_names(names)` | 替换本目录本地化名称覆盖表；键为ID或(id,aux)，值为文本；不进入export_snapshot；无显式返回值 |
| `import_snapshot(snapshot)` | 验证并整体导入本目录快照；变化True，相同False；失败保留原目录 |
| `import_snapshot_steps(snapshot, consume=False)` | 可迭代的分步导入，迭代至结束才完成提交；consume=True会消费输入列表，不保留调用者原结构；没有逐提供方部分提交承诺 |

不要调用以下内部实现作为稳定API：下划线开头的属性／方法、内部rv_*事件、Browser或Screen私有状态、内部库存写入函数、模组系统字段。机器后端和客户端适配器始终通过本文件的公开入口注册。


## 完整签名索引

以下索引用于快速核对调用位置。模块函数以 rv 调用，目录方法以 catalog 调用；作用域与副作用以正文为准。

### 模块入口

```text
rv.get_api_version()
rv.get_capabilities()
rv.get_api(side='server', required_major=1)
rv.open_viewer(item=None, mode='recipes', context=None)
rv.register_recipe_transfer_handler(owner, type_id, request, preview=None)
rv.register_recipe_query_handler(owner, callback)
rv.remove_recipe_query_handler(owner)
rv.remove_recipe_transfer_handler(owner, type_id)
rv.can_transfer(recipe_id, context)
rv.request_recipe_transfer(recipe_id, context, max_transfer=False)
rv.complete_recipe_transfer(owner, request, ok, code='unavailable')
rv.register_container(screen_definition, hide_when_visible=None)
rv.register_recipes(owner, recipes, title=None, icon=None, revision=None, items=())
rv.add_display_items(owner, items, side='server', player_id=None)
rv.replace_display_items(owner, items, side='server', player_id=None)
rv.remove_display_items(owner, items, side='server', player_id=None)
rv.hide_display_items(owner, items, side='server', player_id=None)
rv.show_display_items(owner, items, side='server', player_id=None)
rv.clear_display_rules(owner, side='server', player_id=None)
rv.get_display_rules(owner, side='server', player_id=None)
rv.hide_recipes(owner, recipes, side='server', player_id=None)
rv.show_recipes(owner, recipes, side='server', player_id=None)
rv.hide_recipe_types(owner, types, side='server', player_id=None)
rv.show_recipe_types(owner, types, side='server', player_id=None)
rv.remove_recipe_type(owner, type_id, cascade=False)
rv.remove_container(screen_definition)
rv.invalidate_recipe_queries(owner=None)
rv.register_machine_transfer_backend(owner, type_id, backend)
rv.remove_machine_transfer_backend(owner, type_id)
rv.execute_machine_transfer(owner, recipe_id, event, context, target=None, max_transfer=False, allow_partial=True)
rv.plan_machine_transfer(recipe, inventory, inputs, slot_map, max_transfer=False, allow_partial=True)
rv.get_recipe_transfer_capabilities(recipe_id, context)
rv.register_item_subtype_handler(owner, item_id, callback)
rv.remove_item_subtype_handler(owner, item_id)
rv.get_player_display_rules(owner)
rv.get_local_display_rules(owner)
```

### 目录对象

```text
catalog.get_api_version()
catalog.add_display_items(owner, items)
catalog.replace_display_items(owner, items)
catalog.remove_display_items(owner, items)
catalog.hide_display_items(owner, items)
catalog.show_display_items(owner, items)
catalog.clear_display_rules(owner)
catalog.get_display_rules(owner)
catalog.hide_recipes(owner, recipes)
catalog.show_recipes(owner, recipes)
catalog.hide_recipe_types(owner, types)
catalog.show_recipe_types(owner, types)
catalog.is_recipe_visible(recipe)
catalog.register_provider(owner, version, api_major=1, title=None)
catalog.register_recipe_type(owner, definition)
catalog.replace_recipe_type(owner, definition)
catalog.remove_recipe_type(owner, type_id, cascade=False)
catalog.replace_catalog(owner, revision, recipes, items=())
catalog.register_recipes(owner, recipes, title=None, icon=None, revision=None, items=())
catalog.remove_provider(owner)
catalog.set_display_names(names)
catalog.search_items(query='', mod=None, offset=0, limit=100)
catalog.matching_items(query='', mod=None)
catalog.all_items()
catalog.describe_item(query)
catalog.find_recipes(query)
catalog.find_uses(query)
catalog.recipe_type(type_id)
catalog.recipe_types()
catalog.populated_types()
catalog.recipes_for_type(type_id)
catalog.export_snapshot()
catalog.import_snapshot(snapshot)
catalog.import_snapshot_steps(snapshot, consume=False)
```
