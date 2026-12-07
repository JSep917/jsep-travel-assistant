# JSep · Travel Assistant

对话式出行助手：规划行程、查路线、找餐馆。前端 Vue 3 + TypeScript，后端 FastAPI + LangGraph，
地图能力通过高德 MCP 提供。

主 Agent 负责理解需求、拆任务、调度三个能力子 Agent（地理 / 周边 / 路线），
过程中可以停下来等用户确认，也可以被中断后接着跑。

<img src="docs/images/approval.png" width="860" alt="工具级人工审批" />

> 子 Agent 调地图接口前先中断，确认后才执行，用查询动作验证审批链路。

<img src="docs/images/timeline.png" width="860" alt="展开的执行过程" />

> 一轮里说了什么、调了哪些工具、派了哪些子 Agent、各自花了多久，都可以展开看。

## 快速开始

前置：Python 3.11+、Node.js（地图能力由 npx 拉起的 MCP 服务提供）。

```bash
pip install -r requirements.txt
```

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

打开 http://localhost:5173 ，接口文档在 http://localhost:8000/docs 。

## 不用数据库

没有数据库时，用内存后端快速试跑（不落库，重启即清空）：

```bash
DATABASE_BACKEND=memory uvicorn app.main:app --port 8000
```

## 目录

```
app/        FastAPI 入口、路由、图装配、持久化
agents/     主 Agent 与子 Agent
  runtime/    建图、工具执行包装、中断修复、上下文压缩
  main_agent/ 主 Agent 的工具与提示词（AGENTS.md）
  subagents/  子 Agent 配置（YAML）与装配
services/   数据访问与高德 MCP 接入
web/        前端
docs/       截图等文档资源
```

## 已知限制

- 「路线」tab 是占位，地图渲染尚未接入
- 不支持重新生成（后端没有对应接口）
- 同一会话开两个窗口会互相覆盖执行记录
- 写操作还没有幂等键，中断恢复时依赖审批位置来保证不重复执行
