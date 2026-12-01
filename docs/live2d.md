# 看板娘（Live2D）

> 纯装饰，删掉不影响任何功能。README 只留一句，这里放细节。

## 看板娘只占「提示」这一层，不是功能

页面上的信息分三层，顺序不能反：

```
数据（SQL 统计） → 提示（页面上的字） → 看板娘（把这句话说出来）
```

看板娘站在最外层。**把它整个删掉，上面两层一个字都不会少。**

- 那个「这个月花得有点多了哦」的判断，写在统计卡片里：
  「本月已花到上月整月的 XX%」，超了变黄。看板娘只是把同一句话说出口
- 所有对话都走 `waifuSay()` 一个出口，里面三件事：开关没开就不说、没有看板娘就不说、
  说的时候抛异常就吞掉。所以它挂了，记账那条路完全不知道
- 开关关掉时**连 `<script>` 都不插**，不是"先下载再隐藏"；同时把 `localStorage` 里的位置清掉——
  否则再打开会先回默认位置，一拖又跳回旧位置（这个错位踩过）
- 气泡跟着小人跑：说话 / 拖动 / 窗口缩放都按画布位置实时重算，贴头顶，左右不出屏
- 渲染库（`live2d-widget`）和模型（haru）都从 npm 镜像按需加载，**仓库和 Docker 镜像里一个字节都没有**

这一层专门用 Node 桩子验过 5 种坏情况：没有看板娘 / 开关关着 / `say` 自己抛异常 /
CDN 加载失败（`setEnabled` 抛异常）/ 正常说话（去 HTML 标签、超长截断）。
前四种全部安静退化，不会把异常抛到业务代码。

> 一开始不是这样写的：`paintLive2d()` 曾被塞进 `loadSettings()` 的 `try` 里，
> 它一旦抛错，`catch` 会把设置界面的「已配置 API Key」错误地画成「未配置」——
> 装饰坏了连累功能，正是要避免的情况。现在它单独兜底，Key 状态和主题先生效。

教程里那行「一行 `<script>` 搞定」现在抄不通：它默认的模型源 `fghrsh/live2d_api` 已被 jsDelivr
以「超 50 MB」整包拒绝（403），老后端的静态文件也 404 了。本项目改成走 npm 包路径，
踩坑记录、换模型清单、验收步骤都在 [`live2d/README.md`](live2d/README.md)。

`live2d/waifu.js` 是唯一实现；`templates/index.html` 里
`<!-- live2d:begin -->` 到 `<!-- live2d:end -->` 之间那段是脚本生成的副本，**别手改**：

```powershell
node live2d\build-snippet.js      # 改完 waifu.js 跑一次，同步到 snippet.html 和主页面的 live2d 区块
```

链路：`GET /api/settings` → `d.live2d` → `paintLive2d(on)` → `Live2DWaifu.setEnabled(on)`。


## 构建与改动

live2d/waifu.js 是唯一实现；	emplates/index.html 里 <!-- live2d:begin --> 到 <!-- live2d:end --> 之间是脚本生成的副本，别手改：

`powershell
node live2d\build-snippet.js
`

更多镜像/换模型/验收步骤见 [../live2d/README.md](../live2d/README.md)。
