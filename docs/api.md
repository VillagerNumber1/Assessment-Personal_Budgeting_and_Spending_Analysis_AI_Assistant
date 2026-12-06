# 接口一览

共 32 个接口（含首页 `/`；`/docs` 自动文档里是 31 个 API 操作，因为首页不放进 OpenAPI）；
下表 30 行，`/api/settings` 和 `/api/queries` 的读、写各合成了一行。
都挂在 FastAPI 上，`/docs` 里能直接点开试。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/` | 返回单页界面 |
| GET | `/api/summary?month=2026-11` | 某个月的支出 / 收入 / 结余 / 预算 + 最近 10 条 |
| GET | `/api/stats?month=2026-11` | 分类聚合 + 近 6 个月趋势 |
| POST | `/api/budget` | 给某个月单独设预算；传 0 或 null 就是清除，回到跟随默认 |
| GET | `/api/transactions?limit=10&offset=0` | 流水分页，返回 `{items, total, limit, offset}` |
| GET | `/api/transactions/locate?start=…&end=…` | 这段账在流水第几页（查账后自动跳页用） |
| POST | `/api/transactions` | 记一笔，支持一句话多个分句 |
| PATCH | `/api/transactions/{id}` | 改「做了什么 + 金额」 |
| DELETE | `/api/transactions/{id}` | 软删除 |
| POST | `/api/transactions/{id}/restore` | 撤回删除 |
| POST | `/api/query` | 自然语言查账，返回结果和 DSL |
| GET | `/api/operations?limit=60` | 操作历史 |
| POST | `/api/operations/{id}/undo` | 撤销一次操作 |
| DELETE | `/api/operations/{id}` | 清掉一条历史记录 |
| GET / POST | `/api/queries` | 查账历史：问过些什么 |
| DELETE | `/api/queries/{id}` | 删掉一条查账历史 |
| POST | `/api/transcribe` | 音频转文字（multipart） |
| POST | `/api/receipt` | 小票 / 截图 OCR：读成**一条或多条**草稿，不入库。multipart：单张用 `file`、多张用 `files`（一次最多 6 张，每张 8 MB 以内）；响应 `{ok, count, items[], errors[]}`，`items` 结构与导入预览的行一致 |
| POST | `/api/import/preview` | 上传 CSV / xlsx，只解析不入库（multipart，8 MB 以内） |
| POST | `/api/import/commit` | 确认导入：重新校验每一行，去重后写库 |
| GET / POST | `/api/settings` | 读写运行时设置 |
| GET | `/api/background` | 当前卡片背景图；上传的优先，没有就回落到内置 `default.jpg`，都没有才 404 |
| POST | `/api/background` | 上传 / 替换卡片背景（multipart，png / jpg / webp / gif，8 MB 以内） |
| DELETE | `/api/background` | 删除上传的背景，回落到内置默认背景（没有内置图才回到纯渐变） |
| GET | `/api/sounds` | 哪些音效可用 |
| GET | `/api/weather` | 看板娘天气：IP 定位 + 免费天气接口；失败返回 `{ok:false}`，前端退回随机台词 |
| GET | `/api/music` | BGM 信息：标题 / 描述 / 歌词 / 来源（自定义 / 本地默认 / 网易云在线） |
| GET | `/api/music/file` | 返回自定义或本地默认 BGM 文件（支持 Range；在线默认不经过这个接口） |
| POST | `/api/music` | 导入自定义 BGM（multipart，40 MB 以内；标题取文件名） |
| DELETE | `/api/music` | 重置：删掉导入的，回到网易云在线默认（本地有 `music.*` 时优先本地） |

## 几个约定

- **写接口都过校验层**：金额、日期、月份、类别在 `app.py` 里统一检查，手打、语音、OCR、导入的数据一视同仁
- **删除是软删除**：`DELETE` 只打时间戳，`POST .../restore` 或操作历史的撤销都能恢复
- **错误返回人话**：4xx 的 `detail` 直接给页面展示，例如「日期格式不对：写 2026-11-23 或 2026-11-23 14:30」
- **模型只出结构**：`/api/query` 返回 DSL，SQL 由 `query.py` 拼，用户输入不进 SQL 字符串

具体请求体字段可以直接看 `/docs`；设计上的取舍见 [design.md](design.md)。
