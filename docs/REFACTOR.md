# 重构说明

本文记录 v1 → v2 的重构动机、发现的缺陷与关键决策，便于后续维护者理解
"为什么代码是这样写的"。

---

## 一、v1 的问题清单

原始版本（基于 `hello-agents` 框架）可以正常启动、能返回 HTTP 200 的行程计划，
但**返回的数据绝大部分是假的**。按严重程度分级如下。

### P0 — 阻断性问题

#### 1. 5 个真实密钥明文提交到仓库

`backend/.env.example` 与 `backend/.env` 内容完全一致（SHA256 相同），
`frontend/.env.example` 与 `frontend/.env` 同样一致。泄露的密钥包括：

| 密钥 | 文件 | 影响 |
| --- | --- | --- |
| `LLM_API_KEY`（DeepSeek） | backend/.env.example:7 | 账单被盗刷 |
| `UNSPLASH_ACCESS_KEY` | backend/.env.example:26 | 配额被耗尽 |
| `UNSPLASH_SECRET_KEY` | backend/.env.example:27 | 同上 |
| `AMAP_API_KEY` | backend/.env.example:30 | 高德配额被盗用 |
| `VITE_AMAP_WEB_JS_KEY` | frontend/.env.example:7 | 前端 key 泄露 |

此外 `frontend/.gitignore` 只忽略 `.env.local` 和 `.env.*.local`，
**不忽略 `.env`**，因此 `frontend/.env` 里的 key 会被直接提交。

更严重的是 `frontend/.env:5` 的 `VITE_AMAP_WEB_KEY` 与后端
`AMAP_API_KEY` **是同一个值**——服务端 key 被打包进了浏览器 JS 产物，
任何人都能从 devtools 里读出来。而这个变量在代码里零引用，完全是多余的。

> **v2 处理**：`.env.example` 全部改为占位符；删除冗余的 `VITE_AMAP_WEB_KEY`；
> 补齐两个 `.gitignore`；新增仓库根 `.gitignore`。
> **但密钥轮换必须由仓库所有者本人在各控制台完成**，改文件不等于密钥失效。

#### 2. MCP 工具链静默失效

v1 通过 `MCPTool(name="amap", server_command=["uvx", "amap-mcp-server"])`
启动子进程调用高德。实际运行时：

- `MCPTool.__init__` 从不传 `expandable` 参数，基类默认 `False`，
  所以工具无法展开成子工具（作者在 `trip_planner_agent.py:175` 手工
  `self.amap_tool.expandable = True` 打了补丁）。
- 即使强行设 `True`，`_discover_tools()` 内部
  `except Exception: self._available_tools = []` 会吞掉**所有**异常。
- 于是注册表只注册了一个名为 `amap` 的裸工具，三个子 agent 的
  `list_tools()` 都只返回 `['amap']`。
- 提示词里却硬编码要求 LLM 输出 `[TOOL_CALL:amap_maps_text_search:...]`。

结果：agent 找不到 `amap_maps_text_search`，回复"系统提示找不到这个工具"，
但没有任何异常抛到上层——服务照常返回 200。

#### 3. `[TOOL_CALL:...]` 是自创伪协议，框架根本不识别

`hello_agents` 0.2.9 里没有任何解析 `[TOOL_CALL:xxx:args]` 文本的代码。
框架的工具调用走 `FunctionCallAgent` 的 OpenAI 原生 `tool_calls` 机制，
而 v1 用的是 `SimpleAgent`（纯对话路径）。也就是说**即使工具注册成功，
提示词里这个协议也永远不会被触发**。这是比第 2 条更根本的设计错误。

#### 4. `amap_service.py` 四个方法全是 TODO

```python
# 原代码 amap_service.py:86-87
# TODO: 解析实际数据
return []
```

`search_poi` / `get_weather` / `plan_route` / `geocode` 全部如此：
调用 MCP 工具拿到结果后 `print(result[:200])` 然后返回空列表。
所有依赖它的 REST 端点因此**永远返回空数据**。

#### 5. asyncio 事件循环冲突

`MCPTool.run()` 内部用 `asyncio.get_running_loop()` 判断是否已在事件循环中。
FastAPI 的 `async def` 端点本身运行在事件循环里，而 `amap_service` 的方法是
同步阻塞调用，于是 `asyncio.run()` 直接抛
`RuntimeError: asyncio.run() cannot be called from a running event loop`，
又被 `except Exception: return f"异步操作失败: {e}"` 吞成字符串。

最终 `GET /api/poi/detail/B0FFH` 返回：

```json
{"success": true, "message": "获取POI详情成功",
 "data": {"raw": "异步操作失败: asyncio.run() cannot be called from a running event loop"}}
```

