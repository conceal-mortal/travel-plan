# 智能旅行助手

基于 **LangGraph** 的多智能体旅行规划服务。用户输入目的地、日期与偏好，
系统并行检索高德地图的真实 POI / 天气数据，再由 LLM 编排成可执行的每日行程，
并通过 SSE 实时推送生成进度。

> 本项目的 v2 版本是一次彻底重构：从 `hello-agents` 框架迁移到 LangGraph，
> 删除全部假数据兜底逻辑，把"看起来能用"改造成"数据是真的"。
>
> 相关文档：
> - [docs/REFACTOR.md](docs/REFACTOR.md) — v1 的问题清单与重构决策
> - [docs/DESIGN.md](docs/DESIGN.md) — 前端视觉方案（测绘稿）与断点
> - [docs/PROJECT_EXPERIENCE.md](docs/PROJECT_EXPERIENCE.md) — STAR 形式的项目复盘

---

## 目录结构

```
01/
├── backend/                    # FastAPI + LangGraph 服务
│   ├── app/
│   │   ├── config.py           # Pydantic Settings，按文件路径定位 .env
│   │   ├── core/               # 日志、统一错误类型
│   │   ├── models/schemas.py   # 全部 Pydantic 数据模型
│   │   ├── services/           # 高德 / LLM / Unsplash 客户端
│   │   ├── agents/             # LangGraph 状态、节点、图定义
│   │   └── api/                # 路由、中间件、异常处理器
│   ├── tests/                  # pytest 测试（159 用例）
│   ├── requirements.txt
│   └── run.py                  # 入口脚本
└── frontend/                   # Vue 3 + Vite（无 UI 框架，组件手写）
    ├── public/favicon.svg      # 应用图标
    ├── src/
    │   ├── styles/tokens.css   # 设计变量（纸色/墨色/信号绿/字阶/间距）
    │   ├── styles/base.css     # reset + 排版基线 + 图纸纹理
    │   ├── ui/                 # 手写控件：Field/TextInput/DateField/SelectField/
    │   │                       #   ToggleGroup/AppButton/Notice/Meter/Skeleton/Toast
    │   ├── components/AppIcon.vue  # 统一线性 SVG 图标（不使用 emoji）
    │   ├── services/api.ts     # HTTP + SSE 客户端
    │   ├── utils/amap.ts       # 高德 JS API 加载（含安全密钥）
    │   ├── utils/exportPlan.ts # 行程导出图片 / PDF
    │   ├── views/Home.vue      # 行程单表单 + 真实进度
    │   └── views/Result.vue    # 行程详情 + 按天路线图
    └── vite.config.ts
```

---

## 快速开始

### 1. 配置密钥

复制模板并按需填写：

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

| 变量 | 位置 | 说明 |
| --- | --- | --- |
| `AMAP_API_KEY` | backend | 高德**Web 服务** key，用于 POI / 天气 / 路线 |
| `LLM_API_KEY` | backend | DeepSeek（或任意 OpenAI 兼容服务）的 key |
| `LLM_BASE_URL` | backend | 默认 `https://api.deepseek.com` |
| `LLM_MODEL_ID` | backend | 默认 `deepseek-chat` |
| `UNSPLASH_ACCESS_KEY` | backend | 可选，缺失时景点图片回退到占位图 |
| `VITE_AMAP_WEB_JS_KEY` | frontend | 高德 **Web 端 (JS API)** key |
| `VITE_AMAP_SECURITY_JS_CODE` | frontend | 上面那个 key 配套的**安全密钥** |

> ⚠️ **高德需要申请两个不同类型的 key**：Web 服务 key 给后端调 REST API，
> Web 端 (JS API) key 给浏览器加载地图。两者不通用。
> 2021-12-02 之后申请的 JS API key 必须配合安全密钥 `securityJsCode` 使用，
> 否则地图会报 `INVALID_USER_SCODE`。

### 2. 启动后端

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt

python run.py
```

服务监听 `http://127.0.0.1:8000`，交互式文档在 `/docs`。

### 3. 启动前端

```bash
cd frontend
npm install
npm run dev
```

打开 `http://localhost:5173`。开发环境下 `/api` 由 Vite 代理到后端，
无需配置 CORS 或写死后端地址。

