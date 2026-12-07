# 网易 JEI API 接入指南

完整对外参考见 [JEI API 1.7 完整开发文档](API_REFERENCE_ZH.md)。本页保留项目接入概览与历史状态。

适用日期：2026 年 10 月 7 日。当前工作区源码公开 API 为 **1.7**，新增接口见 [API 1.7 接入与扩展](API_EXTENSIONS_ZH.md)。双包 manifest 仍为 **0.1.35**；原 JEI 测试组件已完成 API 1.7 定向包同步，具体操作和实机观察点见 [测试步骤](API_TESTING_ZH.md)。运行代码使用网易 ModSDK Python 2.7，工具及测试使用 Python 3，目标 PC 构建 3.9.0.401155、最低引擎版本 1.21.0。历史部署见 包同步记录（本地开发记录未公开）。

面向其他内容模组的开发者：标准注册的物品与配方优先由 JEI 自动读取；引擎无法描述的机器、说明和状态由内容模组通过 API 提供。JEI 负责登记、检索和展示，实际玩法配方、机器加工、扣料及产物生成仍由引擎或内容模组负责。

此处是本项目的 Python 接口，不能直接调用 Java JEI 的插件接口。`RecipeViewer.api` 是模块入口；下文 `module` 表示该模块，`catalog` 表示 `module.get_api(...)` 返回的目录对象。

## 自动处理和 API 接入对照

| 功能或需求 | JEI 自动完成的部分 | 内容模组需要做的部分 |
| --- | --- | --- |
| 普通物品出现在右栏 | 读取 `GetLoadItems(False)` 的各命名空间创造栏 ID，读取可用名称和图标，过滤技术状态物品 | 按引擎标准注册物品并加入创造栏；通常无需 API |
| 模组物品排序 | 自动发现的物品按已有 SDK 分类/类型归组；显式物品顺序保留 | 要复现原生组内位置，在资源包发布 [创造分组数据](CREATIVE_EXPORT.md)；不用修改查看器核心 |
| 主动补充右栏物品 | 按提供方登记后刷新列表、搜索和分页，保留既有物品身份归并 | API 1.6 的 add_display_items 或 replace_display_items；不能创建游戏物品 |
| 主动隐藏或删除右栏物品 | 应用提供方隐藏规则，保留配方和用途索引 | remove_display_items 撤回自己的补充；hide_display_items 隐藏任意来源，show_display_items 撤销自己的隐藏 |
| 工作台和熔炉配方 | 通过 SDK 查询实际启用的配方并建立反查索引 | 按引擎标准注册配方；通常无需 API |
| 切石机、高炉、烟熏炉、营火、灵魂营火配方 | 与工作台、熔炉合计七类标准工作站，针对发现的物品查询 | 按标准工作站注册；通常无需 API |
| 配方和用途查询 | 按 ID 与 aux 查产物及输入；浏览时对七类标准工作站进行有界按需补查 | 特殊机器必须先提供目录；JEI 不读取任意脚本私有配方表 |
| 搜索与翻页 | 名称、ID、`@模组` 筛选，分类、分页、材料替代项、点击反查及 R/U 等交互 | 不需要为每种配方重复编写检索 UI |
| 工具、容器、概率、耗时、条件 | 对已取得的数据统一显示 | 标准 SDK 未返回的语义要通过目录的角色和字段明确声明 |
| 未进创造栏的物品和第三方 aux 变体 | 可能从已知配方或补查目标取得关联信息；不保证完整发现或出现在默认右栏 | 通过目录明确登记 ID/aux 及相关配方；登记不能绕过右栏技术状态过滤 |
| 私有机器配方，例如磨坊、厨锅、砧板 | 登记后自动提供配方、用途、分类及通用页面 | 服务端调用 `register_recipes`，或登记提供方、类型并 `replace_catalog` |
| 自定义分类标题、图标与说明 | 按分类声明绘制 | 使用 `register_recipe_type`；修改已有分类使用 `replace_recipe_type` |
| 自定义机器配方布局 | 根据声明绑定槽位、纹理、耗时和经验提示，复用已有交互 | 在分类 `layout` 中配置；纹理由内容模组资源包提供 |
| 原生容器内的物品侧栏 | 对内置容器自动挂载查询 UI | 普通内置窗口无需登记；自己的窗口使用客户端 `register_container` |
| 展开机器自己的配方书时隐藏 JEI | 根据指定控件可见性隐藏侧栏与中央查询层，恢复浏览状态 | `register_container` 设置 `hide_when_visible` |
| 普通说明页，例如物品使用说明 | 自动显示文字，纳入关联物品的配方和用途查询 | 服务端发布 `information=True`、`title`、`note` 的目录条目 |
| 依赖背包或物品实例状态的查询 | 调用本机适配器，验证结果并加入当前浏览结果 | 客户端注册 `register_recipe_query_handler`，自己读取真实状态 |
| 原生工作台的「＋」填料 | 内置工作台支持普通点击、Shift 最大放置、匹配材料补充及缺料反馈；只移动已有材料 | 使用内置分类无需额外接入；第三方分类必须声明 `native_crafting` 并提供合法合成格 |
| 私有机器的「＋」填料 | 显示入口、调用适配器、展示预览及处理 UI 回执 | 服务端分类声明 `provider`；客户端登记填料适配器；内容模组自行实现和验证服务端库存事务 |
| 修改真正的合成配方、加工规则或产物 | API 更新 JEI 展示目录 | 修改内容模组或引擎的玩法数据；JEI API 不改游戏配方注册表 |

