# RecipeViewer — 网易版 JEI 风格配方查看器

面向网易版 Minecraft ModSDK 的独立配方查看器。运行包版本 **0.1.35**，公开接入 API **1.7**。
这是基于 JEI 查询与展示设计的独立适配，不是官方 JEI，也不能加载 Java JEI 插件。

## 功能

- 物品列表、名称/ID/模组搜索、配方与用途查询。
- 背包及原生容器侧栏，自定义机器可通过 API 接入。
- 原版工作台填料，以及内容模组可选的机器填料适配接口。
- 声明式配方布局、物品说明、动态查询、显示规则及本机子类型展示。
- 加载世界期间准备目录与列表；具体数据仍受引擎和服务器就绪时间影响。

普通标准工作站配方可自动发现，私有机器配方需要内容模组提供真实数据。自动发现不是任意模组全部配方的枚举保证。

## 使用与接入

运行脚本面向 **Python 2.7 / 网易 ModSDK**，当前适配基线为 PC 构建 `3.9.0.401155`、游戏 `1.21.120`。
`behavior_pack/` 与 `resource_pack/` 组成独立附加包，可在 MC Studio 中作为组件导入。
不要求安装农夫乐事或其他内容模组。

- [API 1.7 完整文档](docs/API_REFERENCE_ZH.md)
- [内容模组接入指南](docs/API_GUIDE_ZH.md)
- [自定义布局](docs/API_LAYOUTS.md) · [物品显示规则](docs/API_DISPLAY.md) · [填料接口](docs/API_TRANSFERS.md)
- [真实客户端测试步骤](docs/API_TESTING_ZH.md)
- [创造栏排序导出工具](docs/CREATIVE_EXPORT.md)
- [可选测试提供方](examples/api17_probe.py)

API 版本与附加包 manifest 版本不同。通过对应侧 ModSDK 的 `ImportModule('RecipeViewer.api')`
可选发现模块，并以 `get_api_version()` / `get_capabilities()` 协商能力。

## 本地检查与打包

开发工具及测试使用 **Python 3.11**，只依赖标准库；测试使用 SDK 替身，不启动 Minecraft。

```sh
python tools/check.py
python -m unittest discover -s tests -v
python tools/build.py --write
```

构建产物写入 `dist/`，只包含两个运行包。打包会重新检查实际脚本、资源与归档内容，
包括已知上架限制；本地检查通过不等于网易云端审核通过。
公开仓库的构建工具不依赖私人开发记录、MC Studio 安装位置或本机账号。

## 状态与边界

当前代码包含界面衔接、右栏高亮、预加载和上架脚本兼容修复。
PC 界面曾由维护者进行人工检查；Android、不同客户端构建及第三方机器仍需独立验收。
任何自动测试数量都不能替代真实客户端的显示、网络及库存守恒验证。

本仓库保留必要的测试输入、公开上游来源和锁文件，不包含个人日志、录屏、部署备份、
MC Studio 工作目录或第三方 SDK 文档镜像。更多说明见 [开发说明](docs/DEVELOPMENT.md)。

## 来源与许可证

上游参考：[`mezz/JustEnoughItems`](https://github.com/mezz/JustEnoughItems)，Minecraft 1.20.1 分支，
固定提交 `80f4b64c27e136db5bed9ff4ea95e20bfd418c6a`。
相关 JEI 源码/纹理的 MIT 版权声明保留于 [LICENSE_JEI.txt](LICENSE_JEI.txt) 及两个运行包。
具体归属见 [来源声明](behavior_pack/NOTICE.md) 与 [移植范围](docs/PORT_MATRIX.md)。
原生游戏纹理和物品图标由游戏提供；此仓库不分发 Minecraft 或网易 SDK 二进制。
公开仓库不改变第三方内容的原有许可；独立适配部分本次未额外授予新的许可条款。
