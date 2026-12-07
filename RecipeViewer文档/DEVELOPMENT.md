# 独立仓库开发说明

## 目录

- `behavior_pack/RecipeViewer/`：Python 2.7 运行逻辑。
- `resource_pack/`：JSON UI、JEI 来源纹理与语言文件。
- `docs/`、`examples/`：API 1.7 接入与示例。
- `tests/`：标准库 unittest 检查和 SDK 替身。
- `tests/fixtures/`：用于重现排序和生成数据检查的必要输入；不含玩家状态或部署信息。
- `tools/`：Python 3.11 检查、确定性归档与创造排序工具。
- `reference/`：JEI MIT 参考材料与小型测试数据。

运行代码与首次公开时的已检查候选包保持逐文件一致。独立仓库只对文档链接、构建脚本和
测试数据位置进行了便携化处理。原始工作区的历史证据、设备路径及部署脚本不随仓库公开。

## 依赖与检查

构建和测试只使用 Python 标准库，无 pip/npm 依赖或依赖安装步骤。
使用 Python 3.11；当前 Python 2 语法检查依赖其自带的 lib2to3，因此不以 Python 3.13+ 为工具基线。
ModSDK 仅存在于游戏运行环境，测试通过替身替代它。

```sh
python tools/check.py
python -m unittest discover -s tests -v
python tools/build.py --write
```

归档过程先检查源文件，再逐文件核对写入内容和已知禁用 API，不读取本地私人审核清单。
`dist/` 被 Git 忽略，不会把旧打包文件混入源码提交。

## 来源复核

`upstream.lock.json` 和 `sdk.lock.json` 保留来源 URL、固定提交及内容摘要。
JEI 参考文件随仓库保留。SDK 文档镜像未公开，默认检查仍核对其锁定 URL/提交，
如果本地已有镜像则核对内容摘要。需要完整来源复核时可运行：

```sh
python tools/fetch_sdk_reference.py
python -c "import sys; sys.path.insert(0, 'tools'); from check import check; check(strict_references=True)"
```

下载脚本是显式网络操作，不在测试/打包时自动运行。下载的 SDK 文档受其原有条款约束，
`reference/sdk/` 被 Git 忽略。

运行模块 creative_order.py 的历史 provenance 注释仍保留原始记录名称，以保持运行包字节一致；
公开仓库对应的可复核输入位于 `tests/fixtures/creative_order/`。其游戏标识符与排列数据
只用于兼容性检查，不包含玩法实现或游戏二进制。

## 修改边界

不要通过目录或回调数据执行任意代码；实际填料必须由服务端验证身份、容器和物品守恒。
先运行变更相关的测试，再运行发布检查。界面、触控、多人和真实库存行为需另行验收。
本仓库的工具不自动启动游戏，不写入 MC Studio 组件或世界。

私人 MC Studio 部署工具及其两份专用进程/复制测试不属于公开仓库；运行逻辑与打包测试保留。
旧加载测试已按当前预加载契约更新：UI 创建前允许准备物品数据，仍避免重复扫描服务器配方。
