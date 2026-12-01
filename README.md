# 个人记账与消费分析 AI 助手

> 2026 GDUF 人工智能工作室二轮考核 · 方向一（AI 应用）
>
> 一句话 / 一张小票 → 结构化账目 → SQLite → 统计 / 查账 / 预算

## 项目简介

传统记账要逐笔选分类、填金额，几周之后就没人再打开。这个项目让用户**说一句话**
（「昨天打车 32」）完成记账，系统自动解析金额、日期、类别并入库；查账时也**问一句话**
（「上个月吃饭花了多少」），不用在筛选器里点半天。

**设计底线：数字不经过模型。** 模型（含规则解析器）只负责把自然语言翻译成结构化查询，
所有金额和统计都由 SQL 算出——页面上的数字永远能和数据库对上。

![主界面](assets/main.png)

> 截图用的是 `samples/demo.csv` 那套演示数据，不是真实账目。

## 现在到哪了

MVP 四项全部打通：**自然语言记账 + 小票 OCR、自动分类与统计、自然语言查账、预算与超支提醒**。
在这之上补了账单导入（CSV / Excel，带勾选和筛选）、AA 平摊、查账跳页、操作历史与撤销。

| 能力 | 说明 |
| --- | --- |
| 记账 | 一句话 → 金额 / 日期 / 时刻 / 类别；规则优先、模型兜底；支持语音、多笔和 AA |
| 小票 OCR | 图片 → 金额 / 商户 / 时间；进编辑框确认后才入库，读不出就直说 |
| 导入 | 微信 / 支付宝 / 通用 CSV、Excel；先预览，可筛选勾选，按（时间 + 金额 + 文字）去重 |
| 查账 | 「问题 → DSL → SQL → 一句话」；认不出就问模型，再不行说没看懂 |
| 统计与预算 | 分类横条、近 6 个月趋势；默认预算只影响未来月份；快超支前提醒 |
| 记账卫生 | 整数分、软删除、操作留痕 66 天、可撤销；编辑有修改史 |
| 上手引导 | 没账时首页三张卡（说一句 / 拍小票 / 导账单）+「设置 → 使用说明」 |

想直接看效果：起服务后导入 `samples/demo.csv`（225 条模拟账单，覆盖 9~11 月），
卡片、统计、查账立刻就有数据。

## 环境要求

- **Windows 10 / 11**（开发环境；服务端本身跨平台）
- **Python 3.14**（开发环境 3.14.8，依赖见 `requirements.lock.txt`）
- 麦克风（可选，语音记账用）
- Docker（可选，容器化部署用）

## 快速开始

```powershell
# 1. 建虚拟环境
python -m venv .venv

# 2. 装依赖（requirements.txt 已指向国内镜像）
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3.（可选）语音 / 小票 OCR 需要 key
copy .env.example .env
#    编辑 .env，填 DEEPSEEK_API_KEY=sk-xxxx

# 4. 启动——双击 start.bat，或：
.\.venv\Scripts\python.exe -m uvicorn app:app --reload --port 8000
#    http://127.0.0.1:8000       记账页面
#    http://127.0.0.1:8000/docs  自动生成的接口文档
```

**不配密钥也能跑**：打字记账、统计、查账、账单导入全部可用；语音和小票 OCR
依赖云端识别，没 key 时会明确提示「缺少 API Key」。

### 容器化

```powershell
copy .env.example .env      # 密钥通过 env_file 注入容器
docker compose up -d --build
# 浏览器打开 http://127.0.0.1:8000
docker compose down
```

数据库和录音通过 `volumes` 挂在 `./data`，**删容器不会丢账**。
镜像只装 `requirements-web.txt` 的精简依赖，不含本地模型 / 桌面端重依赖。

> 国内构建提示：拉基础镜像超时可设 `BASE_IMAGE=镜像加速地址`；
> 容器内 pip 连不上源时，`docker-compose.yml` 里的 `network: host` 已帮你绕开 WSL2 的 DNS 问题。

## 配置密钥

密钥**不进代码、不进仓库**，只放在本地 `.env` 里（`.env.example` 是空模板）。
界面上填的 key 存到 `data/settings.json`，跟着数据卷走；优先级：
**`data/settings.json` > `.env` > 代码默认值**。

没配 key 时首页顶部会有一条提醒（可关闭）：语音和小票 OCR 用不了，
记账、统计、查账、导入照常。

语音识别只走 DeepSeek 云端；本地模型（whisper）已移除，原因见
[docs/design.md](docs/design.md)。小票 OCR 与 LLM 共用同一个 key、同一个云端接口。

## 怎么用

- **第一次用**：还没有账目时，首页给出三张卡（说一句 / 拍小票 / 导账单），点一下进对应流程；
  关于使用说明，可翻阅「设置 → 使用说明」。
- **记账**：聊天框写一句（「昨天打车32」）→ 回车 / ↑，下方回显「理解为：交通 · −¥32.00 · 日期」。
  支持时刻、多笔拆分、AA 平摊；「最近」「月底」这类模糊日期会被拦下，不替你编日期。
- **查账**：标题右边搜索框（「上个月吃饭花了多少」）→ 答案和解析贴在下面；
  问具体某天（「10月1日花了多少」）会把卡片和流水翻到那天。看不懂不瞎答。
- **小票 / 截图**：回形针、拖图或 **Ctrl+V** → 读出金额 / 商户 / 时间 →
  编辑框确认才入库。可试 `samples/receipt_demo.png`。

  ![小票 OCR 确认](assets/ocr.png)