---

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/trip/plan` | 生成行程（一次性返回，约 10-12 秒） |
| `POST` | `/api/trip/plan/stream` | 生成行程（SSE 流式进度） |
| `GET` | `/api/trip/health` | 真实探测高德 + LLM 连通性 |
| `GET` | `/api/poi/search` | POI 文本搜索 |
| `GET` | `/api/poi/detail/{poi_id}` | POI 详情 |
| `GET` | `/api/poi/photo` | 景点图片（Unsplash） |
| `GET` | `/api/map/poi` | 地图 POI 搜索 |
| `GET` | `/api/map/weather` | 天气预报（未来 1-4 天） |
| `POST` | `/api/map/route` | 路径规划（驾车 / 步行 / 骑行） |
| `POST` | `/api/map/day-route` | 按天路线：当天景点串联成一条真实道路 polyline |
| `GET` | `/api/map/health` | 高德服务健康检查 |
| `GET` | `/health` | 进程存活（不探测外部依赖） |
| `GET` | `/ready` | 配置就绪检查 |

### SSE 事件格式

```
data: {"type":"progress","stage":"resolve_city","message":"解析目的地城市","progress":10}

data: {"type":"result","data":{...TripPlan...}}

event: end
data: {}
```

进度百分比保证**单调递增**：三个检索节点并行执行，共享 25%–70% 的进度区间，
无论哪个先完成都不会让进度条倒退。

---

## 架构

### 工作流图

```
START
  └─> resolve_city          解析城市 → adcode / citycode / 中心坐标
        ├─> fetch_attractions  ┐
        ├─> fetch_hotels       ├─ 三个节点并行
        └─> fetch_weather      ┘
              └─> generate_plan   LLM 从候选中挑选并编排日程
                    └─> validate  校验天数 / 景点数 / 餐食 / 天气
                          ├─ 通过 → END
                          └─ 失败 → fail → 抛 PlanGenerationError
```

### 关键设计决策

**LLM 只做编排，事实数据一律来自高德。**
LLM 的输出契约只包含"选哪个景点、待多久、写什么描述"，
坐标、地址、评分、POI ID 全部在 `_merge_plan` 阶段从高德检索结果回填。
LLM 编造的景点名会被直接丢弃，不会出现在最终行程里。

**失败就报错，绝不返回假数据。**
旧实现在任何异常时都会调用 `_create_fallback_plan()` 生成
`"杭州景点1"` 这类占位景点、硬编码北京坐标 `116.4/39.9`，然后以
HTTP 200 返回——用户完全无法分辨数据真假。现在所有失败路径都显式抛出
`PlanGenerationError`，由统一异常处理器转成 502 + 结构化错误体。

**没有 MCP 子进程。**
旧实现通过 `uvx amap-mcp-server` 启动 MCP 子进程调用高德，
在 Windows 上依赖 PATH 中的 `uvx`，且工具发现失败时静默降级为空工具列表，
导致所有工具调用落空却不报错。现在直接用 `httpx` 调高德 REST API。

**高德 API 的三个坑（已在代码中规避并加测试）**

1. 景点检索不能带 `types` 参数。`keywords=博物馆&types=110000` 会返回公园，
   不带 `types` 才返回真正的博物馆。见 `amap_service.search_attractions`。
2. 天气接口必须传 `adcode`（如 `330100`），传城市名会返回空。
3. 骑行路线走 `/v4/direction/bicycling`，响应外壳是
   `{"errcode": 0, "data": ...}`，与 v3 的 `{"status": "1", ...}` 不同。
4. 要拿到沿道路的形状点，请求必须带 `extensions=all`，否则响应里只有
   距离和耗时，没有 `steps[].polyline`。

---

## 地图：按天显示路线

地图上**只显示当前选中那一天的景点与路线**。切换方式有三种，都指向同一个
`selectedDayIndex`：向下滚动时由 `IntersectionObserver` 自动选中当前读到的那一天、
点某天标题旁的「在地图上查看」、或点地图卡片标题里的「第 N 天」徽标。

**为什么路线由后端算。**
当天 3 个景点需要 2 段路线，如果前端逐段请求，一天就要发 2 个并发请求；
高德个人 key 约 3 QPS，多天切换时必然触发 `CUQPS_HAS_EXCEEDED_THE_LIMIT`。
`POST /api/map/day-route` 一次收下当天全部坐标，后端串行规划并按坐标对缓存，
前端切天只发 1 个请求，且第二次切回同一天直接命中缓存。

**切换天数不重建地图。**
`map.destroy()` + `new AMap.Map()` 会闪白并丢掉用户的缩放位置。
这里只清除上一天的 marker 与 polyline（`map.remove(...)`），再画新的一天的。

**分段失败降级而不是整体失败。**
某一段规划不出来（例如两点太近、无步行路线）时跳过该段并置
`degraded: true`，前端把折线画成锈红虚线（`--rust`），图版下方提示
"N 段未能规划"，而不是让整条路线消失。

**编辑后自动重算。**
删除景点、上下移动景点顺序都会作废该天的路线缓存并立即重绘。

---


## 测试

```bash
cd backend
pytest                  # 159 用例，约 16 秒
pytest -v               # 详细输出

