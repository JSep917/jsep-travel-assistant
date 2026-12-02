import { formatMs } from '../utils/format'
import {
  toTodos,
  type AgentEvent,
  type AgentEventKind,
  type ChatMessage,
  type TodoItem,
} from '../api/chat'

/**
 * custom 事件 → 时间线事件的映射层。
 *
 * 这里是纯逻辑：输入事件列表，就地追加/修改，不碰 Vue 响应式状态。
 * 实时渲染和历史回放共用同一个函数，保证新旧会话长得一样。
 */

const TASK_LABEL = '调用 task'

let seq = 0
function uid(prefix = 'e'): string {
  seq += 1
  return `${prefix}-${Date.now().toString(36)}-${seq.toString(36)}`
}

interface ApplyOptions {
  /** 中断恢复后重跑的那一轮：允许复用已存在的事件行 */
  resuming?: boolean
  /** todos 事件属于业务状态，交给调用方处理 */
  onTodos?: (todos: TodoItem[]) => void
}

export function applyCustomTo(
  events: AgentEvent[],
  name: string,
  data: Record<string, unknown>,
  options: ApplyOptions = {},
) {
  const stamp = Number(data.ts)
  const at = Number.isFinite(stamp) && stamp > 0 ? stamp : undefined

  const push = (
    kind: AgentEventKind,
    label: string,
    detail?: string,
    extra?: Partial<AgentEvent>,
  ) => {
    events.push({
      id: uid('e'),
      kind,
      label,
      detail,
      state: 'running',
      startedAt: at,
      ...extra,
    })
  }

  /** 收尾一条事件：state 变 done，可顺带写说明和结束时间 */
  const finish = (kind: AgentEventKind, detail?: string) => {
    for (let i = events.length - 1; i >= 0; i -= 1) {
      const event = events[i]!
      if (event.kind === kind && event.state === 'running') {
        event.state = 'done'
        if (detail) event.detail = detail
        if (at) event.endedAt = at
        return
      }
    }
  }

  /** 还在跑的 task 主行，子 Agent 的委派挂到它下面 */
  const runningTasks = () =>
    events.filter(
      (event) =>
        event.kind === 'tool' &&
        event.label === TASK_LABEL &&
        event.state === 'running',
    )

  /** 按 tool_call id 精确匹配；退化时也只认同名工具，避免顶替到别的行 */
  const findRunningTool = (callId: string, label?: string) => {
    const running = events.filter(
      (event) => event.kind === 'tool' && event.state === 'running',
    )

    if (callId) {
      const exact = running.find((event) => event.callId === callId)
      if (exact) return exact
    }

    if (label) {
      for (let i = running.length - 1; i >= 0; i -= 1) {
        if (running[i]!.label === label) return running[i]
      }
      return undefined
    }

    return running[running.length - 1]
  }

  /** 找 task 主行：优先按 tool_call id 精确命中，找不到再退回「还没子项的」 */
  const findTaskHost = (callId: string) => {
    if (callId) {
      for (let i = events.length - 1; i >= 0; i -= 1) {
        const event = events[i]!
        if (
          event.kind === 'tool' &&
          event.label === TASK_LABEL &&
          event.callId === callId
        ) {
          return event
        }
      }
    }

    const hosts = runningTasks()
    return hosts.find((item) => !item.children?.length) ?? hosts[hosts.length - 1]
  }

  /** 找某个子 Agent 对应的委派行：同样优先按 id 精确匹配 */
  const findChild = (callId: string, label: string) => {
    const kids = events
      .filter((event) => event.kind === 'tool' && event.label === TASK_LABEL)
      .flatMap((host) => host.children ?? [])
      .filter((child) => child.state === 'running')

    if (callId) {
      const exact = kids.find((child) => child.callId === callId)
      if (exact) return exact
    }

    return kids.find((child) => child.label === label) ?? kids[kids.length - 1]
  }

  switch (name) {
    case 'thinking': {
      // 后端只表示「在想」，具体文案等 thinking_done 的 title 补上
      const detail = String(data.message ?? '').trim()
      push('think', '思考中', detail || '思考中')
      break
    }
    case 'thinking_done': {
      const title = String(data.title ?? '').trim()

      if (title) {
        // 用模型自己这一轮说的话当轮标题，比固定文案具体得多
        for (let i = events.length - 1; i >= 0; i -= 1) {
          const event = events[i]!
          if (event.kind === 'think' && event.state === 'running') {
            event.detail = title
            break
          }
        }
      }

      finish('think')
      // 这次调用成功了，重试状态到此结束
      finish('retry')
      break
    }
    case 'tool_start': {
      const label = `调用 ${String(data.tool ?? '工具')}`
      const callId = data.id ? String(data.id) : ''

      // 同一个 tool_call_id 只该有一行：中断恢复会让工具重跑，
      // 历史回放也会把两次 tool_start 都存下来，这里统一合并
      if (callId) {
        const existing = events.find(
          (event) => event.kind === 'tool' && event.callId === callId,
        )

        if (existing) {
          // 重跑：把它重新标成进行中，等新的 tool_end 收尾
          existing.state = 'running'
          if (at && !existing.startedAt) existing.startedAt = at
          break
        }
      } else if (options.resuming && findRunningTool('', label)) {
        break
      }

      // 不展示工具参数：ask_user 问什么已经在中断卡片里了
      push('tool', label, undefined, { callId })
      break
    }
    case 'tool_end': {
      const label = `调用 ${String(data.tool ?? '工具')}`
      const target = findRunningTool(data.id ? String(data.id) : '', label)
      if (!target) break

      target.state = 'done'
      if (at) target.endedAt = at

      if (data.ok === false) {
        target.detail = `失败：${String(data.error ?? '')}`
        break
      }

      const childCount = target.children?.length ?? 0
      const duration = formatMs(data.duration_ms)

      if (target.label === TASK_LABEL && childCount > 0) {
        target.detail = `${childCount} 个子任务 · ${duration}`
        break
      }

      // 已经带了说明（比如 ask_user 问的问题）就保留，耗时接在后面
      target.detail = [target.detail, duration].filter(Boolean).join(' · ')
      break
    }
    case 'subagent_start': {
      const label = `委派 ${String(data.agent ?? '子 Agent')}`
      const callId = data.id ? String(data.id) : ''
      // 按调用 id 找主行：并行委派时不会挂错，也不会都堆在一条下面
      const host = findTaskHost(callId)

      if (host) {
        host.children ??= []

        // 中断恢复时子 Agent 会重跑一遍，同一次调用不要挂两个子项
        const duplicated = callId
          ? host.children.find(
              (child) => child.callId === callId && child.state === 'running',
            )
          : undefined

        if (duplicated) break

        host.children.push({
          id: uid('e'),
          kind: 'subagent',
          label,
          state: 'running',
          callId,
          startedAt: at,
        })
        host.detail = `${host.children.length} 个子任务执行中`
        break
      }

      if (options.resuming && findChild(callId, label)) break

      // 没找到宿主（task 的 tool_start 丢了）：补一个占位主行，别让子 Agent 变成孤儿
      push('tool', TASK_LABEL)
      const created = events[events.length - 1]!
      created.children = [
        {
          id: uid('e'),
          kind: 'subagent',
          label,
          state: 'running',
          callId,
          startedAt: at,
        },
      ]
      break
    }
    case 'subagent_end': {
      const label = `委派 ${String(data.agent ?? '子 Agent')}`
      const child = findChild(data.id ? String(data.id) : '', label)

      if (child) {
        child.state = 'done'
        child.detail = data.ok === false ? '失败' : '已返回'
        if (at) child.endedAt = at
        break
      }

      finish('subagent', data.ok === false ? '失败' : '已返回')
      break
    }
    case 'todos': {
      // 业务状态交给调用方，映射层不持有 plan
      options.onTodos?.(toTodos(data.todos))
      break
    }
    case 'retry': {
      const attempt = Number(data.attempt ?? 0)
      const max = Number(data.max_attempts ?? 0)

      // 上一条重试记录收尾，只保留最新一次：
      // 它是「模型调用层面」的状态，会冒泡到外层标题，不进轮列表
      finish('retry')
      push(
        'retry',
        `重试模型调用（${attempt}/${max}）`,
        String(data.message ?? ''),
      )
      break
    }
    case 'compress':
      push('compress', '压缩上下文', String(data.message ?? ''))
      finish('compress')
      break
    default:
      break
  }
}

/** 递归收尾：子 Agent 挂在 children 里，只遍历顶层会漏掉 */
export function finishEvents(list?: AgentEvent[]) {
  list?.forEach((event) => {
    if (event.state === 'running') event.state = 'done'
    finishEvents(event.children)
  })
}

export function finishAll(target: ChatMessage) {
  finishEvents(target.events)
}
