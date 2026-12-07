# API v1 与可选接入

对外完整文档请使用 [JEI API 1.7 完整开发文档](API_REFERENCE_ZH.md)，包含全部公开签名、数据结构、回调契约、示例和已知限制。本页继续保留版本演进记录。

API 1.7 已补齐接入与扩展接口，见 [API 1.7 文档](API_EXTENSIONS_ZH.md)。原缺项当前状态见 [接口状态](API_GAPS.md)。

当前接入从 [网易 JEI API 接入指南](API_GUIDE_ZH.md) 开始：包含自动处理与 API 接入对照、API 1.7 方法签名、当前容量和完整调用示例。新增 [物品展示接口](API_DISPLAY.md)，其余 [接口缺项](API_GAPS.md) 单独记录。下面同时保留版本演进记录；历史候选与旧版限制不代表当前安装或运行时验收状态。

API 1.5 源码候选增加可选 `information: bool` 与 `title` 配方字段，以及客户端
`register_recipe_query_handler(owner, callback)`／`remove_recipe_query_handler(owner)`。
旧 API 1.4 调用保持兼容；服务端与客户端应安装同一候选。普通生成配方文件和包同步
仍需各自授权，不由这些源码变更自动执行。新接口见 [状态查询与说明页](API_QUERIES.md)。

0.1.31 源码候选：`register_container("namespace.screen", hide_when_visible="relative_control/path")` 可选登记本机画布内的展开控件。该控件可见时隐藏 JEI 侧栏及同宿主中央层，恢复时保持浏览状态；省略参数兼容旧调用。路径只允许相对控件名，不接受绝对路径或 `..`。本候选未执行包同步或运行时验收。

0.1.30 组合候选增加客户端 `register_container("namespace.screen")`，用于可选接入模组自己的原生物品窗口。登记幂等，拒绝保留窗口名、命名冲突和超过 32 项的登记；晚登记可恢复当前已打开窗口。任意未登记菜单仍不挂侧栏。它只控制查询 UI，不提供库存写入能力。农夫桥登记厨锅和 27 格储物界面，未安装查看器时仍独立运行。

当前目录为有界 8 MiB／8192 条配方，分片仍最多 8 KiB；超限和坏数据拒绝原子替换。两端应使用同一候选。完成扫描不代表接收和建索引已经结束，界面保留已有有效目录。

运行时 API：RecipeViewer.api；当前工作区主版本 1、次版本 7，兼容原有 v1／1.1 调用。不兼容主版本返回 None。类型定义可选 `layout`，配方可选 `experience`；这些已有扩展在 0.1.29 组合候选中保留并通过自定义布局回归。省略新字段的基础接入方式不变。

0.1.29 候选状态：登记、两提供方隔离、发布/接收与更新契约已有测试；真实第三方模组联合运行和 Android 仍待验收。原生容器只加入中央配方覆盖层，原有右栏／搜索框保留；填料后返回同一工作台，不再重新压入／弹出界面。控件显示变化合并提交，前台补查复用已经完成的引擎查询。J 独立界面仍使用原来的独立屏幕入口。

API 1.4 新增可选填料能力和本地请求适配器，接口、鉴权边界和调用示例见 [填料接口](API_TRANSFERS.md)。

## 当前发布行为与历史记录

2026-10-08 复核：当前公共 API 仍为 1.7；完整签名和契约以 API_REFERENCE_ZH.md 为准。
物品目录、名称及列表预热已提前到客户端模组加载完成后推进，实际 UI/图标仍等待 UI ready。
上架兼容包已移除运行脚本的 sys/os/__import__ 依赖，不再自行写 PC JSONL 或完整覆盖审计文件；
下方 0.1.x 段落是历史演进，不能作为当前加载时机、日志位置、填料限制或验收状态的依据。
内容模组仍可使用相应侧 ModSDK 的 ImportModule 可选发现 API，它不是 Python 的 __import__。

## 基础兼容：不需要接入 API