自动读取的前提是 SDK 能返回该配方。读取范围由创造栏 ID、已有查询种子和按需补查构成，不能等同于全部游戏配方。普通内容模组不需要硬依赖 JEI；特殊机器的接入也可以保持可选。

## 自动能力的范围

标准发现不会从其他模组磁盘文件中扫描任意 JSON 或 Python 配方。没有读到配方时，JEI 不会用演示配方填补结果。未知耗时、容器返还、工具损耗和私有标签语义不会自动推断。

酿造台、锻造台和制图台另有既定目标的 SDK 查询与展示适配，范围有限，不能套用七类工作站对所有创造栏物品的发现规则。附魔显示当前原生选项；铁砧和砂轮保留当前客户端会话中的最近实际操作，至多 32 条。燃料依赖可读取的原生元数据；堆肥、修复和纹饰包含有范围限制的过程图示。它们都不构成任意 NBT 组合的完整配方表。

默认侧栏内置支持背包、工作台、熔炉、高炉、烟熏炉、酿造台、铁砧、附魔台、切石机、锻造台、制图台、砂轮、织布机、大小箱子、木桶、漏斗、投掷器和发射器。**显示侧栏不等于支持填料**：JEI 核心原生填料仅限背包 2×2 和工作台 3×3。

公开目录的物品身份为 ID 和 aux，不能直接登记任意 NBT、`extraId`、流体或自定义 ingredient 对象。动态查询可以读取复杂实例，再转换为允许的配方结构和文字说明；不会扩展目录的物品数据格式。

## 发现 API 和版本协商

服务端在 `LoadServerAddonScriptsAfter` 后发现模块；客户端使用对应客户端 SDK，在脚本加载后接入，打开 UI 还需等待 UI ready。避免在内容模组模块顶层硬导入 JEI。

```python
# 内容模组服务端加载完成回调中执行。
import server.extraServerApi as serverApi

module = serverApi.ImportModule('RecipeViewer.api')
catalog = module.get_api('server', 1) if module is not None else None
if catalog is not None:
    api_version = module.get_api_version()  # 当前返回 (1, 7)
```

客户端用 `client.extraClientApi.ImportModule('RecipeViewer.api')` 和 `get_api('client', 1)`。未安装或对应系统尚不可用时，目录对象为 `None`；公开便捷入口通常返回 `False`。不兼容的主版本返回 `None`，非法 side 会抛 `ValueError`。