**把内部错误包装成 HTTP 200 + success=true**，调用方完全无法察觉失败。

#### 6. 失败时生成假数据

`_create_fallback_plan()` 在任何异常时生成：

- 景点名 `f"{city}景点{j+1}"`（"杭州景点1"、"杭州景点2"）
- 坐标 `116.4 + i*0.01 + j*0.005` / `39.9 + i*0.01 + j*0.005`
  ——**北京天安门的坐标，任何城市都是这个值**
- 餐名 `f"第{i+1}天早餐"`

然后以 HTTP 200 返回。用户看到的"行程"全是编造的。

#### 7. 同步阻塞 60-100 秒

`async def plan_trip` 里同步调用 `agent.plan_trip()`，四个 agent 串行执行。
实测一次请求耗时 **102.5 秒**，期间整个事件循环被堵死——并发请求
`GET /health` 延迟从 <50ms 涨到 **65.2 秒**。

#### 8. 三个端点直接报错

| 端点 | 症状 |
| --- | --- |
| `/api/trip/health` | 恒 503 `'MultiAgentTripPlanner' object has no attribute 'agent'`（`trip.py:78` 访问了不存在的 `agent.agent`） |
| `/api/map/health` | 恒 `{"status":"healthy","mcp_tools_count":0}`——工具数为 0 却报健康 |
| `/api/poi/search` | 恒返回空列表但 `success: true` |

#### 9. 前端缺少高德安全密钥

`Result.vue:793` 只传了 `key`，全项目没有 `_AMapSecurityConfig`。
2021-12-02 之后申请的 JS API key **必须**配合 `securityJsCode`，
否则地图必然报 `INVALID_USER_SCODE` 加载失败。

### P1 — 严重影响可用性

| # | 问题 | 位置 |
| --- | --- | --- |
| 10 | `frontend/.env` 的 `VITE_AMAP_WEB_KEY` 是服务端 key 被打包进前端 | `frontend/.env:5` |
| 11 | `api.ts` 用绝对地址 `http://localhost:8000`，`vite.config.ts` 配的 `/api` 代理完全不生效 | `api.ts:4`、`vite.config.ts:13-21` |
| 12 | `Result.vue:435` 硬编码 `fetch('http://localhost:8000/api/poi/photo?...')`，绕过 `api.ts` 与 `VITE_API_BASE_URL` | `Result.vue:435` |
| 13 | 假进度条：`setInterval` 每 500ms +10%，与后端真实进度无关 | `Home.vue:262-277` |
| 14 | 导出图片 / PDF 两段逻辑近乎逐行重复（各约 140 行） | `Result.vue:496-631`、`:633-786` |
| 15 | `useCORS: true` + `allowTaint: true` 同时开启 → canvas 被污染，`toDataURL` 抛 `SecurityError` | `Result.vue:608`、`:745` |
| 16 | 地图中心点写死北京 `[116.397128, 39.916527]` | `Result.vue:799` |
| 17 | 天气图标写死 `☀️` / `🌙`，不随 `day_weather` 变化 | `Result.vue:267`、`:274` |
| 18 | `config.py:11` 的 `load_dotenv()` 无参数，靠调用栈找 `.env`。从仓库根启动时静默不加载，随后报 `AMAP_API_KEY未配置`，但错误信息不提示"你可能在错误目录启动" | `config.py:11` |
| 19 | `main.py:39` 的 `print(f"🚀 ...")` 在 GBK 控制台抛 `UnicodeEncodeError`，服务直接起不来 | `main.py:39` |

### P2 — 数据正确性

| # | 问题 | 位置 |
| --- | --- | --- |
| 20 | `start_date` / `end_date` 是裸 `str`，`"2025/12/01"` 这类非法格式照样通过校验 | `schemas.py:13-14` |
| 21 | `parse_temperature` 解析失败静默返回 0 | `schemas.py:119-130` |
| 22 | `day_temp` 后端是 `Union[int, str]`，前端声明 `number`，类型不一致 | `schemas.py:114`、`types/index.ts:63` |
| 23 | 多选偏好只用了第一个（`preferences[0]`） | `trip_planner_agent.py:281-292` |
| 24 | 天气只给未来 4 天，行程日期超出时静默丢弃 | `nodes.py` |
| 25 | `/api/map/route` 的 `response_model` 是 `RouteInfo`，实际返回 `{}` | `map.py:128-132` |
| 26 | `unsplash_service` 用同步 `requests.get`，`client_id` 走 query string（会进日志/Referer） | `unsplash_service.py:35` |
| 27 | `requirements.txt` 无 `requests`（靠传递依赖）、无版本上限 | `requirements.txt` |

