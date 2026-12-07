# API 1.2：提供方声明配方布局

布局能力自 API 1.2 加入；当前 API 为 1.7，旧布局数据保持兼容。2026-10-08 按实现复核。
布局只是服务端目录中的经过验证的数据，不执行第三方脚本，不读取文件，不改变库存。
真实 PC / Android 的渲染与触控验收独立于主机 SDK fixture。

## 分类登记和升级

`register_recipe_type(owner, definition)` 新增可选 `layout` 字段。
原有同 ID 冲突拒绝行为保留。新增
`replace_recipe_type(owner, definition)` 用于原子替换一项分类的显示定义：
不存在时登记，完全一致时返回 False，坏布局整体拒绝，不删除已有配方或其他提供方。
传入、导出和公开查询的数据为独立副本。这两个方法属于 get_api 返回的 catalog 对象，
RecipeViewer.api 模块没有 replace_recipe_type 函数。

配方新增可选 `experience`：0–1000000 的有限数值，bool 非法。
未传字段时不插入字段，保留原有目录形状。料理结果在两个显示槽出现，
仍只在 `outputs` 登记一次，不能将显示次数当作产出数量。

```python
# 内容模组服务端加载完成回调内，example:recipes 已登记。
import server.extraServerApi as serverApi
module = serverApi.ImportModule('RecipeViewer.api')
catalog = module.get_api('server', 1) if module is not None else None
definition = {
    'id': 'example:recipes/machine', 'title': u'加工机器',
    'layout': {
        'size': [80, 36],
        'slots': [
            {'role': 'ingredient', 'index': 0, 'position': [0, 9]},
            {'role': 'output', 'index': 0, 'position': [62, 9]}],
        'images': []}}
if catalog is not None:
    catalog.replace_recipe_type('example:recipes', definition)
```

## 布局数据

| 字段 | 规则 |
| --- | --- |
| `size` | `[宽,高]` 整数；宽 18–164、高 18–96，限制在配方区域 |
| `background` | 可选本地纹理裁切定义 |
| `slots` | 1–20 个槽位声明 |
| `images` | 0–8 个装饰/提示图片声明 |
| `hidden_roles` | 可选 `['catalyst']`，用于把机器留在分类图标和完整详情中；食材、工具、容器、产物不得隐去 |
| `center_outputs` | 可选 bool；实际产物在所有产物声明的区域中居中，适合砧板等可变数量产物 |

槽位声明：`role`、`index`、`position` 必填，`size` 可选且默认 `[18,18]`。
`role` 为 ingredient/tool/container/catalyst/output；`index` 是该角色中的序号，
不是全部输入混排的序号。输入序号 0–11、产物序号 0–7。
物品槽每边 16–26 像素，渲染物品保持 16 像素。
`background`、`chance_background` 可选；后一项仅用于概率不是 1 的产物。
没有实际绑定的槽不参与点击；食材区的空槽可以由背景纹理表现。

纹理定义：`texture`、`uv_size` 必填，`uv` 可选且默认 `[0,0]`。
只接受 `textures/` 下的小写本地资源路径，不含后缀，不允许 URL、点段、空段、
绝对路径或表达式。UV 坐标和裁切范围限制在 4096 像素内。
资源由提供方自己的资源包提供，查看器不导入内容模组 Python。

图片声明在纹理定义上增加必填 `position`、`size`，可选纯文字 `tooltip`，
`metric` 可选 time/experience，以当前配方的结构化数据构造提示。
经验为 0 时不显示经验图标。可选 `animation_seconds` 为 0.1–60 的有限数值，
用于横向循环揭示纹理；裁切不改变完整悬停区域。
未知字段、非法数值、越界矩形、过多控件全部拒绝。

所有实际食材、工具、容器和产物必须在布局中绑定。遇到扩展配方超过布局能力时，
该配方回到通用页面，避免静默丢失材料或产物。布局无需展开替代物组合；
现有轮播、点击反查、R/U、触控和数量提示继续复用。
紧凑布局（高度至多 64）可每页显示两条配方，各自独立绑定，切换后清理旧状态。
详情/设置覆盖层按原有焦点与生命周期处理。布局不会启用自定义机器自动填料。

## 版本和传输

布局和经验字段进入现有普通快照、记录流及紧凑传输，接收端再次验证，
完成前保留旧有效目录。服务端和客户端查看器都应更新至包含 API 1.2 的候选。
新提供方对旧查看器须协商 `get_api_version()`；农夫适配器遇到 1.1 时
发布数据目录并移除新字段，保持通用查询页面。

本次接口与农夫接入证据见
本地开发记录（未公开）。
