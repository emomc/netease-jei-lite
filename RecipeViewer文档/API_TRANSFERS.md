# API 1.4：可选一键填料接口

API 1.7 的新增调用和参数见 [接入接口与扩展](API_EXTENSIONS_ZH.md)；本页保留基础契约及历史演进。

当前接入概览和 0.1.35 回执行为见 [网易 JEI API 接入指南](API_GUIDE_ZH.md)。本页保留接口最初加入时的背景，以下预览和反馈码已补齐当前扩展。

2026-10-06。本扩展保留 API 1.3 的自定义容器注册、目录容量调整，以及
API 1.2 的布局定义。主版本仍为 1，省略 `transfer` 的旧提供方不变。
服务端和客户端查看器应使用同一候选；内容模组在接入前检查 `get_api_version()`。

## 原生 2×2 / 3×3

以下 viewer 明确指 `rv.get_api('server', 1)` 返回的目录对象，不是 RecipeViewer.api 模块；须已登记 my_mod:recipes 提供方。服务端分类声明：

```python
viewer.register_recipe_type('my_mod:recipes', {
    'id': 'my_mod:recipes/workbench', 'title': u'工作台',
    'transfer': {'handler': 'native_crafting',
                 'contexts': ['inventory_screen', 'crafting_screen'],
                 'supports_max': True}})
```

配方必须提供已有的 `grid` / `grid_counts`，所有输入角色必须为 ingredient。
无序原生合成的一份配方中，每个非空格的 `grid_counts` 必须为 1；同种材料
需要多个时，应在多个格子引用该输入槽，总数仍由输入槽 `count` 表示。
引擎返回的无序材料 `count` / `num` 会按这个规则展开，超过 9 格拒绝。
原生装填拒绝旧的压缩布局；Shift 份数在此单份布局上计算。
旧版已经填错且与新布局不匹配的工作台不会被自动重排，需先取回材料再装填。
修复证据及检查入口见 无序合成重复材料修复（本地开发记录未公开）。
普通点击放入一份，Shift 可请求最大份数；`supports_max=False` 时拒绝批量请求。
提供方应声明实际原生配方，接口仅移动输入材料，不执行配方、不创建产物。

查看器原生工作台分类保留默认支持。第三方分类必须显式声明；名称像“工作台”
或拥有合成格字段都不会单独获得执行权限。
服务端只接受真实 SDK 玩家、提交过的配方 ID、已登记能力、允许的上下文和
请求序号；不使用客户端传来的输入/产物。原有防重放、限频、库存快照、
回读与失败恢复继续使用，库存写入仍仅在 `transfer.py`。

客户端公开入口：

- `can_transfer(recipe_id, context)`：当前配方/上下文是否有可用填料入口。
- `request_recipe_transfer(recipe_id, context, max_transfer=False)`：按 ID 发起请求。
- 页面上的“＋”调用同一入口。成功返回表示请求已接受，不是库存已经写入。

## 自定义机器：请求适配器

机器的真实库存、位置、容器与扣料逻辑由内容模组服务端持有。
查看器不会从目录或网络数据执行函数，也不会把自定义机器导向原生库存 RPC。

服务端分类增加声明：

```python
viewer.replace_recipe_type('my_mod:recipes', {
    'id': 'my_mod:recipes/mill', 'title': u'磨坊',
    'transfer': {'handler': 'provider',
                 'contexts': ['mill_screen'], 'supports_max': False}})
```

`contexts` 是调用/实际画布的上下文名称，可为原生短名、`namespace.screen` 或
`namespace:path`。它只是路由值，不是容器访问权限。原生机器写入方式仅接受
`inventory_screen` / `crafting_screen`。每个声明至多八个唯一上下文。
已有 `register_container('my_ui.mill_screen')` 可把模组自己的原生容器画布接入查看器；
声明的上下文应与该画布对应的实际名称一致。

内容模组客户端注册本地函数：

```python
# 用 clientApi.ImportModule('RecipeViewer.api') 发现，未安装时继续原玩法。
def request_fill(recipe_id, context, maximum, ticket):
    # current_machine 由本模组维护；不是从查看器目录推导。
    system.NotifyToServer('my_mod_fill_request', {
        'recipe': recipe_id, 'ticket': ticket, 'machine': current_machine,
        'maximum': maximum, 'context': context})
    return True

api.register_recipe_transfer_handler(
    'my_mod:recipes', 'my_mod:recipes/mill', request_fill,
    preview=lambda recipe_id, context: u'点击向当前磨坊发送填料请求')
```

适配器没有注册时，“＋”不显示。请求回调只收到配方 ID、上下文、最大份数标记、
UI 请求票号，不收到可直接执行的目录配方或任意目标玩家。
返回 True 表示本模组接受请求；返回 False 或抛出异常会释放查看器等待状态。
可选预览返回 512 字符以内的单行纯文字，或 `{'text':提示, 'missing_inputs':[输入槽索引]}`。索引按已发布 recipe.inputs 总列表从 0 开始，不是布局同角色内序号；仅悬停当前「＋」时显示缺料标记。异常时使用通用提示。
回调属于已安装模组的本地代码，不是来自目录的函数名/代码串。

示例未提供库存执行器；若接入共用后端，还需独立维护单调事务 request，不能把 UI ticket 当成库存事务序号。
服务端接收 `my_mod_fill_request` 后必须使用 SDK 真实发送者，重新核对实际
方块/机器、玩家距离与维度、活跃容器归属、启用配方、库存和请求顺序；
按本模组机制扣料、逐槽确认、守恒并处理失败回滚。
既有厨锅等模组不能仅凭新增声明就跳过这些检查。
本轮没有自动接管农夫厨锅的现有填料后端。

客户端收到本模组真实服务端回执后：

```python
api.complete_recipe_transfer('my_mod:recipes', ticket, ok,
                             'missing_items' if not ok else 'unavailable')
```

`ok` 必须为 bool，票号必须匹配该提供方尚未完成的请求。
反馈码可为 unavailable/missing_items/placed_partial/container_closed/recovery_required。0.1.35 起实际部分写入成功使用 `ok=True, code='placed_partial'`，关闭同一中央查询层并提示仍缺料；兼容旧适配器的 False/placed_partial 组合，同样按已实际写入处理。未写入的缺料失败使用 False/missing_items。
成功仅在仍是同一活跃查看器、配方和上下文时关闭页面；其他页面保持不变。
旧票号、重复回执、错误提供方及超时后已释放的请求不被接受。
票号只关联 UI，不认证库存事务，不能代替内容模组服务端验证。

退出时调用 `remove_recipe_transfer_handler(owner, type_id)`。
重复相同登记为无操作，冲突要求先移除；最多 64 个本地适配器，世界卸载时清理。

## 打开与兼容

`open_viewer(item=None, mode='recipes', context=None)` 保留原来的无参数调用。
可选参数用于设定查询物品和路由上下文；它保持原有菜单焦点限制，
不会凭一个上下文字符串抢占其他菜单。正在展示的页面可更新选择和上下文。
自定义原生容器入口优先使用已登记画布的覆盖层。

未知字段、代码串、重复上下文、非法最大份数标记等在登记/调用阶段拒绝。
目录传输仍为数据副本；失败不混入旧目录。
核查入口：`tests/test_transfer_interface.py`，显示修复入口：
`tests/test_explanatory_alignment.py`；阶段证据在
本地开发记录（未公开）。
