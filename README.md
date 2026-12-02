# JSep · Travel Assistant

对话式出行助手：规划行程、查路线、找餐馆。前端 Vue 3，后端 FastAPI + LangGraph，
地图能力通过高德 MCP 提供。

## 快速开始

在根目录 `.env` 配好四项：

```bash
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://api.deepseek.com
AMAP_API_KEY=...
POSTGRESQL_URL=postgresql://user:pass@localhost:5432/db
```

启动后端：

```bash
uvicorn app.main:app --port 8000
```

启动前端：

```bash
cd web
npm install
npm run dev
```

打开 http://localhost:5173 。

## 不用数据库

```bash
DATABASE_BACKEND=memory uvicorn app.main:app --port 8000
```

进程退出后会话记录清空，适合本地调试。

## 目录

```
app/        FastAPI 入口、路由、图装配、持久化
agents/     主 Agent 与子 Agent，提示词在 main_agent/AGENTS.md
services/   数据访问与高德 MCP 接入
web/        前端
```

## 已知限制

- 「路线」tab 是占位，地图渲染尚未接入
- 不支持重新生成（后端没有对应接口）
- 同一会话开两个窗口会互相覆盖执行记录