| 最低 API 版本 | 接入能力 |
| --- | --- |
| 1.0 | 提供方、类型、整体目录替换、只读检索 |
| 1.1 | `register_recipes` 一次调用入口 |
| 1.2 | 分类 `layout`、`replace_recipe_type`、配方 `experience` |
| 1.3 | 自定义容器登记、扩大的目录容量 |
| 1.4 | 分类 `transfer`、客户端填料适配器及相关入口 |
| 1.5 | 普通目录说明页、本地状态查询适配器 |
| 1.6 | 独立补充、替换、撤回、隐藏、恢复和清除物品展示规则 |
| 1.7 | 容器注销、查询刷新、分类控制、能力发现、私有展示、NBT 身份和共用机器后端 |

两端查看器应使用相同候选版本。`hide_when_visible`、结构化缺料预览和 `placed_partial` 是后续包版本中的补充行为，API 元组不是这些细节的完整能力证明；接入时同时核对模块入口及目标包版本；API 1.7 可用 get_capabilities 的 container_visibility_control、structured_missing_preview、partial_transfer_feedback 标记判断这些能力。旧版本不认识的字段会被拒绝，需在内容模组适配层按能力省略。

## 服务端登记与修改展示目录

### 独立物品展示管理

API 1.6 已增加独立展示接口，不必编造配方或替换整份配方目录。服务端通过 module 调用下列接口；展示贡献和隐藏规则按 owner 保存，首次非空写入可自动登记提供方。也可使用已有内容提供方 owner，规则更新不改变其配方 revision，之后 replace_catalog 仍保留展示规则。

```python
# 服务端；example:token 必须是内容模组已有物品，不由此调用创建。
if module is not None and module.get_api_version() >= (1, 6):
    module.add_display_items('example:gallery', [
        {'id': 'example:token', 'aux': 0, 'name': u'代币'}])
    module.hide_display_items('example:gallery', ['example:internal_part'])
    module.show_display_items('example:gallery', ['example:internal_part'])
    module.remove_display_items('example:gallery', ['example:token'])
```

add/replace 接受物品 ID 字符串或 id/aux/name/mod_name 元数据字典，aux 默认 0。添加允许非创造栏第三方物品及非技术原版物品进入展示候选；仍使用真实物品图标和既有身份归并，原版技术状态过滤继续生效。

remove 撤回本 owner 的补充贡献，其他来源仍可保留该物品；hide 可隐藏包括创造栏和其他目录在内的匹配候选，不删除游戏物品、配方或用途索引。remove/hide/show 的字符串匹配该 ID 全部 aux，字典默认只匹配 aux 0，也可传 aux='*'。show 只撤回本 owner 的匹配隐藏规则，其他提供方仍隐藏时不会强制显示；已有通配隐藏应使用同 ID 字符串或 aux='*' 恢复。

clear 同时撤回本 owner 的补充和隐藏规则，不删除它的配方或分类；remove_provider 才会移除整个提供方。完整签名、容量、返回值及示例见 [物品展示接口](API_DISPLAY.md)。目录 items 的旧接入方式仍可用，但它与独立展示贡献属于不同来源。

### 一次调用登记机器配方

只有一种普通机器分类时，使用模块便捷入口即可。下面的 `example:flour` 必须由内容模组自行注册；调用不会创建物品或机器。

```python
# 已按上一节取得服务端 module 和 catalog。
if catalog is not None and module.get_api_version() >= (1, 1):
    module.register_recipes(
        'example:mill',
        [{'inputs': ['minecraft:wheat'],
          'outputs': ['example:flour'],
          'time': 5, 'conditions': [u'磨坊运转中']}],
        title=u'磨坊', icon={'id': 'example:mill'})
```

调用会自动登记提供方、`owner + '/default'` 分类及内容指纹生成的稳定配方 ID；未传 revision 时自动递增，相同内容返回 `False`。每次替换的是该 owner 的**整份配方和物品元数据**，传入的数据应来自真实启用的玩法注册表，不能在修改一条配方时只传这一条而丢掉其余条目。

自动 ID 会随配方内容改变。需要外部稳定引用或填料后端映射时，应自行指定合法的 `id`。已有分类的 title/icon 发生冲突会拒绝登记；使用 `replace_recipe_type` 修改已有分类定义，或直接采用下面的完整目录接口。不要每帧重复登记。

### 多分类与明确修订号

