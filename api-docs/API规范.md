# 围棋 19 路独立高算力 API 规范 v1.0

服务地址：`https://154.40.58.98:8450`。仅 19×19，不改动原网站的匿名轻量引擎。

## 能力与边界

- KataGo 1.18.1 Eigen AVX2，网络 `kata1-b18c384nbt-s9996604416-d4316597426`。比原网页 b6 网络规模大；并未通过对战测定棋力，不宣称全球最强或具体段位。
- CPU 搜索 2 线程，服务 CPU 上限 200%（两核），内存上限 1 GiB，低优先级。无 GPU、无外部收费接口。
- `seconds` 1–60，默认 60；最多 100000 visits。这是搜索预算而非严格墙钟返回时间，神经网络单次计算会超时少许。启动、重放另计，内部单任务硬超时 `seconds+35` 秒；异步排队另计。一个执行中、最多两个等待任务。
- 中国数子、贴 7.5、禁止自杀、位置全局同形禁止。黑先，每次人工落子或 AI 生成均操作当前轮到的一方；不绑定人类执黑/执白，因此调用方应管理轮次。
- 连续两次 pass 结束。盘面存活棋均视为活棋，不自动判死；请先提净死子。无悔棋、让子、读秒、主动取消或认输接口。

## 鉴权与网页接入

所有 `/v1/*` 必须携带：

```http
Authorization: Bearer <私下交付的 API_KEY>
Content-Type: application/json
```

密钥只在私密交付文件中，本文和公开源码不含密钥。密钥代表一个 owner；只能读取和操作该 owner 的棋局、任务、请求日志。跨 owner 返回 404。不要把共享密钥硬编码进公开 GitHub Pages JS；网页用户自行输入并仅保留内存，或由可信后端保管并代理。允许的浏览器 Origin 仅 `https://xiaoyamao.github.io`；CORS 不是鉴权替代品。无 Cookie。

公共无鉴权接口：`GET /health`、`GET /openapi.json`、`GET /docs`、`GET /redoc`。所有接口共享每秒 4 次、突发 40 次令牌桶；超限 429，请指数退避。请求体最大 4096 字节，不允许额外 JSON 字段。TLS 必须验证，不要使用 `-k`。

## 接口列表

| 方法与路径 | 请求 | 成功 |
|---|---|---|
| `POST /v1/games` | `{}` 或 `{"size":19}` | 201，Game |
| `GET /v1/games?offset=0&limit=50` | limit 1–100，offset≥0 | 200，`{items,total,offset,limit}`，items 为 id/created/revision/result |
| `GET /v1/games/{gid}` | 无 | 200，Game |
| `POST /v1/games/{gid}/moves` | `{"revision":0,"point":[3,3]}` | 202，Job |
| `POST /v1/games/{gid}/genmove` | `{"revision":1,"seconds":60}` | 202，Job |
| `GET /v1/jobs/{jid}` | 无 | 200，Job |
| `GET /v1/games/{gid}/sgf` | 无 | 200，UTF-8 SGF 附件 |
| `GET /v1/requests?offset=0&limit=50` | 同上分页 | 200，私有请求记录列表 |

### 坐标与数据

`point=[x,y]`：左上角 `[0,0]`，右下角 `[18,18]`，必须是整数。`point:null` 表示 pass；不接受 GTP 字符串。黑白编号分别为 1/2。

Game 字段：`id`、`created`（Unix 秒）、`revision`（已提交操作数）、`size=19`、`board`（361 个数字，0 空/1 黑/2 白，行优先）、`turn`、`moves`（`[[color,point],...]`）、`captures`、`result`（未结束 null）、`sgf`。

Job 字段：`id,gid,kind,status,created,started,finished,duration_ms,result,error,model,budget`。kind 为 `move` 或 `generate`；status 依次 `queued→running→succeeded/failed`。created/started/finished 为 Unix 秒，尚未发生时 null；duration_ms 是任务开始执行到完成耗时，不含排队。budget 为秒，人工落子为 0。