### P3 — 代码质量

| # | 问题 | 位置 |
| --- | --- | --- |
| 28 | `@app.on_event("startup")` / `("shutdown")` 已废弃 | `main.py:35`、`:60` |
| 29 | `Query(..., example=...)` 已废弃（应 `examples`），导入期触发 `FastAPIDeprecationWarning` | `map.py:24/25/67` |
| 30 | CORS `allow_credentials=True` + 显式 origins 组合不当 | `main.py:21-27` |
| 31 | `dayjs` / `@ant-design/icons-vue` 未在 `package.json` 声明，靠传递依赖 | `package.json` |
| 32 | `config.py:42-44` 的 `openai_*` 三个字段是死配置（实际用 `LLM_*`） | `config.py:42-44` |
| 33 | `unsplash_secret_key` 全项目零引用 | `config.py:39` |
| 34 | `index.html` 引用 `/vite.svg` 但文件不存在（404） | `index.html` |
| 35 | 路由无懒加载、无 404 兜底 | `main.ts` |
| 36 | `_build_planner_query` 提示词编号重复（两个 "3."） | `trip_planner_agent.py:318-319` |

---

## 二、关键决策与理由

### 决策 1：用 LangGraph `StateGraph`，而不是 LangChain `AgentExecutor`

原项目本质是**固定流水线**（检索景点 → 检索天气 → 检索酒店 → 编排），
不是开放式 agent 循环。`StateGraph` 的显式节点 + 并行 fan-out + 条件边
更贴合这个形状，也更容易做单元测试（可以单独测每个节点）。

`AgentExecutor` 让 LLM 决定调用顺序，在这里反而引入了不确定性——
而原项目的失败恰恰就来自"LLM 以为自己调用了工具"。

### 决策 2：直连高德 REST API，彻底删除 MCP 子进程

实测确认 `https://restapi.amap.com/v3/place/text` 等接口用现有 key
完全可用且稳定。而 MCP 方案：

- 依赖 PATH 中有 `uvx`（实测 `shutil.which('uvx')` 返回 `None`）
- 子进程启动失败时静默降级为空工具列表，不报错
- 多一层进程间通信，调试困难

用 `httpx.AsyncClient` 直连后，一次行程的高德调用从"全部失败"
变成约 10 次真实请求，总耗时 10 秒。

### 决策 3：LLM 只做编排，事实字段一律从高德回填

这是修复"假数据"的核心。LLM 的输出契约（`_LLMPlan`）只包含
"选哪个景点、待多久、写什么描述、预算多少"，
**不含坐标、地址、评分、POI ID**。这些字段在 `_merge_plan` 里
按名称（含子串容错）从高德检索结果回填：

```python
# nodes.py:_merge_plan
matched = attraction_index.get(pick.name) or _fuzzy_lookup(pick.name)
if matched is None:
    # LLM 编造的景点，直接丢弃
    continue
```

测试 `test_llm_hallucinated_attraction_is_dropped` 锁定这个行为。

### 决策 4：失败显式抛错，删除所有 fallback 假数据

`fail_node` 现在抛 `PlanGenerationError`，由统一异常处理器转成：

```json
{"success": false, "code": "plan_generation_failed",
 "message": "...", "detail": {...}, "request_id": "..."}
```

HTTP 502。宁可让用户看到明确的错误，也不给一份看起来完整的假行程。

### 决策 5：进度条用 SSE 真实推送

`POST /api/trip/plan/stream` 用 `graph.astream(stream_mode="updates")`
拿到每个节点的完成事件，转成 SSE。前端用 `fetch` + `ReadableStream`
手写解析（`EventSource` 只支持 GET，无法发 JSON body）。

进度单调性的处理：三个检索节点并行，各自完成时间不确定。
如果按"完成顺序"分配固定百分比，进度会倒退（实测出现过
10% → 45% → 55% → **30%**）。改成三个节点**共享 25%–70% 区间**：

```python
progress = max(progress, _PARALLEL_BASE + _PARALLEL_SPAN * done // 3)
```

`max()` 保证无论完成顺序如何都不倒退。测试
`test_progress_is_monotonic_for_any_completion_order` 遍历三种顺序验证。

### 决策 6：高德调用加全局限速

高德个人 key 约 3 QPS。多偏好并发检索（3 个关键词同时打）
会触发 `CUQPS_HAS_EXCEEDED_THE_LIMIT`。解决方案是**时间槽预约**：

```python
async def _throttle(self) -> None:
    async with self._slot_lock:
        now = loop.time()
        wait = max(0.0, self._next_slot - now)
        self._next_slot = max(now, self._next_slot) + self._min_interval
    if wait > 0:
        await asyncio.sleep(wait)
```