```python
# 服务端；example:recipes 和其下的分类、配方归本内容模组持有。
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
        'time': 5, 'time_known': True,
        'conditions': [u'机器运转中'], 'note': u'每份消耗三份小麦'}],
        items=[{'id': 'example:flour', 'name': u'面粉',
                'mod_name': u'示例模组'}])
```

修改展示配方：保留 owner，增加 revision，提交该 owner 的完整新目录。相同 revision 和相同内容返回 `False`；相同 revision 不同内容、旧 revision、坏数据或超限会抛 `ContractError`，它是 `ValueError` 子类。验证通过后整体提交，失败保留旧有效目录。

改变分类展示定义：调用 `replace_recipe_type`，不需要移除配方。改变提供方 version/title 身份：先移除再重新登记，期间旧提供方不可用。停用提供方：调用 `remove_provider`，会清理其分类、配方、物品和索引。

### 目录对象的方法

下列调用均为 `catalog.*`。服务端负责发布；客户端目录用于读取已收到的快照。即使目录类有写方法，也不要用客户端本地写入作为公开登记路径。

| 方法签名 | 返回与作用 |
| --- | --- |
| `get_api_version()` | `(1, 7)` |
| `register_recipes(owner, recipes, title=None, icon=None, revision=None, items=())` | 同模块便捷入口；新内容提交返回 `True`，无变化返回 `False` |
| `register_provider(owner, version, api_major=1, title=None)` | 登记身份；相同身份重复登记返回 `False`，冲突拒绝 |
| `register_recipe_type(owner, definition)` | 登记分类；相同定义返回 `False`，同 ID 不同定义拒绝 |
| `replace_recipe_type(owner, definition)` | 分类不存在则登记，存在则整体替换，保留配方；相同定义返回 `False` |
| `replace_catalog(owner, revision, recipes, items=())` | 验证并整体替换该提供方的配方及物品元数据 |
| `remove_provider(owner)` | 移除该提供方；不存在返回 `False` |
| `find_recipes(query)` / `find_uses(query)` | ID 字符串匹配所有 aux；`{'id': ID, 'aux': 数值}` 精确匹配；返回列表副本 |
| `search_items(query='', mod=None, offset=0, limit=100)` | 名称/ID 搜索及 `@来源`；mod 为 ID 命名空间，offset 从 0 开始，limit 为 1–100 |
| `all_items()` / `describe_item(query)` | 返回物品元数据副本；describe_item 接受 ID/aux 字典，未知物品名称降级为 ID |
| `recipe_type(type_id)` / `recipe_types()` | 返回分类副本或分类列表；单项不存在返回 `None` |
| `recipes_for_type(type_id)` | 返回该分类配方列表副本 |
| `populated_types()` | 返回有已提交配方的分类 ID 集合 |
| `export_snapshot()` | 返回完整目录副本，仅用于读取和诊断 |

API 1.6 的七个展示规则方法同时可在服务端 catalog 对象上调用，签名见 [物品展示接口](API_DISPLAY.md)。客户端 catalog 方法用于读取收到的规则，发布写入必须走服务端；不存在客户端目录登记 RPC。

公开查询的返回数据与原目录分离，修改它们不会修改 JEI 或玩法。上述目录检索只读已提交目录；本地动态查询适配器通过浏览界面调用，其结果不会加入 `catalog.find_recipes` 等目录方法。

## 配方数据结构

| 字段 | 类型与含义 |
| --- | --- |
| `id` | 配方 ID，必须在 `owner + '/'` 下；完整接口必填 |
| `type` | 已登记分类 ID，必须在同一 owner 下；完整接口必填 |
| `inputs` | 1–12 个输入槽；完整接口中的每槽为字典 |
| `outputs` | 1–8 个输出；完整接口中的每项为物品字典 |
| `time` | 0–86400 的有限秒数，默认 0；展示耗时，不改变加工速度 |
| `time_known` | bool，默认 `True`；未知耗时显式传 `False` |
| `conditions` | 至多 16 条，每条至多 256 字符，表示热源等条件 |
| `note` | 至多 1024 字符的说明 |
| `grid` | 可选，9 个输入槽索引或 `None`，从左上到右下表示 3×3 摆放位置 |
| `grid_counts` | 可选，9 个非负整数；空格为 0，按输入槽汇总必须等于该槽 count |
| `shapeless` | bool，默认 `False`；无序合成标记，配合 grid 使用 |
| `experience` | 可选，0–1000000 的有限数值，表示经验展示 |
| `information` | 可选 bool；`True` 使用说明页，不提供可制作网格，也不会单独获得填料能力 |
| `title` | 可选，至多 160 字符；说明页省略时采用分类标题 |

