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

在根目录 `.env` 配好：

```bash
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://api.deepseek.com
AMAP_API_KEY=...
# 内存
DATABASE_BACKEND=memory
# Postgres -> 创建数据库 -> 指定 URL
# DATABASE_BACKEND=postgresql
# POSTGRESQL_URL=postgresql://user:pass@localhost:5432/db
```

启动后端：

```bash
uvicorn app.main:app --port 8000
```

启动前端：

```bash
cd web
npm install  # 首次
npm run dev
```

打开 http://localhost:5173 ，接口文档在 http://localhost:8000/docs 。

## 命令行启动

克隆并进入目录：

```bash
git clone https://github.com/JSep917/jsep-travel-assistant.git
cd jsep-travel-assistant
```

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

$deepseek = Read-Host "DeepSeek API Key"
$amap = Read-Host "AMap API Key"
# 内存
$envText = "DEEPSEEK_API_KEY=$deepseek`nDEEPSEEK_BASE_URL=https://api.deepseek.com`nAMAP_API_KEY=$amap`nDATABASE_BACKEND=memory`n"
# Postgres -> 创建数据库 -> 指定 URL
# $envText = "DEEPSEEK_API_KEY=$deepseek`nDEEPSEEK_BASE_URL=https://api.deepseek.com`nAMAP_API_KEY=$amap`nDATABASE_BACKEND=postgresql`nPOSTGRESQL_URL=postgresql://user:pass@localhost:5432/db`n"
[System.IO.File]::WriteAllText("$PWD\.env", $envText, (New-Object System.Text.UTF8Encoding $false))

uvicorn app.main:app --port 8000
```

Linux / macOS：

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

read -p "DeepSeek API Key: " deepseek
read -p "AMap API Key: " amap
# 内存
printf 'DEEPSEEK_API_KEY=%s\nDEEPSEEK_BASE_URL=https://api.deepseek.com\nAMAP_API_KEY=%s\nDATABASE_BACKEND=memory\n' "$deepseek" "$amap" > .env
# Postgres -> 创建数据库 -> 指定 URL
# printf 'DEEPSEEK_API_KEY=%s\nDEEPSEEK_BASE_URL=https://api.deepseek.com\nAMAP_API_KEY=%s\nDATABASE_BACKEND=postgresql\nPOSTGRESQL_URL=postgresql://user:pass@localhost:5432/db\n' "$deepseek" "$amap" > .env

uvicorn app.main:app --port 8000
```

验证：`http://127.0.0.1:8000/health` 返回 `{"ok": true}`。

启动前端（仍在项目根目录）：

```bash
cd web
npm install  # 首次
npm run dev
```

打开 http://localhost:5173 。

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
