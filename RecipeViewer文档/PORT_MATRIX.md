# 固定上游与本轮对照

源提交：80f4b64c27e136db5bed9ff4ea95e20bfd418c6a；逐文件 URL/哈希：upstream.lock.json。
本轮按职责适配，未机械翻译 Java 文件，也不声称完整 Java 插件兼容。

| 上游参考 | 本轮落点 | 状态/差异 |
| --- | --- | --- |
| IModPlugin / IRecipeRegistration | api.py、catalog.py | 提供方→类型→目录登记；Python 数据契约，主版本协商；去重和修订替换为平台适配 |
| IRecipeCategory | 类型与分槽说明 | 固定分页槽位模板；自由 Java GUI 布局未移植 |
| RecipeManager | catalog.py 输入/产物索引 | 替代物、aux、工具/容器/催化剂用途；结果深副本 |
| IIngredientFilter / IngredientFilter | search_items、Browser | 名称、ID、@来源、模组筛选；高级搜索语法、排序配置未覆盖 |
| IngredientListOverlay | screen.py、rv_ui.json | 独立查询页与原生容器自动侧栏，6 列、约 10 行；容器交互实机待验收 |
| 原生平台启动/绘制/网络 | modMain、client/serverSystem、transport | 网易重写；只读分片队列，每 Update 有界发送，没有 Forge/Fabric/JVM 依赖 |
| recipe transfer | transfer.py、serverSystem.py | 0.1.22 支持单份/Shift 最大份数、匹配位置补充、服务端缺料预览和原位回滚；其他工作站及错位材料整理未实现，新增库存行为待实测 |
| cheat / bookmarks | 未实现 | 不提供创造给物或收藏 |
| VanillaPlugin / AnvilRecipeMaker | enchanting.py、operations.py | 固定上游通过铁砧展示附魔书应用；本版提供带条件示例，复杂合并和费用未完整移植 |
| Java custom ingredients | 本轮未实现 | NBT、流体及任意 Java ingredient 不兼容 |
| 标准引擎配方自动发现 | vanilla.py、stations.py、vanilla_seeds.py | 0.1.19 自动覆盖所有命名空间创造栏 ID 的七类标准工作站查询；内容模组不需 API 接入；农夫 JSON 适配测试通过，真实双模组加载待验收 |
| 可选机器提供方 | api.register_recipes、Catalog | API 1.1 一次调用登记默认分类、稳定 ID、修订目录；兼容 v1 底层接口；私有机器仍需主动提供配方数据 |
| Fueling / Composting / 修复 / 饰纹 | special.py、operations.py | 0.1.22 原生燃烧时长、7 种有来源的堆肥材料、原版同类耐久物品修复图示、按已加载标签生成饰纹图示；概率/动态 NBT 与费用未完整覆盖 |
| 加载与覆盖诊断 | wire.py、transport.py、vanilla.py | 紧凑目录、分帧轻量损坏校验；逐项读取记录、按需输入反查、会话隔离和静态目标核对工具；真实加载性能待验收 |
| RecipeManager / runtime 生命周期 | manager.py、catalog.py、streaming.py | 0.1.23 单一查询目录复用来源索引、类型索引缓存、阶段状态；独立记录流避免整份 JSON 屏障。仍依赖 SDK 逐项发现配方，未获得 Java 原生枚举能力 |
| 原生容器与翻页工作量 | screen.py | 0.1.26 两入口统一整页提交；0.1.27 原生配方覆盖层保留宿主并复用控件，取消页面栈往返。真实首开、输入层级与返回动画仍待复测 |
| Android / pocket UI | 触控按钮、分页与尺寸计算 | 基础代码已有，固定中央布局、触控替代操作、软键盘和真机尚未完成验收，不宣称完整手机适配 |

运行包文件归属：所有 RecipeViewer/*.py 和 rv_ui.json 为新平台实现；两个 LICENSE_JEI.txt
保留上游 MIT 原文；两个 NOTICE.md 说明来源。参考 Java 和第三方二进制不打包；
20 个固定来源的原版 JEI MIT UI PNG 原字节保留在资源包，来源/哈希见 reference/jei-ui/sources.json。
P0–P2 未做实机验收；后续按 API、真实提供方和客户端证据逐项更新，不能把局部能力称完整 JEI。