0.1.23 当前使用轻量 `RecipeManager`（兼容 Catalog 的 API 1.1）：统一查询目录，复用来源索引，
缓存配方类型索引并区分等待/发现/接收/建索引/可用/空/失败阶段。正常启动优先服务端，玩家身份
已可用时即可请求纯数据；该历史阶段物品元数据和原生控件均等 UI 就绪（当前仅原生 UI 等待，数据已提前准备）。服务端无响应、超时或明确失败才降级本地扫描。
后台补查不让已有目录退回不可用状态。它不增加网易 SDK 的全配方枚举能力，不写入原生配方表。

当前默认传输为独立记录流：提供方、类型、配方和物品元数据按小批次编码，通常约 4 KiB 一条，
物理分片上限 8 KiB；逐块校验/解析，结束记录、数量及全部数据契约验证后原子替换目录。
未变化版本只回确认；保留旧 JSON/SHA256 和紧凑/Adler32 接收兼容路径。仍要求游戏两端使用同一候选版本。
和整份紧凑格式相比，传输字节可能增加，以减少整份编码/解析的等待和长帧；多人网络场景仍需实测。

0.1.22 增加按需补查：查看用途时通过 GetRecipesByInput 查询七类标准工作站；无固定配方的物品
可触发带 aux 的结果补查，初次为空/失败的目标允许补查一次。请求由服务端验证玩家和已知物品，
按玩家限频、按目标去重，最多 512 个补查键，不在界面刷新时反复扫描。
“配方读取检查”位于设置页；历史开发包曾将完整逐项结果分批写入服务端 `_coverage.jsonl`（当前上架包已关闭文件导出），区分
unqueried、empty、accepted、duplicate、query_error、parse_rejected、partial。
报告只证明计划目标的读取情况，不能证明引擎所有动态配方已经枚举。

内部大目录传输使用结构/字符串表压缩和分帧处理；新格式用 Adler-32 检查传输损坏，
旧 JSON/SHA256 格式仍可读取。校验和不认证发送者，权威性来自 SDK 服务端事件通道；
会话/分片校验、展开大小限制和目录数据验证继续执行。填料重新查服务端配方，不信任客户端目录。
候选 ZIP、文件清单和包同步仍使用 SHA256。客户端与服务端应使用同一候选包版本。

0.1.20 的大目录传输改为分帧编码、校验、验证和建索引，全部验证完成后才替换现有目录。
协议和 API 1.1 不变，加载期间可继续读取已有目录。此改动降低单次处理的阻塞，可能增加完整目录的等待时间；
公开 register_recipes 仍应在内容变更时调用，不应每帧重复登记。

0.1.19 起，查看器读取 `GetLoadItems(False)` 的所有命名空间，展示当前引擎创造栏注册的物品。
工作台、熔炉、切石机、高炉、烟熏炉、营火和灵魂营火的标准配方由查看器通过
`GetRecipesByResult` 自动查询。内容模组只需按引擎标准注册物品与配方，无需依赖查看器或修改 API。
可选物品元数据未返回时保留已注册创造栏物品，以 ID 降级显示；技术物品过滤仍生效。

自动发现基于创造栏 ID 和已有查询种子，不等于引擎配方总表枚举：第三方 aux/NBT 变体、
未在创造栏中的特殊产物，以及私有机器逻辑不保证自动发现。当前容量为 16384 个创造栏 ID、
131072 个查询任务、所有提供方合计 8192 条配方和 8 MiB 目录；越界报错，不静默截断查询。
基础查询集及各模组命名空间完成后分阶段发布；每次 Update 最多 32 个查询/解析工作单位，
4 ms 后不再启动下一工作单位，单次 SDK 调用无法抢占。真实帧耗时仍须实机测量。

## 特殊机器：可选一次调用

仅对标准引擎查询无法描述的机器配方使用此入口。未安装查看器时不影响模组玩法。

```python
# 内容模组的服务端加载完成回调
viewer = serverApi.ImportModule('RecipeViewer.api')
if viewer is not None:
    viewer.register_recipes('example:mill', [
        {'inputs': ['minecraft:wheat'], 'outputs': ['example:flour']}
    ], title=u'磨坊')
```

