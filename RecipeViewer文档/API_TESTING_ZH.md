# API 1.7 测试步骤

测试提供方不会随 JEI 生产包自动装入组件。本页按 API 1.7 提供真实客户端的显示、网络和容器验收步骤；主机检查数量与结果以对应候选的 evidence 记录为准，不把历史批次的通过数量当成当前验收结果。

## 先做普通游戏回归

1. 完全关闭旧测试端，再从原 MC Studio 测试组件重新启动。只关 JEI 页面或退到菜单不会可靠重载 Python 模块。
2. 按 J 打开页面，分别搜索中文名称、物品 ID 和模组名，翻页、关闭后再打开。
3. 对面包查配方，对小麦查用途；点材料继续反查，检查分类、替代材料和图标。
4. 打开工作台，普通点击「＋」填一份，再测 Shift 最大放置、已有匹配材料补充和缺料红底。核对背包减少量等于输入增加量，JEI 没有直接生成产物。
5. 若同时启用农夫，测试厨锅查询、红底、已有材料部分填料和成功后关闭查询层。这只证明旧厨锅接入未回归，不能证明新共用机器后端已经接入厨锅。

记录正常／异常，失败时记下物品或配方 ID、操作顺序、背包及机器前后数量、截图和当次客户端／服务端日志。PC 通过后，Android 的触控、尺寸和输入法仍需单独验证。当前上架兼容包不再自行生成 recipe_viewer_*.jsonl 或 _coverage.jsonl，应保存引擎/MC Studio 提供的实际日志，并记录截图和操作过程；没有这些旧开发文件不代表模组没加载。

## 新接口需要测试提供方主动调用

新增 API 不会自动生成一个测试按钮。已提供可选助手 [api17_probe.py](../examples/api17_probe.py)，仅操作测试目录和显示状态，不写真实库存。把该文件复制到你独立测试附加包的脚本包，例如 YourTestScripts/api17_probe.py，再从测试附加包现有调试按钮或事件调用下列函数。

在服务端 LoadServerAddonScriptsAfter 后调用 `probe.server_setup(serverApi)`，客户端脚本加载完成后调用 `probe.client_setup(clientApi)`。两端都要成功发现 RecipeViewer 系统；不要在模块顶层硬导入 JEI。助手会拒绝 API 低于1.7或系统尚未就绪的情况。

```python
# YourTestScripts 替换为测试附加包自己的 Python 脚本包名。
from YourTestScripts import api17_probe as probe

# 服务端加载完成回调内：
capabilities = probe.server_setup(serverApi)
print('[API17 TEST] ' + str(capabilities['api_version']))  # 预期 (1, 7)

# 客户端加载完成回调内，单独调用：
# probe.client_setup(clientApi)
```

助手不会自动把自身装入 JEI。不要把上述服务端和客户端调用混在同一侧，也不要假定普通聊天框能执行 Python。若当前没有测试附加包，需要先接这两个加载回调及逐项触发入口；仅启动游戏只能做上一节的基础回归。

## 按步骤测试显示和查询

准备后搜索 `rv_api_test:marker`，应看到 API测试标记；打开其配方应有静态说明卡和动态状态 A。标记是测试目录条目，不是游戏中已注册物品，缺失图标为预期，不应出现在真实背包中。

每次只触发一步，等待目录收到和页面刷新后观察：

| 测试侧与调用 | 预期 |
| --- | --- |
| 客户端 `probe.client_state(clientApi, u'B')` | 当前动态说明改为 B，不必换回调或制造库存变化 |
| 服务端 `probe.server_recipe_visible(serverApi, False)` | 静态说明消失，动态说明仍在；传 True 恢复 |
| 服务端 `probe.server_type_visible(serverApi, False)` | 整个测试分类及两张卡消失；传 True 恢复 |
| 客户端 `probe.client_item_visible(clientApi, False)` | 本机右栏标记消失；另一玩家应保持可见；传 True 恢复 |
| 服务端 `probe.server_item_visible(serverApi, False, player_id)` | 只对指定真实 SDK 玩家隐藏；另一玩家仍可见；传 True 恢复 |
| 客户端 `probe.client_variant_demo(clientApi)` | 搜索 API测试纸张，出现 A、B 两条，同 ID/aux 但 UID 不同，不应合并 |
| 客户端 `probe.client_variant_demo(clientApi, False)` | 两条人工变体撤回，原版纸张保留 |
| 服务端 `probe.server_remove_type(serverApi, False)` | 因有关联配方而抛 ValueError，旧目录保留；测试按钮应捕获该预期错误 |
| 服务端 `probe.server_remove_type(serverApi, True)` | 分类及其目录配方移除；真实游戏配方不受影响；重新 server_setup 可恢复测试目录 |

“只对一个玩家”必须用两个客户端检查。一个客户端看到了变化，不能证明隔离正确。规则下发有请求间隔和分帧处理，观察时先等接收完成，避免同一帧连续隐藏又恢复。

纸张 A/B 使用人工测试栈，只验证 UID 去重、名称和撤回。真实 NBT 接入还要将实际库存读取的栈交给自己的 UID 回调，再检查物品状态变化后的清单更新；不能把人工纸张测试写成真实 NBT 读取或所有 NBT 图像都通过。

## 容器注销与共用机器后端

这两类接口必须有真实测试容器，不能靠上述说明目录验收。

容器注销：用自己的完整 namespace.screen 登记；打开机器确认 JEI 侧栏和中央层可用，再调用 remove_container。预期只移除 JEI 层，原生机器窗口保持可操作；另一已登记容器仍有 JEI；重复注销返回 False，重新登记后恢复。

共用后端：按 [API 1.7 文档](API_EXTENSIONS_ZH.md) 为测试机器实现七个真实方法，并从内容模组已鉴权的服务端事件调用 execute_machine_transfer。旧厨锅当前有自己的后端，不能仅凭厨锅「＋」成功判断共用后端通过。

在专用测试存档逐项测试：

| 场景 | 验收点 |
| --- | --- |
| 材料齐全 | 放一份；背包扣除与机器增加逐种物品相等；输出槽不由 JEI 写入 |
| 缺一种材料 | 若声明支持部分填料，放入已有材料并返回 placed_partial；不支持时保持不变 |
| 最大放置与已有输入 | 只有声明支持时可用；遵守堆叠上限，保留已有匹配材料 |
| 错位、异物或复杂栈 | 拒绝覆盖；库存和输入保持原状 |
| 容器关闭、距离或维度变化 | validate 拒绝；没有库存写入 |
| 重复请求、频繁请求 | 不重复扣料，不重复放入 |
| 模拟写失败 | 在专门测试后端注入失败；只有目标已确认恢复才返还来源，无法确认时保留恢复凭据 |
| 带恢复凭据重新连接 | 阻止新填料，不自动赠回材料；按记录人工核对后处理 |

故障注入使用专门测试后端和存档，不需要修改 JEI 生产代码。多步 SDK 写入不具备引擎事务原子性，因此必须记录失败前后的真实数量，不能只看 UI 提示。

## 清理和报告

完成后调用客户端 `probe.client_cleanup(clientApi)`、服务端 `probe.server_cleanup(serverApi)`，并移除测试附加包的加载调用。注销自己登记的测试容器及机器后端。测试 owner 均以 rv_api_test 开头，不删除其他提供方。

主机测试入口为 tests/test_api_completion.py、test_display_overlays.py、test_machine_backend.py。它们是可重跑的 SDK fixture 检查；真实结果按本页场景另记，不以包哈希或Python3通过代替实机验收。
