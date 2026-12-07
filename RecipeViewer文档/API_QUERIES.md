# API 1.5：物品说明与本地状态查询

API 1.7 的新增调用和参数见 [接入接口与扩展](API_EXTENSIONS_ZH.md)；本页保留基础契约及历史演进。

目录保持 API 主版本 1，新增字段和本地客户端适配器为可选能力。API 1.4 的目录与填料调用
继续有效。新字段须双方升级；不要向旧版查看器发送不支持的字段。

服务端普通目录配方可以设置 `information: true`、`title`（最多160字符）和 `note`。
`information` 必须为 bool；省略 title 时采用已登记配方类型的标题。
inputs/outputs 仍需满足原有结构及数量边界，用目标物品参与配方/用途反查。
说明页使用既有文字布局，不展示可制作结果网格，也不自动执行或授予填料能力。information 标记不会撤销所属分类已有的 transfer 声明；说明条目应使用独立且不带 transfer 的类型。当前接入示例见 [网易 JEI API 接入指南](API_GUIDE_ZH.md)。

客户端通过 `RecipeViewer.api.register_recipe_query_handler(owner, callback)` 登记只读适配器。
callback 接收独立副本 `(item, mode)`，普通 item 含规范 ID/aux，mode 为 `recipes` 或 `uses`。
API 1.7 选中本机子类型时还会传 subtype 和可用的 stack；这些是展示快照，不是库存授权。
返回最多32条普通配方结构。查看器只接受该 owner 已登记类型，校验全部字段、所有权及
输入/输出是否匹配本次查询，不接受覆盖已提交配方 ID。异常、超限或坏数据只隔离适配器结果。
登记阶段不要求服务端目录已抵达；执行查询时 owner 及其类型必须存在于当前目录。
每个客户端最多32个 owner；重复同一回调返回 False，新回调会替换该 owner 的旧回调。移除使用 `remove_recipe_query_handler(owner)`。

这是可信本地客户端回调，不随服务端目录/网络传输，也不是远程执行或服务端制作 RPC。
适配器可读取当前本机库存等状态，返回查询展示；不得把展示结果当成材料或交易鉴权。
`InventoryItemChangedClientEvent` 使状态查询过期，下次活动浏览器刷新重新读取；不重建物品总列表。
提供方已从当前目录移除时，其适配器不再参与查询。实时结果不写回公共目录、反向索引或库存。

农夫提供方使用这项接口读取实际 packed-pot 物品，按真实料理和容器显示分装规则。
空锅、未知料理、损坏/过大的 extraId 或无需容器的料理不生成分装卡片。
只显示可取得的实际状态；当前平台实际取菜路径仍为放置厨锅后的容器槽。

```python
# 内容模组客户端加载完成回调内，可选发现查看器。
import client.extraClientApi as clientApi
api = clientApi.ImportModule('RecipeViewer.api')

def query_current_state(item, mode):
    # 读取本机状态并返回自己的 recipe 结构；无结果时返回 []。
    return []

if api is not None and api.get_api('client', 1) is not None:
    api.register_recipe_query_handler('my_mod:recipes', query_current_state)
```

源码证据与测试入口：`tests/test_provider_queries.py`；普通目录信息参与真实记录流传输、
文字渲染、R/U 反查，动态数据只保留在本机视图。主机 fixture 不代替 PC/Android 验收。