成功任务 result：`{point,revision,search_seconds,model,budget_seconds}`。人工任务 search_seconds=0；AI 实测搜索耗时并非 visitas 或胜率。失败任务 error 为 `timeout`、`engine_error`、`service_restarted`、`service_stopped` 等。失败不改变棋盘、手数和 revision。

请求日志字段：`id,method,path,started,status,duration_ms,body,model,budget`。id 等于响应头 `X-Request-ID`；HTTP 完成状态和任务最终状态分别查询。202 仅表示任务入队，不表示落子已成功。正在处理的日志 status=0；服务意外重启遗留的 status 标为 599（内部标记，并非实际 HTTP 响应）。日志允许读取自己请求，匿名失败记录仅管理员本机可读。日志只保存 size/revision/point/seconds 白名单值，绝不保存 Authorization、IP、Cookie、原始请求体或密钥。当前查询自身的日志可能暂为 status=0。

## 幂等、版本与异步流程

两个写棋接口必须传 `Idempotency-Key` 请求头：1–100 个 ASCII 字母、数字或 `-_.:`。同 owner 全局唯一，建议 UUID；不同棋局也不可复用。

1. 创建棋局，取 id、revision=0。
2. 人工落子时携带当前 revision 和新幂等键，得到 202/Job id。
3. 每 1 秒 GET 任务；succeeded 后取新 revision，也可重新 GET 棋局。
4. 调用 genmove，携带新 revision 与新幂等键；轮询直到结束。
5. 保存 SGF 或通过列表恢复历史。

完全相同的 owner+幂等键+路径+规范化请求重复调用返回相同 Job，不重复落子，服务重启后仍有效。相同键不同内容 409。旧 revision 409；同局已有等待/执行任务也 409。队列满时 429 且不保留幂等键，可退避后用原键重试。失败任务以原键重试只返回原失败；要重新执行须新键。客户端 HTTP 断开不会取消已入库的任务。

## 示例（密钥由调用环境设置）

```sh
BASE=https://154.40.58.98:8450
# API_KEY 从私密配置读取，不写进公开文件/仓库
curl --fail-with-body "$BASE/v1/games" \
  -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' -d '{}'
# 用响应中的真实 id 替换 GAME_ID
curl --fail-with-body "$BASE/v1/games/GAME_ID/moves" \
  -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: your-unique-request-1' -d '{"revision":0,"point":[3,3]}'
# 轮询真实 JOB_ID；成功后才调用下一步
curl --fail-with-body "$BASE/v1/jobs/JOB_ID" -H "Authorization: Bearer $API_KEY"
# AI 操作示例（确认 revision=1 后）
curl --fail-with-body "$BASE/v1/games/GAME_ID/genmove" \
  -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: your-unique-request-2' -d '{"revision":1,"seconds":60}'
curl --fail-with-body "$BASE/v1/games/GAME_ID/sgf" \
  -H "Authorization: Bearer $API_KEY" -o game.sgf
```

## 错误与持久性

HTTP 错误为 `{"detail":...}`：400 缺少/非法幂等键；401 缺少/错误密钥；403 Origin 不允许；404 对象不存在或非本人；409 版本、幂等、轮次操作冲突/非法棋；413 体积过大；422 JSON/schema/坐标无效；429 限流/队列满/棋局总数达到 10000；500 内部错误。平台连接层过载也可能 503，未必进入应用审计。schema 错误不会回显原始输入。

SQLite WAL + synchronous FULL，棋谱与任务成功提交在同一事务；服务重启后棋局、成功/失败任务、幂等与日志仍在。进程中断的任务标为 failed，不自动重放昂贵任务。数据仅保存在本机私有目录，不上传 GitHub、不自动过期；当前未配置异地备份，不保证磁盘损坏恢复。管理员应定期备份和容量管理；无公开删除接口。

## 验证依据与限制

已通过真实 HTTPS 执行 19 路 4 手（2 次人工、2 次 b18 推理），8 秒预算搜索实耗约 11.043 秒，60 秒预算约 62.717 秒；后者任务执行约 62.799 秒。冷启动首任务另有约 11 秒模型加载。此结果是接口与实际推理验证，不是棋力对战测评。原轻量网站保持独立，未自动切换到此 API。