输入槽格式为 `{'role': 'ingredient', 'count': 1, 'items': [{'id': 'minecraft:wheat', 'aux': 0}]}`。role 默认 `ingredient`，另支持 `tool`、`container`、`catalyst`。`items` 为该槽可选材料，1–64 项，表示替代关系；多槽才表示同时需要多种材料。标签需要提供方解析成有限的 items 列表。

输入 `aux` 默认 0，允许整数 0–32767 或 `'*'`；输出和物品元数据 aux 必须为明确整数。输出 `count` 默认 1，`probability` 默认 1，范围 0–1。数量为 1–1000000 整数，bool 不能当数值使用。工具损耗、容器是否消耗和返还规则由 note/conditions 明确，返还物可以另列为 outputs；这些角色不会自动实现消耗或返还。

物品元数据通过 `replace_catalog` 或 `register_recipes` 的 `items` 参数提供，允许 `id`、`aux`、`name`、`mod_name`。它表示名字等展示数据，和输入槽的 `items` 替代材料列表是两种用途。客户端优先采用可用的原生本地化名称，未取得时保留提供方名称或 ID。

所有 ID 通常为小写 `namespace:path`，至多 160 字符；当前原生兼容例外仅包括 `minecraft:muttonRaw` 和 `minecraft:muttonCooked`。未知字段会被拒绝；公开文字字段不允许控制字符或换行，长说明写为连续文本或拆入 conditions，不能照搬核心内部多行说明的数据。

### 当前容量

| 项目 | 当前源码限制 |
| --- | --- |
| 提供方 | 32 个，包含查看器内置提供方 |
| 每提供方分类 | 64 个 |
| 配方 | 每次提供方目录至多 8192 条；所有提供方合计仍至多 8192 条 |
| 每提供方显式物品元数据 | 16384 项 |
| 整份目录 | 按源码规范化 ASCII JSON 大小计算，至多 8388608 字节，即 8 MiB |
| revision | 0–2147483647 的整数 |
| 自动发现目标 | 至多 16384 个创造栏 ID、131072 个查询任务 |

8192 条是共享总额度，不能为每个模组都分配 8192 条。配方数量未到上限时，也可能因替代项或说明过大而先触发字节上限。

## 通过 API 修改布局

分类的 `layout` 控制配方卡片中材料和产物的位置，不能修改游戏机器实际槽位。示例沿用前面已经登记的 `example:recipes/mill`：

```python
catalog.replace_recipe_type('example:recipes', {
    'id': 'example:recipes/mill', 'title': u'磨坊',
    'icon': {'id': 'example:mill'},
    'layout': {
        'size': [80, 36],
        'slots': [
            {'role': 'ingredient', 'index': 0, 'position': [0, 9]},
            {'role': 'output', 'index': 0, 'position': [62, 9]}],
        'images': []}})
```

`replace_recipe_type` 替换整项分类定义。如果旧分类已有 description、layout 或 transfer，更新时需要带上要保留的字段，避免覆盖掉其他能力。

画布宽 18–164、高 18–96；槽位 1–20 个，图片 0–8 个。槽位默认 18×18，允许边长 16–26。槽位 `index` 为**同角色内序号**，例如工具 0 不一定是 inputs[0]；这是与填料预览的 `missing_inputs` 不同的索引规则。

本地纹理使用 `texture`、`uv_size` 和可选 `uv`，路径必须在 `textures/` 下，无扩展名、URL 或路径跳转。图片另需 position/size，可以设置纯文字 tooltip、`metric='time'` 或 `'experience'`，以及 0.1–60 秒的 `animation_seconds`。`hidden_roles` 只允许隐藏 catalyst；`center_outputs` 可让实际产物居中。

