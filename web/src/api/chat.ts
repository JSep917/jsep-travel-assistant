/**
 * ============================================================================
 * 后端接口层 —— 所有网络请求都在这里
 * ============================================================================
 *
 * 后端：FastAPI + LangGraph（默认 http://127.0.0.1:8000，走 vite 代理）
 *
 * SSE 事件约定：
 *   event: meta        {thread_id}
 *   event: token       {content}               正文增量
 *   event: todos       {todos[]}               计划清单（整表覆盖）
 *   event: custom      {event:"thinking" | "thinking_done" | "tool_start"
 *                              | "tool_end" | "subagent_start"
 *                              | "subagent_end" | "retry" | "compress", ...}
 *   event: interrupt   {payload}               需要人工介入，流到此结束
 *   event: done        {thread_id}
 *   event: error       {message, type}
 */

const USER_ID = 'test-user'

type Role = 'user' | 'assistant'

export type AgentEventKind =
  | 'think'
  | 'tool'
  | 'subagent'
  | 'retry'
  | 'compress'

/** 时间线上的一条事件 */
export interface AgentEvent {
  id: string
  kind: AgentEventKind
  label: string
  detail?: string
  state: 'running' | 'done'
  /** 后端 tool_call id，用来精确匹配 start / end */
  callId?: string
  /** 后端事件里的毫秒时间戳，用来判断并发 */
  startedAt?: number
  endedAt?: number
  /** task 下面挂的子 Agent 委派，渲染成可展开的子项 */
  children?: AgentEvent[]
}

type TodoStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled'

export interface TodoItem {
  id: string
  title: string
  status: TodoStatus
  dependsOn: string[]
}

export interface ChatMessage {
  id: string
  role: Role
  content: string
  createdAt: number
  status: 'streaming' | 'done' | 'error'
  /** 用户主动点了停止 */
  stopped?: boolean
  events?: AgentEvent[]
}

export interface ThreadSummary {
  id: string
  title: string
  preview: string
  updatedAt: string
}

/** 两种人工介入：补充信息 / 工具执行前确认 */
export type InterruptPayload =
  | {
      type: 'inquire'
      details: { field: string; question: string; required?: boolean }[]
    }
  | {
      type: 'tool_approval'
      /** 要执行的工具名 */
      tool: string
      /** 人话说明，优先展示；没配时后端会退回工具名 */
      title?: string
      /** 调用参数，展示给用户判断 */
      args?: Record<string, unknown>
      /** 发起方的子 Agent 名；主 Agent 自己的工具没有这个字段 */
      agent?: string
      allowed_decisions?: string[]
    }

export type ChatEvent =
  | { type: 'meta'; threadId: string }
  | { type: 'token'; content: string; mid?: string | null }
  | { type: 'todos'; todos: TodoItem[] }
  | { type: 'custom'; name: string; data: Record<string, unknown> }
  | { type: 'interrupt'; payload: InterruptPayload }
  | { type: 'done'; content?: string }
  | { type: 'error'; message: string }

// ---------------------------------------------------------------------------
// 基础请求
// ---------------------------------------------------------------------------

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      'X-User-Id': USER_ID,
      ...(init?.headers ?? {}),
    },
  })

  if (!res.ok) {
    throw new Error(`请求失败：${res.status} ${res.statusText}`)
  }

  return (await res.json()) as T
}

export function toTodos(raw: unknown): TodoItem[] {
  if (!Array.isArray(raw)) return []

  return raw.map((item, index) => {
    const row = item as Record<string, unknown>
    const status = row.status

    return {
      id: String(row.task_id ?? `todo-${index}`),
      title: String(row.content ?? ''),
      status:
        status === 'in_progress' || status === 'completed' || status === 'cancelled'
          ? status
          : 'pending',
      dependsOn: Array.isArray(row.depends_on)
        ? row.depends_on.map((id) => String(id))
        : [],
    }
  })
}

// ---------------------------------------------------------------------------
// 会话列表 / 历史
// ---------------------------------------------------------------------------