# 覆盖率（coverage 已列在 requirements.txt）
coverage run --source=app --omit="*/__init__.py" -m pytest -q
coverage report -m
```

当前覆盖率：**85%**（1390 条语句，202 条未覆盖）。`app/agents/graph.py`、`app/agents/state.py`、`app/core/errors.py` 为 100%，`app/models/schemas.py` 与 `app/services/trip_planner_service.py` 为 99%。

测试不依赖网络：高德接口用 `respx` 拦截，LLM 用假模型替换。
覆盖的重点是**回归性质的行为**：

- 坐标必须来自高德，LLM 编造的景点必须被丢弃
- 上游失败必须返回 5xx + `success: false`，绝不能 `success: true` + 空列表
- 并行节点乱序完成时进度必须单调递增
- `fail_node` 必须抛异常，不得返回假数据
- 餐饮 POI（火锅店、茶馆）不得出现在景点列表
- 距市中心超过 40 公里的远郊景点被过滤
- 按天路线的 polyline 必须解析出真实路径点，分段失败要降级而非整体失败

---

## 环境变量参考

### backend/.env

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | 智能旅行助手 | 服务名 |
| `DEBUG` | `false` | 开启热重载 |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | 监听地址。服务无认证，**默认只监听回环地址**；改成 `0.0.0.0` 会让同网段任何人访问，仅在需要手机连局域网调试时临时使用 |
| `CORS_ORIGINS` | `http://localhost:5173,...` | 逗号分隔 |
| `LLM_TIMEOUT` | `90` | 秒 |
| `LLM_MAX_RETRIES` | `2` | |
| `LLM_TEMPERATURE` | `0.3` | |
| `AMAP_TIMEOUT` | `15` | 秒 |
| `AMAP_MAX_RETRIES` | `2` | |
| `AMAP_MIN_INTERVAL` | `0.35` | 请求最小间隔（秒），约 2.8 QPS |
| `AMAP_MAX_CONCURRENCY` | `2` | 并发上限 |
| `LOG_LEVEL` | `INFO` | |
| `LOG_JSON` | `false` | 生产环境建议开启 |
| `RATE_LIMIT_PER_MINUTE` | `10` | 每 IP 每分钟可调用 `/api/` 的次数。**`0` 表示关闭**；`/health`、`/ready`、`/docs` 不受限制 |

> 高德个人 key 有 QPS 限制（约 3 次/秒），多偏好并发检索会触发
> `CUQPS_HAS_EXCEEDED_THE_LIMIT`。代码里用时间槽限速 + 指数退避重试处理。

> `RATE_LIMIT_PER_MINUTE` 是服务自身对客户端的保护：一次行程生成要打
> 十余次高德接口并调用一次 LLM，无限流时一个脚本就能把配额烧光。
> 触发时返回 `429` + `Retry-After`，响应体仍是统一错误结构。

---

## 已知限制

- **天气预报只覆盖未来 4 天**。行程日期超出范围时不会编造天气，
  而是在 `plan.warnings` 里明确说明。
- **远郊景点会被过滤**（距市中心 > 40 公里），如都江堰、安仁古镇。
  这些景点需要单独安排一日游。
- **前端 `vite build` 未在沙箱环境验证**（esbuild 子进程被禁），
  但 `vue-tsc --noEmit` 类型检查通过、SFC 编译检查通过。
- **行程不落库**：结果通过 `sessionStorage` 在页面间传递，刷新 `/result` 会丢。
- **无认证机制**：限流只按 IP 做粗粒度保护，多用户场景需接入真实的
  身份体系与配额。公网部署前请确认 `HOST` 与反向代理的访问控制。