布局必须覆盖实际食材、工具、容器和产物。某条配方超出布局绑定能力时，JEI 回到通用页面，保留全部材料。完整字段规则见 [布局接口](API_LAYOUTS.md)。

## 客户端容器与查询入口

下列函数都在 `RecipeViewer.api` 模块上，不是 catalog 方法。

| 函数签名 | 作用 |
| --- | --- |
| `open_viewer(item=None, mode='recipes', context=None)` | 打开查询页面或更新已有页；mode 为 recipes/uses，未 ready 或另一菜单占焦点时返回 `False` |
| `register_container(screen_definition, hide_when_visible=None)` | 登记自己的原生容器画布；挂载查询 UI，不获取库存写权限 |
| `register_recipe_query_handler(owner, callback)` | 登记只读本地状态查询适配器 |
| `remove_recipe_query_handler(owner)` | 移除状态查询适配器 |
| `register_recipe_transfer_handler(owner, type_id, request, preview=None)` | 登记机器填料请求及可选预览适配器 |
| `remove_recipe_transfer_handler(owner, type_id)` | 移除填料适配器 |
| `can_transfer(recipe_id, context)` | 查询是否有当前可用的能力及适配器；不保证材料充足或服务器一定批准 |
| `request_recipe_transfer(recipe_id, context, max_transfer=False)` | 请求填料；`True` 表示请求被接受，不代表库存已经写入 |
| `complete_recipe_transfer(owner, request, ok, code='unavailable')` | 由内容模组客户端在真实服务端回执后完成 UI 等待状态 |

### 接入自己的原生容器

```python
import client.extraClientApi as clientApi

module = clientApi.ImportModule('RecipeViewer.api')
if module is not None and hasattr(module, 'register_container'):
    module.register_container(
        'example_ui.mill_screen',
        hide_when_visible='main_panel/expanded_recipe_book')
```

`screen_definition` 形式为小写 `namespace.screen`，必须对应实际画布。hide_when_visible 是画布内已经存在控件的相对路径；无需展开隐藏时省略参数。路径不允许绝对路径或 `..`。每个客户端至多登记 32 个自定义容器；内置窗口名保留，短窗口名冲突会拒绝。重复同名同定义可再次调用，返回 `True`，不会新增一项；传入新的非空隐藏路径会更新配置，省略或传 None 会保留旧路径。要清除隐藏配置，先 remove_container，再不带隐藏路径重新登记。

登记后，JEI 按真实活动容器挂载侧栏，用户点击侧栏物品进入同宿主中央查询层。`open_viewer(context='mill_screen')` 不会仅凭字符串抢占已经打开的菜单；容器内入口优先使用登记画布上的侧栏。API 1.7 使用 remove_container 撤回定义及其 JEI 层，详见 [接入与扩展](API_EXTENSIONS_ZH.md)。

### 提供物品说明

服务端先登记一个不带 transfer 的说明分类，再向已有目录添加说明条目，以更高 revision 整体提交：

```python
catalog.register_recipe_type('example:recipes', {
    'id': 'example:recipes/information', 'title': u'物品说明'})
information_row = {
    'id': 'example:recipes/mill_info', 'type': 'example:recipes/information',
    'information': True, 'title': u'磨坊使用说明',
    'inputs': [{'role': 'catalyst', 'items': [{'id': 'example:mill'}]}],
    'outputs': [{'id': 'example:flour'}], 'time_known': False,
    'note': u'把小麦放入磨坊，启动后获得面粉。具体消耗以机器配方为准。'}
```

说明页仍要求合法且非空的 inputs/outputs，使用关联物品建立查询关系；不会将说明条目当作可制作结果网格。`information` 标记本身不授予或撤销分类 transfer 能力，说明条目应使用独立且不带 transfer 的类型，避免沿用机器分类的填料路由。

### 提供当前状态的动态查询

先在服务端登记 owner 和该状态查询使用的类型。客户端登记本地回调，按查询目标返回至多 32 条**完整配方结构**；没有结果返回 `[]`。

```python
# module 已用 clientApi.ImportModule 取得。
def query_current_state(item, mode):
    # 在此读取本机真实状态并转换成自己的完整 recipe 字典。
    # item 为 {'id': ..., 'aux': ...}；mode 为 'recipes' 或 'uses'。
    return []

if module is not None and hasattr(module, 'register_recipe_query_handler'):
    module.register_recipe_query_handler('example:recipes', query_current_state)
```