配合 `Semaphore` 限并发 + 限流错误指数退避重试，实测不再报 QPS 错误。

---

## 三、重构后修复的两个数据质量缺陷

这两条是重构**之后**实测才发现的，值得单独记录。

### 缺陷 A：偏好直接当检索词 → 火锅店被当成景点

实测 `keywords=美食&types=110000` 返回"过桥西施过桥米线""小福鲤成都火锅"，
但它们的 `type` 字段是 `风景名胜;风景名胜相关;旅游景点`——高德在
keywords 与 types 同时出现时**按 types 返回周边 POI 而忽略关键词语义**。

更典型的证据：`keywords=博物馆&types=110000` 返回的全是
"交子公园""桂溪生态公园"等公园；**不带 types** 才返回
"交子金融博物馆""立巢航空博物馆"等真正的博物馆。

修复分两层：

1. `PREFERENCE_KEYWORDS` 把偏好翻译成能搜到景点的关键词
   （美食 → 美食街 / 小吃街；历史文化 → 博物馆 / 古迹）
2. `search_attractions` 不再传 `types`，改为按高德自己给的分类过滤
   （`POIInfo.is_attraction_like`，排除餐饮服务 / 地名地址信息 / 商务住宅）

### 缺陷 B：远郊景点被塞进市区行程

实测成都市中心到"灌县古城文旅特色商业街区"63.3 公里（属都江堰）、
"安仁古镇"43.0 公里、"彭派百里画廊"76.4 公里。这些在行政区划上算成都，
但塞进 2 天市区行程完全不现实。

修复：`MAX_ATTRACTION_DISTANCE_KM = 40.0` + `_haversine_km()` 过滤。
全部超距时保留原结果并记 warning，避免"过滤完没数据了"。

---

## 四、测试策略

159 个用例，全部不依赖网络（`respx` 拦截高德，假模型替换 LLM）。

重点不是覆盖率，而是**锁定回归行为**：

| 测试 | 锁定的行为 |
| --- | --- |
| `test_backfills_real_coordinates_from_amap` | 坐标来自高德而非 LLM |
| `test_drops_hallucinated_attraction_names` | 编造的景点被丢弃 |
| `test_search_upstream_failure_returns_error_not_empty` | 上游失败不得返回 success=true + 空列表 |
| `test_map_health_reports_degraded_on_failure` | 地图健康检查降级必须 503 |
| `test_progress_is_monotonic_even_when_parallel_out_of_order` | 进度不倒退 |
| `test_raises_instead_of_returning_fake_data` | 失败不得返回假数据 |
| `test_search_attractions_filters_out_restaurants` | 餐饮不进景点列表 |
| `test_search_attractions_does_not_send_types` | 景点检索不得带 types 参数 |
| `test_far_attractions_are_dropped` | 远郊景点被过滤 |
| `test_pads_missing_days_instead_of_silently_dropping` | LLM 少给天数时补齐 |
| `test_get_weather_uses_adcode` | 天气必须传 adcode |
| `test_plan_route_bicycling_uses_v4_path` | v4 响应外壳差异 |

---

## 五、性能对比

| 指标 | v1 | v2 |
| --- | --- | --- |
| 一次行程耗时 | 102.5 秒 | **10-12 秒** |
| 并发请求阻塞 | 65 秒（事件循环被堵死） | 不阻塞（全异步） |
| 景点数据 | 编造（"杭州景点1"） | 真实 POI + 真实坐标 |
| 天气数据 | LLM 编造 | 高德真实预报 |
| 失败时行为 | HTTP 200 + 假数据 | HTTP 502 + 结构化错误 |
| `/api/trip/health` | 恒 503 | 真实探测，正常时 200 |

---

## 六、遗留事项

1. **密钥轮换**：必须由仓库所有者本人在 DeepSeek / Unsplash / 高德
   三个控制台重新生成。已提交到 GitHub 历史的旧 key 永久失效前
   始终有风险。
2. **前端 `vite build` 未验证**：本次开发环境禁止 esbuild 子进程
   （`spawn EPERM`），但 `vue-tsc --noEmit` 与 `@vue/compiler-sfc`
   编译检查均通过。建议在有正常 Node 环境时补跑一次。
3. **行程不落库**：结果走 `sessionStorage`，刷新 `/result` 会丢。
   生产环境应接入数据库 + 行程分享链接。
4. **无鉴权**：已有 `RateLimitMiddleware`（按 IP 的 60 秒滑动窗口，
   由 `RATE_LIMIT_PER_MINUTE` 控制，`0` 关闭，`/api/` 之外不限），
   但这只是配额保护，不是身份体系。多用户场景仍需接入真实认证。
