# 一次接入：从已有创造配置导出 JEI 排序

通用工具是 `tools/export_creative_catalog.py`，使用 Python 3，在构建时运行。
不在游戏内执行，不要求导入查看器或内容模组代码，不修改原生创造配置、物品、配方或模型。
作者维护已有创造配置即可；排序数据由工具导出，不再维护第二份物品顺序表。

在查看器项目目录执行（路径可以指向任意内容模组工程）：

```powershell
# 默认只读预览
python tools/export_creative_catalog.py --project-root "D:/MyMod"

# 显式生成资源包元数据
python tools/export_creative_catalog.py --project-root "D:/MyMod" --write

# 构建或 CI 中检查是否遗漏更新
python tools/export_creative_catalog.py --project-root "D:/MyMod" --check
```

也可把这一个脚本复制到模组自己的 tools 目录。它只依赖 Python 标准库。
默认工程结构为 behavior_pack / resource_pack；目录名称不同可指定
`--behavior-pack BP --resource-pack RP`（必须位于该工程内）。
`--namespace my_mod` 可只导出一个命名空间；默认自动拆分全部已声明命名空间。
`--report evidence/creative_export.json` 保存来源文件 SHA256、警告、输出文件与是否写入。

## 自动读取和规则

- 读取 `netease_tab/**/*.json` 的分类顺序与 sort_by_identifier，
  `netease_group/**/*.json` 的组内列表；组内顺序保留。
- 读取行为包 netease_items_beh、netease_blocks 及 items/blocks 定义的创造分类和注册标志；
  支持 menu_category 和 item_catalog 的明确列表。资源包旧物品定义仅用于一致性校验，
  不用它恢复被行为包隐藏的状态。
- sort_by_identifier=true 时，按分组首个物品 ID 与未分组物品 ID 排列外层；
  不按每个成员 ID 重排组内列表。同一原生组跨命名空间时，排序键仍来自整个原生组。
- 自动排除明确隐藏的状态、原版命名空间覆盖，不合成未声明的 aux 0。
  未分组且没有原生位置规则的物品保留游戏内 SDK 回退，并在报告中提示。
- 接受 JSON / JSONC 注释与尾逗号，保留字符串里的 URL、引号和注释样式文字。

输出自动放到 `resource_pack/modconfigs/recipe_viewer_creative/<namespace>.json`，
格式与当前查看器读取协议兼容，仅提供位置，不把物品添加到游戏或创造栏。
连续未分组物品会合并为排序用的内部记录；这不会在 UI 中增加实际分组或折叠入口。

原生分页规则的来源：[网易分页文档](https://mc.163.com/dev/mcmanual/mc-dev/mcguide/20-%E7%8E%A9%E6%B3%95%E5%BC%80%E5%8F%91/15-%E8%87%AA%E5%AE%9A%E6%B8%B8%E6%88%8F%E5%86%85%E5%AE%B9/13-%E8%87%AA%E5%AE%9A%E4%B9%89%E7%89%A9%E5%93%81%E5%88%86%E9%A1%B5.html)。
公开网页可用性不能当作实机行为证明；相应规则已用配置夹具与实际农夫配置校验。

## 构建接入与限制

在模组原有生成器执行完成后追加一次 --write；发布前执行 --check。
完整校验全部输入后才写文件。写入前复核来源哈希，以工程内短期文件锁防止并发导出；
出现中途 I/O 失败时恢复已写内容，并清理本次自己的暂存文件。
已有其他导出任务的锁/暂存文件、符号链接输出、来源漂移、重复/矛盾定义、混合分类组、
未知物品引用以及运行时容量超限均停止，不能静默生成错误位置。
工具不删除旧命名空间文件，不执行包同步，也不访问 Minecraft 或 Studio 运行目录。

多个配置文件之间的引擎注册顺序没有已核对保证，因此采用稳定文件路径顺序并报告警告；
有 sort_by_identifier 的分页使用其明确规则。完全由脚本生成的私有创造菜单、未声明分类
或未分组/未排序的物品无法从 JSON 恢复精确位置，继续采用既有 SDK 类型归组。
工具解决重复维护排序表的问题，不宣称能读取任意模组的运行时私有数据。

测试入口：`tests/test_creative_exporter.py`；当前证据与交付状态见
`evidence/creative_exporter_20261007/README.md`。