- **导入账单**：回形针 / 拖文件 / **Ctrl+V** / 右下角「导入」，支持 CSV、Excel；
  先预览（可筛选、勾选、全选 / 反选），只导勾中的。

  ![导入预览](assets/import.png)

- **预算**：卡片右栏或「设置 → 预算」；85% 转黄、95% 转红，超支直接写「超支 ¥xxx」。
- **编辑 / 删除 / 撤销**：流水右侧；删错了去「历史记录」撤销，操作留痕 66 天。
- **设置**：右下角齿轮：主题与背景图、预算、模型（API Key）、历史记录、使用说明。

## 目录结构

`app.py` 接 HTTP，`parser.py` / `llm.py` / `receipt.py` / `importer.py` 把各种输入变成账目草稿，
`storage.py` 落 SQLite，`query.py` 把问题变成 SQL，`templates/index.html` 是整个前端。

逐文件说明见 [docs/structure.md](docs/structure.md)。

## 接口一览

31 个接口，按资源分组的清单（含参数和返回要点）见 [docs/api.md](docs/api.md)。
FastAPI 自动生成的文档在 `/docs`，可以直接点开试。

## 设计要点

- **数字不经过模型**：问题 → DSL → 代码拼 SQL；聚合函数和类别都在白名单里，
  用户输入一个字符都不会拼进 SQL。
- **规则优先，模型兜底**：能认的毫秒级解决；缺金额 / 类别才问 DeepSeek，
  模型返回值全部当不可信输入再校验一遍。
- **看不懂就说不懂**：不硬答、不偷偷退回「这个月」；日期不合法直接拒绝。
- **金额一律整数「分」**，方向单独存 `kind`，不靠正负号。
- **时间区间左闭右开**：带时分的账不会在月末漏掉；说不清的日期不猜。
- **软删除 + 版本快照**：每次增改删都留操作记录，可撤销、可看修改史。
- **导入先预览、服务端再校验**：勾选只决定导哪几条，不是免检。
- **小票 OCR 只负责读**：金额和日期仍过校验层，确认后才入库。
- **可选的东西不能成为阻塞**：音效、看板娘、预算出问题，记账主流程照常。

详细实现和踩坑记录见 [docs/technical.md](docs/technical.md)；
设计取舍见 [docs/design.md](docs/design.md)；看板娘单独放在 [docs/live2d.md](docs/live2d.md)。

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

52 个用例，只用标准库 `unittest`：**不联网、不碰 `data/app.db`**——临时库在 `.test-tmp/`，
跑完自动清掉，评审在自己机器上跑不会弄脏数据。

覆盖：解析（金额 / 时间 / 类别 / AA）、查账时间范围与模型输出白名单、预算区间、
CSV / Excel 导入、小票 OCR 校验层、接口层金额与日期校验。

## 已知限制

- 小票 OCR 只认打印小票和清晰截图；手写、折痕、反光会明说读不出，PDF 账单还没做。
- OCR 依赖云端：没 key 或接口不通时只提示「没读懂」，不影响记账 / 语音 / 导入。
- 导入只认 `.csv` / `.txt` / `.xlsx` / `.xlsm`；老 `.xls` 请先另存为 `.xlsx` 或 CSV；
  多工作表时自动挑行数最多的那个。
- 导入预览不能逐行改：读错的导完后在流水里编辑，或去「历史记录」撤销。
- AA 只按句子里写的人数平摊，不会自动把「我」算进去。
- 语音只有云端，要联网、要配 key；本地模型已移除（模型 1.5 GB、镜像也装不下）。
- 查账是规则版：覆盖常见问法，没覆盖的问一次模型，再不行就说没看懂。
- 账目时间精度不统一：老账只到天，新账可能到分；钟点查询会提示「还有 N 笔没记时间」。
- 单机、单人、无并发；SQLite 文件锁足够，不适合多用户。
- 前端是单文件 `templates/index.html`；真拆要动 Live2D 生成脚本，取舍写在
  [docs/design.md](docs/design.md)。长截图 / PDF 账单导入也没做。

## 团队分工

| 学号 | 姓名 | 分工 |
| --- | --- | --- |
| 261733251 | 吕东泽 | 前后端全栈：需求拆解、FastAPI 接口、SQLite 存储、规则解析、查账 DSL、前端页面与交互、Docker 部署 |
| 待补充 | 张子睿 | 答辩 PPT 制作与现场答辩 |

## 文档与路线

- 开发路线 / 交付清单：[ROADMAP.txt](ROADMAP.txt)
- 设计取舍与未完成部分：[docs/design.md](docs/design.md)
- 详细技术说明：[docs/technical.md](docs/technical.md)
- 接口清单：[docs/api.md](docs/api.md)
- 逐文件说明：[docs/structure.md](docs/structure.md)
- 看板娘：[docs/live2d.md](docs/live2d.md)

## 附：Legacy_OutOfDate 里是什么

桌面原型已经冻结，只作演进留档：`gui.py`（Tkinter 界面）、`recorder.py` / `sfx.py`（录音、音效）、
`main.py`（最早的命令行版）、`run_desktop.bat`、`SmallestVertify.py`（早期字幕工具）、
`download_model.py`（旧版 whisper 模型下载），以及 `WHISPER.md`（本地 whisper 的静音过滤记录，
主程序已移除）。

**新功能一律只进网页版。**
