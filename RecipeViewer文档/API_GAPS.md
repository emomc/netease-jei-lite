# JEI 接口补齐状态与平台边界

2026 年 10 月 7 日。本轮按用户授权补齐原缺项清单的接入接口和后半部分扩展，当前源码为 API 1.7。签名、示例及职责见 [API 1.7 接入接口与扩展](API_EXTENSIONS_ZH.md)。原 JEI 测试组件现已完成 API 1.7 定向包同步，实机验收见 [测试步骤](API_TESTING_ZH.md)。

## 原缺项的当前状态

| 原缺项 | 已实现范围 |
| --- | --- |
| 自定义容器注销 | remove_container 撤回登记、隐藏配置及 JEI 层，保留原生机器窗口 |
| 动态查询主动刷新 | invalidate_recipe_queries 重新读取活动查询，保留列表缓存 |
| 配方或分类隐藏 | hide/show_recipes、hide/show_recipe_types；覆盖分类、R/U、说明、动态与补查结果、对应填料入口 |
| 分类移除 | remove_recipe_type；默认拒绝有关联配方的删除，cascade=True 显式移除关联目录配方 |
| 能力发现 | get_capabilities 返回功能与限额；get_recipe_transfer_capabilities 返回具体声明和入口状态 |
| 本地或按玩家规则 | side/player_id；本机和指定 SDK 玩家各自隔离，卸载或离开后清理 |
| NBT 展示身份 | register/remove_item_subtype_handler 与本地 stack；稳定 UID 区分同 ID/aux 的不同栈，状态查询可收到所选快照 |
| 共用机器填料后端 | 本地服务端后端、纯规划、鉴权执行、回读和失败恢复；内容模组提供真实机器读写、持久化和鉴权 |
| 更细的机器能力声明 | supports_partial、supports_preview、supports_top_up；旧省略字段保留未知状态 |

## 仍需独立规格或真实平台支持的边界

- 任意 NBT 或流体 ingredient 的公共配方匹配，不是展示 UID；公共物品仍为 ID/aux。
- 任意 NBT/extraId 的通用专用图像；原生 userData 只覆盖锁定 SDK 所声明的范围，未知图标降级。
- 自动识别任何机器的真实槽位、读写和交易权限；共用后端仍需内容模组实现真实适配器，布局不是执行权限。
- 私有规则跨世界持久化、单 UID 独立掩码，以及后台自动枚举所有 NBT 实例；本地清单由内容模组更新，单个变体用完整清单替换撤回。
- 引擎多步库存写入的原子性；未确认恢复的凭据不在重连后自动退款，PC/Android 的行为需单独验收。

能力报告显式给出 nbt_recipe_matching=False 和 nbt_transfer=False。原九项接口已实现上述可执行范围，其余平台边界不写成已完成；后续先确定具体 SDK 能力、机器和验收场景。