此调用自动登记提供方、默认分类和稳定配方 ID；`inputs`/`outputs` 支持 ID 字符串简写，
也接受下述完整结构。每次整体替换该提供方目录；未指定 revision 时自动递增，相同内容不刷新。
全部数据通过验证后才提交，失败保留原目录。需要多个分类或更细修订控制时使用下列底层接口。
展示接口不自动接管自定义机器的制作或填料。

服务端提供方在 LoadServerAddonScriptsAfter 后发现 API；调用失败时保留自身玩法，
避免模块顶层硬导入查看器。未安装查看器时 ImportModule 返回 None。

```python
# 在内容模组服务端加载完成回调中使用；不要在模块顶层导入 RecipeViewer。
module = serverApi.ImportModule('RecipeViewer.api')
api = module.get_api('server', 1) if module is not None else None
if api is not None:
    api.register_provider('my_mod:recipes', '1.0', 1, u'我的模组')
    api.register_recipe_type('my_mod:recipes', {
        'id': 'my_mod:recipes/oven', 'title': u'烤炉',
        'icon': {'id': 'my_mod:oven'}, 'description': u'需要热源'})
    api.replace_catalog('my_mod:recipes', 1, [{
        'id': 'my_mod:recipes/bread', 'type': 'my_mod:recipes/oven',
        'inputs': [
            {'role': 'ingredient', 'count': 3,
             'items': [{'id': 'minecraft:wheat'}, {'id': 'my_mod:flour'}]},
            {'role': 'tool', 'items': [{'id': 'my_mod:knife', 'aux': '*'}]}],
        'outputs': [{'id': 'my_mod:bread', 'count': 1, 'probability': 1}],
        'time': 10, 'conditions': [u'热源'], 'note': u'工具不消耗'}],
        [{'id': 'my_mod:bread', 'name': u'面包', 'mod_name': u'我的模组'}])
```

上述为接入示例，未作为默认生产目录安装。提供方应从实际启用的玩法数据转换，
不按示例复制成另一套玩法配方。调用可捕获 ValueError（ContractError 子类），
记录自己的提供方错误，保留自身玩法和查看器已有有效目录。

## 公开调用

| 调用 | 行为 |
| --- | --- |
| get_api_version() | 当前返回 (1, 7) |
| register_recipes(owner, recipes, title=None, icon=None, revision=None, items=()) | 可选的一次调用入口；自动提供方、分类、ID 和修订，验证后整体替换 |
| register_provider(owner, version, api_major=1, title=None) | owner 为命名空间 ID；一致的重复登记返回 False，冲突拒绝 |
| register_recipe_type(owner, definition) | id/title 必填，icon/description 可选；id 须在 owner + '/' 下 |
| replace_catalog(owner, revision, recipes, items=()) | 验证后整体替换；同修订同内容为无操作，同修订冲突/旧修订拒绝 |
| remove_provider(owner) | 清理类型、配方、物品和索引；不存在返回 False |
| find_recipes(item) / find_uses(item) | 接受 ID（所有 aux）或 {id, aux}，返回独立配方副本 |
| search_items(query='', mod=None, offset=0, limit=100) | 名称/ID 不区分大小写；@来源筛选；mod 是物品 ID 命名空间 |
| all_items() / describe_item({id, aux}) | 独立元数据副本；未知 ID 返回 ID 名称 |
| recipe_type(type_id) | 分类定义副本或 None |
| export_snapshot() | 整个注册表副本；不得将它当作可编辑的玩法注册表 |
| open_viewer() | 客户端可选入口；未 ready/未安装/另一菜单占焦点时返回 False |

客户端 get_api('client') 用于读取已发布目录；提供方登记只在服务端进行。
目录管理是本地 Python 模组间接口，不是客户端 RPC。只读网络请求不接受目录写入。

## 数据约束

ID：小写 namespace:path，允许字母、数字、下划线、点、斜线和连字符。owner 如
my_mod:recipes；配方和类型如 my_mod:recipes/bread，不能冒用另一提供方的 ID。
物品 ID 可引用原版或其他模组，未知 ID 不执行任何代码。