/** 预览存的是 AI 原文（带 Markdown），列表里要纯文本单行 */
function plainPreview(text: string): string {
  return text
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[#*`>_~|]+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

export async function listThreads(): Promise<ThreadSummary[]> {
  const rows = await request<Record<string, unknown>[]>('/api/threads')

  return (rows ?? []).map((row, index) => ({
    id: String(row.thread_id ?? `thread-${index}`),
    title: String(row.title ?? '新会话'),
    preview: plainPreview(String(row.preview ?? '')),
    updatedAt: String(row.updated_at ?? ''),
  }))
}

export async function renameThread(
  threadId: string,
  title: string,
): Promise<void> {
  await request(`/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
}

export async function deleteThread(threadId: string): Promise<void> {
  await request(`/api/threads/${encodeURIComponent(threadId)}`, {
    method: 'DELETE',
  })
}

interface RawAgentEvent {
  name: string
  payload: Record<string, unknown>
}

interface ThreadHistory {
  messages: { id: string; role: Role; content: string }[]
  todos: TodoItem[]
  /** key 是轮次号，value 是这一轮按顺序记录的 custom 事件 */
  events: Record<string, RawAgentEvent[]>
  /** 这一轮还挂着审批/追问，刷新后要把卡片还给用户 */
  interrupt: InterruptPayload | null
}

export async function fetchThreadHistory(
  threadId: string,
): Promise<ThreadHistory> {  const data = await request<{
    messages?: { id?: string | null; type: string; content: string }[]
    todos?: unknown
    events?: Record<string, RawAgentEvent[]>
    interrupt?: InterruptPayload | null
  }>(`/api/threads/${encodeURIComponent(threadId)}/messages`)

  const rows = data.messages ?? []

  return {
    messages: rows.map((row, index) => ({
      id: row.id ?? `history-${index}`,
      role: (row.type === 'human' ? 'user' : 'assistant') as Role,
      content: String(row.content ?? ''),
    })),
    todos: toTodos(data.todos),
    events: data.events ?? {},
    interrupt: data.interrupt ?? null,
  }
}

// ---------------------------------------------------------------------------
// SSE
// ---------------------------------------------------------------------------

function parseFrame(frame: string): { event: string; data: unknown } | null {
  let event = 'message'
  const dataLines: string[] = []

  for (const rawLine of frame.split('\n')) {
    const line = rawLine.trimEnd()

    if (line.startsWith(':')) continue // 心跳注释帧
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
  }

  if (dataLines.length === 0) return null

  try {
    return { event, data: JSON.parse(dataLines.join('\n')) }
  } catch {
    return null
  }
}

function toChatEvent(name: string, data: unknown): ChatEvent | null {
  const payload = (data ?? {}) as Record<string, unknown>

  switch (name) {
    case 'meta':
      return { type: 'meta', threadId: String(payload.thread_id ?? '') }
    case 'token':
      return {
        type: 'token',
        content: String(payload.content ?? ''),
        mid: payload.mid ? String(payload.mid) : null,
      }
    case 'todos':
      return { type: 'todos', todos: toTodos(payload.todos) }
    case 'custom':
      return {
        type: 'custom',
        name: String(payload.event ?? ''),
        data: payload,
      }
    case 'interrupt':
      return {
        type: 'interrupt',
        payload: (payload.payload ?? { type: 'inquire', details: [] }) as InterruptPayload,
      }
    case 'done':
      return {
        type: 'done',
        content:
          typeof payload.content === 'string' ? payload.content : undefined,
      }
    case 'error':
      return { type: 'error', message: String(payload.message ?? '未知错误') }
    default:
      return null
  }
}

async function* readStream(res: Response): AsyncGenerator<ChatEvent> {
  if (!res.body) throw new Error('响应体为空')

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break

      buffer += value
      const frames = buffer.split('\n\n')
      buffer = frames.pop() ?? ''

      for (const frame of frames) {
        const parsed = parseFrame(frame)
        if (!parsed) continue

        const event = toChatEvent(parsed.event, parsed.data)
        if (event) yield event
      }
    }
  } finally {
    reader.releaseLock()
  }
}

async function postStream(path: string, body: unknown, signal?: AbortSignal) {
  const res = await fetch(path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-User-Id': USER_ID,
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(body),
    signal,
  })

  if (!res.ok) {
    throw new Error(`请求失败：${res.status} ${res.statusText}`)
  }

  return res
}

/** 发一条消息，第一个 meta 里会带 thread_id（新会话时由后端生成） */
export async function* streamChat(params: {
  threadId: string | null
  message: string
  signal?: AbortSignal
}): AsyncGenerator<ChatEvent> {
  const res = await postStream(
    '/api/chat/stream',
    { message: params.message, thread_id: params.threadId },
    params.signal,
  )

  yield* readStream(res)
}

/** 人工介入之后继续跑，resume 的格式由具体 interrupt 决定 */
export async function* resumeChat(params: {
  threadId: string
  resume: unknown
  signal?: AbortSignal
}): AsyncGenerator<ChatEvent> {
  const res = await postStream(
    '/api/chat/resume',
    { thread_id: params.threadId, resume: params.resume },
    params.signal,
  )

  yield* readStream(res)
}

/** 用户中途停止后调用：让后端把挂起的 tool_call 补一条「已取消」 */
export async function cancelChat(
  threadId: string,
): Promise<{ ok: boolean; patched: number }> {
  return request<{ ok: boolean; patched: number }>('/api/chat/cancel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thread_id: threadId }),
  })
}