回调结果必须归该 owner、使用已登记分类，并与本次目标的产物或输入匹配；不得覆盖已提交配方 ID。不匹配或重复 ID 的条目被跳过，异常、超限或结构不合法会隔离该回调本次结果。每个客户端至多 32 个 owner，同一回调重复登记返回 `False`，新的回调可以替换该 owner 的旧查询回调。

本机库存变化使状态查询缓存过期；结果仅进入当前视图，不写公共目录或库存。提供方未在当前目录中登记时，回调不参与查询。本机回调可读取复杂状态，但返回数据仍遵守公开配方结构，不发送函数或实例 NBT 给服务端。详细契约见 [状态查询与说明页](API_QUERIES.md)。

## 通过 API 接入填料

### 原生合成格

内置工作台分类已有默认填料能力。内容模组的自定义分类如果确实对应原生合成格，需要显式声明：

```python
# 服务端；owner 已登记，配方还需完整发布。
catalog.register_recipe_type('example:recipes', {
    'id': 'example:recipes/workbench', 'title': u'工作台',
    'transfer': {'handler': 'native_crafting',
                 'contexts': ['inventory_screen', 'crafting_screen'],
                 'supports_max': True}})
```

配方需提供合法 grid/grid_counts，全部输入角色为 ingredient，并对应真实原生配方。名称像工作台、单独具有 grid 或仅登记侧栏都不会获得填料能力。2×2 是否能放下、当前容器、现有材料和写入条件由服务端继续检查。

普通点击请求一份，可使用已有材料进行部分放置；Shift 点击请求尽量放入完整份数，可补足相应位置匹配的普通堆叠。错位、外来或复杂物品不能直接覆盖。只移动已有材料到输入格，不写输出槽，不点击合成结果；产物由原生合成负责。代码直接调用 `request_recipe_transfer(..., max_transfer=True)` 才是显式最大放置请求，默认 False 不自动读取 Shift。

### 自定义机器

需要配齐三个部分：服务端分类声明、本地客户端适配器、内容模组自己的服务端填料处理。只加 transfer 字段不能实现机器填料。

```python
# 服务端：沿用既有分类，保留 icon/layout 等需要保留的定义。
definition = catalog.recipe_type('example:recipes/mill')
definition['transfer'] = {
    'handler': 'provider', 'contexts': ['mill_screen'], 'supports_max': False}
catalog.replace_recipe_type('example:recipes', definition)
```

contexts 必须与实际查询容器上下文一致，支持原生短名、`namespace.screen` 或命名空间 ID；当前已登记原生画布的界面路由使用规范化的短窗口名，例如 `mill_screen`。每项能力允许 1–8 个唯一上下文。上下文只是路由值，不代表机器访问权限。

客户端适配器原型：

```python
def request_fill(recipe_id, context, maximum, ticket):
    # 通过本内容模组已有客户端系统发送自己的服务端请求。
    # 目标机器取自本模组实际活动容器；maximum/ticket 只是请求信息。
    # 仅在请求确已发出或接受后返回 True。
    return False  # 此处是原型，尚未接到真实后端。

def preview_fill(recipe_id, context):
    # 实际接入时读取缓存的权威材料状态，不在每帧扫描全部背包。
    return u'点击请求当前磨坊填料'

if module is not None and hasattr(module, 'register_recipe_transfer_handler'):
    module.register_recipe_transfer_handler(
        'example:recipes', 'example:recipes/mill', request_fill, preview_fill)
```

请求回调参数为 `(recipe_id, context, maximum, ticket)`。返回必须是 `True` 才表示接受；False 或异常释放等待状态。每个客户端至多 64 个填料适配器；相同登记返回 False，冲突必须先 remove 再注册。没有适配器时不显示该机器的「＋」。动态查询生成而未提交到公共目录的条目不能直接作为填料请求。