输入槽：items 必填且非空，role 默认 ingredient；支持 ingredient/tool/container/catalyst。
count 为所需数量，不把工具、容器和催化剂当成普通食材消耗。是否消耗容器、返还容器、
工具损耗等额外语义用 conditions/note 明确，返还产物可列在 outputs；本版本不执行配方。
标签由提供方解析为有限 items 集合；不执行标签表达式，不展开替代物的笛卡尔积。
aux 默认 0；输入可使用 '*' 表示任意 aux，输出必须是明确的整数 aux。

输出槽：id 必填、aux 默认 0、count 默认 1、probability 默认 1，范围 0–1。
time 为有限秒数（0–86400）。conditions 至多 16 条、每条 256 字符，note 至多 1024 字符。
可选 time_known（默认 True）为 False 时显示“耗时由引擎决定”，不把未知值展示为 0 秒。
可选 grid 为 9 个槽位索引/None，grid_counts 为 9 个数量（空槽必须 0），按输入槽汇总必须
等于 count；shapeless 标记摆放自由。有序合成按这些位置绘制 3×3 输入网格。
items 元数据支持 id/aux/name/mod_name；未提供名称时显示 ID，客户端通过原生 SDK 本地化覆盖。
同名元数据按提供方 ID 排序覆盖；物品身份始终以 ID 和 aux 区分，不按显示名合并。

传入/传出均为独立副本；坏目录整体拒绝并保留原目录，不部分混入。数量必须是 1–1000000
整数（bool 非法）；修订号是 0–2147483647 整数。容量详见 SPEC.md，未知字段直接拒绝。
NBT、流体、自定义 ingredient 类不能直接写入公开配方结构。布局声明及填料扩展分别见 [布局接口](API_LAYOUTS.md) 和 [填料接口](API_TRANSFERS.md)。

0.1.7 原生操作记录是客户端专用的独立数据层，不扩展此固定配方协议。
rv_operation_context 只接收 SDK 注入 __id__ 的当前玩家与会话序号，不能指定其他玩家；
rv_enchant_options 仅服务端向该玩家发送当前原生附魔选项，客户端不登记或执行配方。
铁砧/砂轮记录仅留当前客户端会话，上限 32 条，不网络发布、不持久化玩家物品数据。

## 生命周期

顺序：加载完成 → 协商 API → 登记提供方和类型 → 发布目录 → UI ready 后查询。
修改目录时提高 revision；改变提供方身份/类型定义时先 remove_provider，再重新注册。
查看器持有快照，不能修改内容模组的原注册表。停用提供方时 remove_provider。
迟加入重新请求服务端快照；换维度 UiInitFinished 后核对/重建 HUD，不复用失效节点。
显示 J 键入口仅在 HUD；按键冲突需要真实客户端验证，也可使用 HUD 按钮。

## 0.1.12 内部原版注册表与 P5 填料

公开 API v1 的查询契约保持不变。单提供方配方上限 4096，物品元数据上限 16384，
目录总大小仍受 2 MiB 限制。内部浏览器可复用不可变引用，公开查询仍返回副本。
`rv_registry_request` / `rv_registry_page` 当前分批传送 GetLoadItems(False) 的所有命名空间创造栏 ID，
每批 64 项；校验真实发送者、序号、偏移、总量与 ID 格式。它不接受客户端目录登记。

用户明确授权的 `rv_transfer_request` 是独立于公开查询 API 的内部填料通道。
客户端仅发送配方 ID、原生容器上下文、请求序号；服务端以 SDK 注入的 __id__ 验证玩家，
查权威工作台配方，并做重放／频率／忙状态限制。仅支持空的背包 2×2 或工作台 3×3，
每次一份，使用现有普通堆叠；不接受客户端指定产物、NBT 材料或其他工作站。
只允许 transfer.py 调用库存及原生输入格写入接口，输出槽永不写入。

0.1.22 按后续授权扩展工作台填料：普通点击放置一份，Shift＋点击尽量填满完整份数；
允许补足对应位置已有的匹配普通材料，堆叠上限按原生元数据校验。错位/不匹配/复杂物品仍需先取出。
回滚恢复原有输入，回读确认后才返还本次取用材料。缺料悬停先显示本地估计，再由只读服务端预览
核对已有合成格；旧悬停请求不得覆盖新界面。此通道尚不支持其他工作站填料。

写入前检查活跃容器、全部空输入槽、来源快照及持久化接口。失败时只清理本次实际尝试的
输入位置，并按预期库存状态恢复材料，不能用旧全背包快照覆盖玩家其他物品。
无法完成的恢复留存异常凭据；同会话仅在精确匹配时重试，重连后的持久化凭据只阻止新填料，
不自动返还，须人工核对，避免重复返还。多次引擎写入不是原子事务，崩溃恢复仍有平台限制。
原生库存操作尚未实机验收；先在测试存档检查成功、缺料、失败和退出场景。

## 0.1.14 修订

公开 ID 校验仅额外接纳当前原生文件确认的 minecraft:muttonRaw、minecraft:muttonCooked。
客户端附魔书等级是会话内浏览变体，未放宽公开配方物品为任意 NBT 数据。
内部 P5 缺料时可部分填料，服务端重新核对；目标写入后逐槽回读，失败走既有恢复路径。
客户端缺料预览只读，不发送可执行库存内容；原生别名身份通过 GetItemBasicInfo.id_aux 核对，
仍保留原物品堆叠，不转换 ID，不写产物槽。

## 0.1.15 默认展示修订

内部 rv_registry_page 现在发送 GetLoadItems(False) 创造栏注册 ID，取代 0.1.12 的全引擎列表。
右栏额外过滤技术状态，但公开 Catalog 查询和提供方数据保持原契约；过滤不删除原配方。

## 0.1.17 填料反馈与UI宿主

内部P5请求在配方页面仍显示时发送，原生空槽探测通过后才扣库存；失败保留页面，当前成功回执后关闭。
待处理期间不重复发请求，旧页面回执不关闭新页面。标准空ench数据保留但可参与填料，未知/非空NBT仍拒绝。
实际覆盖原生容器期间的SDK支持尚待验收；如probe失败，物品保持不变。

## 0.1.32 内容模组缺料预览

可信本地 CLIENT 填料适配器的 preview(recipe_id, context) 可继续返回至多 512 字符的提示，
或返回 {'text':提示, 'missing_inputs':[输入槽索引]}。索引按已发布 recipe.inputs 的顺序，
从 0 开始；不接受 bool、越界索引或额外字段。这不是服务端执行参数或 RPC 数据。
0.1.34 查看器将输入索引映射到自定义布局的实际槽位，仅悬停当前「＋」时展示缺料红底；
移开、切页或切换容器后清除，首次打开不染红。该修订取代 0.1.32 的常驻红底行为。
只更新当前可见配方，最多每 0.25 秒读取本地适配器，控件只在状态变化时更新。
适配器应缓存材料计算，不在每帧扫描全部配方或背包。失败／无权威材料快照时不虚构缺料。

农夫厨锅适配器以服务端材料快照生成此信息，普通点击请求一份的已有部分食材。
材料不足仍由农夫服务端的匹配、nonce、防重放和库存事务重新确认。0.1.35 完整填入或
部分填入成功均关闭中央查询层，保留原生容器与右栏，行为与工作台一致。
查看器核心仍不执行内容模组的库存写入。

0.1.34 的 complete_recipe_transfer 增加反馈 code='placed_partial'，配合 ok=False 表示
完整配方尚未配齐，但已有材料已经实际放入。0.1.35 起，适配器应传 ok=True 表示
实际写入成功；placed_partial 表示缺料但已部分写入，不再用于保留查询页。
为兼容 0.1.34 适配器的 ok=False/placed_partial 组合，查看器也按已部分写入关闭当前查询层。
关闭仍校验同一请求、提供方、当前配方、当前容器和活跃界面；旧回执不关闭新页面。
内容模组应以自己的服务端事务成功回执确认后使用该反馈。旧查看器不识别该 code 时返回
False，适配器可使用旧接口接受的反馈码并保留实际成功的 ok=True，完成旧界面的等待状态，
不重发库存写入请求。失败回执保留查询页；成功后部分写入提示通过原生提示显示。
不支持最大放置的机器忽略普通点击时的 Shift 状态；显式请求 maximum=True 仍拒绝。