preview 接收 `(recipe_id, context)`，返回至多 512 字符的单行文字，或 `{'text': u'材料不足', 'missing_inputs': [0]}`。missing_inputs 为已发布 `recipe.inputs` 的**总列表索引**，从 0 开始，不是按角色编号的布局索引。仅在悬停当前「＋」时显示缺料标记；预览只影响 UI，不是执行参数。

内容模组服务端必须重新确认 SDK 真实发送玩家、机器位置和维度、距离、当前容器归属、启用的配方、库存与请求顺序，并完成守恒、逐槽确认和失败恢复。客户端票号只关联 UI，不能当作交易认证凭据。JEI 的原生填料 RPC 不会执行提供方回调。

### 完成回执

内容模组客户端收到本模组服务端的实际结果后，再调用：

```python
# ticket 来自本次 request_fill 回调，且必须与真实服务端回执对应。
module.complete_recipe_transfer('example:recipes', ticket, True, 'unavailable')
# 若实际只放入已有的部分材料，使用 True, 'placed_partial'。
# 若没有写入且确实缺料，使用 False, 'missing_items'。
```

| ok 和 code | 当前 UI 行为 |
| --- | --- |
| `True`，默认 `unavailable` | 表示实际写入成功；同一配方、容器与活动查询页仍匹配时关闭中央查询层 |
| `True, 'placed_partial'` | 已部分写入成功，关闭中央查询层并提示仍缺料 |
| `False, 'missing_items'` | 未确认写入成功，保留页并提示材料不足 |
| `False, 'container_closed'` | 保留页并提示打开对应机器 |
| `False, 'recovery_required'` | 保留页并提示库存状态待核对 |
| `False, 'unavailable'` | 保留页并提示当前不可填料 |

`ok` 必须为 bool。仅接受上述 code；旧票号、重复回执或错误 owner 返回 False。当前版本兼容旧适配器的 `False, 'placed_partial'`，同样按已有材料实际写入处理；新接入使用 True。请求等待约 5 秒超时后释放，不能用重发库存事务来解决旧 UI 票号失效。无 maximum 能力的机器在页面普通点击时忽略 Shift，显式 maximum 请求仍拒绝。

完整接口及服务端边界见 [填料接口](API_TRANSFERS.md)。

## 接入检查与查阅入口

1. 普通工作台或烧炼配方先确认创造栏注册、SDK 实际返回和扫描完成状态，避免重复 API 登记。
2. 私有机器先从真实启用数据发布目录，再确认配方和用途查询、数量、替代材料及完整说明。
3. 改布局时核对所有角色覆盖；改分类时保留原 layout/transfer 等定义；更换目录时提交完整列表并提高 revision。
4. 接入自己的容器后检查打开、关闭、配方书展开和返回；侧栏出现与填料权限分别验证。
5. 接入填料后检查成功、部分填入、缺料、错位材料、关闭容器、旧回执和失败恢复；目录测试不能证明库存事务或引擎 UI 在游戏中正确。

源码契约依据：[`api.py`](../behavior_pack/RecipeViewer/api.py)、[`catalog.py`](../behavior_pack/RecipeViewer/catalog.py)、[`stations.py`](../behavior_pack/RecipeViewer/stations.py)、[`lifecycle.py`](../behavior_pack/RecipeViewer/lifecycle.py)、[`layouts.py`](../behavior_pack/RecipeViewer/layouts.py)、[`provider_queries.py`](../behavior_pack/RecipeViewer/provider_queries.py)、[`transfer_api.py`](../behavior_pack/RecipeViewer/transfer_api.py) 和 [`clientSystem.py`](../behavior_pack/RecipeViewer/clientSystem.py)。

针对性检查入口：`tests/test_external_api_contract.py`、`test_auto_compat.py`、`test_provider_layout.py`、`test_provider_queries.py`、`test_transfer_interface.py`、`test_provider_success_close.py`。实际客户端接入验收另见 [验收范围](API_TESTING_ZH.md)；PC、Android 的 UI、原生调用和库存效果须分别确认。

下次新增或修改 API 时先核对本指南的对照表、版本和容量，再维护对应的详细契约及测试。原缺项的补齐状态和平台边界见 [接口状态](API_GAPS.md)，旧版演进记录保留在 [API 历史说明](API.md)。
