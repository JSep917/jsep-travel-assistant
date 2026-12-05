import { computed, ref, watch } from 'vue'
import {
  cancelChat,
  deleteThread,
  fetchThreadHistory,
  listThreads,
  renameThread,
  resumeChat,
  streamChat,
  type AgentEvent,
  type ChatEvent,
  type ChatMessage,
  type InterruptPayload,
  type ThreadSummary,
  type TodoItem,
} from '../api/chat'
import { applyCustomTo, finishAll, finishEvents } from './agentEvents'

/**
 * 会话状态放在模块作用域，整个应用共用一份。
 * 会话内容以后端 checkpointer 为准，这里只做当前视图的缓存。
 *
 * 「事件怎么翻译成时间线」的逻辑在 agentEvents.ts，
 * 这里只负责流的生命周期与跨轮状态。
 */
const messages = ref<ChatMessage[]>([])
const plan = ref<TodoItem[]>([])
const threads = ref<ThreadSummary[]>([])
const threadId = ref<string | null>(null)
const isStreaming = ref(false)
const errorText = ref<string | null>(null)

/** 后端触发人工介入时挂在这里，界面据此弹卡片 */
const pendingInterrupt = ref<InterruptPayload | null>(null)

let controller: AbortController | null = null
let seq = 0

const ACTIVE_KEY = 'vue-chat-active-thread'

// 记住最后打开的会话，刷新后能接着看
watch(threadId, (id) => {
  try {
    if (id) localStorage.setItem(ACTIVE_KEY, id)
    else localStorage.removeItem(ACTIVE_KEY)
  } catch {
    // 存不进去不影响使用
  }
})

function uid(prefix = 'm'): string {
  seq += 1
  return `${prefix}-${Date.now().toString(36)}-${seq.toString(36)}`
}

/** 把 custom 事件写进这条消息的时间线 */
function applyCustom(
  target: ChatMessage,
  name: string,
  data: Record<string, unknown>,
  resuming = false,
) {
  applyCustomTo(target.events ?? (target.events = []), name, data, {
    resuming,
    onTodos: (todos) => {
      // write_todos 执行完立刻推过来，不用等同批的长任务结束
      plan.value = todos
    },
  })
}

// ---------------------------------------------------------------------------
// 主流程
// ---------------------------------------------------------------------------

async function runStream(
  factory: (signal: AbortSignal) => AsyncGenerator<ChatEvent>,
  options: { reuseLast?: boolean } = {},
) {
  let target: ChatMessage

  const last = messages.value[messages.value.length - 1]
  if (options.reuseLast && last && last.role === 'assistant') {
    target = last
    target.status = 'streaming'
  } else {
    messages.value.push({
      id: uid(),
      role: 'assistant',
      content: '',
      createdAt: Date.now(),
      status: 'streaming',
      events: [],
    })
    target = messages.value[messages.value.length - 1]!
  }

  const ctrl = new AbortController()
  controller = ctrl
  isStreaming.value = true
  errorText.value = null

  let interrupted = false
  // 当前这条 AI 消息在正文里的起点，用来把「边想边说」的那段撤回去
  let messageStart = 0
  let currentMid: string | null = null

  try {
    for await (const event of factory(ctrl.signal)) {
      switch (event.type) {
        case 'meta':
          if (event.threadId) threadId.value = event.threadId
          break
        case 'token': {
          if (event.mid && event.mid !== currentMid) {
            currentMid = event.mid
            messageStart = target.content.length
          }
          target.content += event.content
          break
        }
        case 'todos':
          plan.value = event.todos
          break
        case 'custom': {
          // 带标题 = 这条消息说完就要调工具，正文里那段属于过程叙述
          if (event.name === 'thinking_done') {
            const title = String(event.data.title ?? '').trim()

            if (title) {
              target.content = target.content
                .slice(0, messageStart)
                .replace(/\s+$/, '')
              messageStart = target.content.length
            }
          }

          applyCustom(target, event.name, event.data, options.reuseLast === true)
          break
        }
        case 'interrupt':
          // 这一轮还没结束，只是等你确认；事件别收尾，否则恢复后会多出一条
          interrupted = true
          pendingInterrupt.value = event.payload
          break
        case 'error':
          errorText.value = event.message
          target.status = 'error'
          if (!target.content) target.content = `出错了：${event.message}`
          break
        case 'done':
          // 没有流式 token 的情况（模型调用直接失败）正文是空的，
          // 后端把最终内容放在 done 里兜底
          if (!target.content && event.content) {
            target.content = event.content
          }
          break
      }
    }

    if (target.status === 'streaming') target.status = 'done'
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      target.status = 'done'
      target.stopped = true
      finishAll(target)
    } else {
      target.status = 'error'
      errorText.value = error instanceof Error ? error.message : String(error)
      if (!target.content) {
        target.content =
          '连接后端失败，请确认服务已启动（http://127.0.0.1:8000）。'
      }
    }
  } finally {
    // 真正结束时才把残留的 running 收尾；interrupt 属于「暂停」，留给恢复继续
    if (!interrupted) finishAll(target)
    isStreaming.value = false
    controller = null
  }
}

export function useChat() {
  const isEmpty = computed(() => messages.value.length === 0)

  async function refreshThreads() {
    try {
      threads.value = await listThreads()
    } catch {
      // 后端没起来时不打扰用户，发送时会给出更具体的报错
    }
  }

  async function send(text: string) {
    const content = text.trim()
    if (!content || isStreaming.value || pendingInterrupt.value) return

    messages.value.push({
      id: uid(),
      role: 'user',
      content,
      createdAt: Date.now(),
      status: 'done',
    })

    await runStream((signal) =>
      streamChat({ threadId: threadId.value, message: content, signal }),
    )

    void refreshThreads()
  }

  /** 回复人工介入：inquire 传字段值，tool_approval 传 { approval: bool } */
  async function respondInterrupt(value: unknown) {
    if (!threadId.value || isStreaming.value) return

    const id = threadId.value
    pendingInterrupt.value = null

    await runStream(
      (signal) => resumeChat({ threadId: id, resume: value, signal }),
      { reuseLast: true },
    )

    void refreshThreads()
  }

  /**
   * 停止后让后端补一条「已取消」的 ToolMessage。
   * 图可能还在收尾，写 state 会冲突，所以失败就退避重试。
   */
  async function patchCancelled(id: string, attempt = 0): Promise<void> {
    const retry = async (wait: number) => {
      if (attempt >= 3) return
      await new Promise((resolve) => setTimeout(resolve, wait))
      await patchCancelled(id, attempt + 1)
    }

    try {
      const result = await cancelChat(id)
      if (!result.ok) await retry(400)
    } catch {
      await retry(500)
    }
  }

  function stop() {
    if (!controller) return

    const id = threadId.value
    controller.abort()

    // 本地先把还在跑的步骤标成已取消，稍后由后端的 patch 兜住
    plan.value = plan.value.map((item) =>
      item.status === 'in_progress'
        ? { ...item, status: 'cancelled' as const }
        : item,
    )

    if (id) void patchCancelled(id)
  }

  function newThread() {
    stop()
    threadId.value = null
    messages.value = []
    plan.value = []
    pendingInterrupt.value = null
    errorText.value = null
  }

  async function rename(id: string, title: string) {
    const next = title.trim()
    if (!next) return

    try {
      await renameThread(id, next)
      await refreshThreads()
    } catch (error) {
      errorText.value = error instanceof Error ? error.message : '重命名失败'
    }
  }

  async function remove(id: string) {
    try {
      await deleteThread(id)
      if (threadId.value === id) newThread()
      await refreshThreads()
    } catch (error) {
      errorText.value = error instanceof Error ? error.message : '删除会话失败'
    }
  }

  async function loadThread(id: string) {
    if (isStreaming.value) stop()

    pendingInterrupt.value = null
    errorText.value = null

    try {
      const data = await fetchThreadHistory(id)
      const now = Date.now()
      const built: ChatMessage[] = []
      let turn = 0

      /**
       * 认领这一轮的事件。
       *
       * 后端按"请求次数"给轮次号，前端按"用户消息条数"数轮次——被取消的轮、
       * 连发两条消息都会让两边错位。所以不要求号码精确相等：只要事件轮的号
       * 不晚于当前轮，就按顺序认领一个，避免整轮事件因为对不上而被丢掉。
       */
      const pendingTurns = Object.keys(data.events)
        .map(Number)
        .sort((a, b) => a - b)

      const claimEvents = (currentTurn: number): AgentEvent[] => {
        // 取「不晚于当前轮的最新一轮」：用户看到的那条回复，对应最近一次请求
        let pick = -1
        for (let i = 0; i < pendingTurns.length; i += 1) {
          if (pendingTurns[i] <= currentTurn) pick = i
        }
        if (pick < 0) return []

        const raw = data.events[String(pendingTurns.splice(pick, 1)[0])]
        if (!raw?.length) return []

        const events: AgentEvent[] = []
        for (const item of raw) {
          applyCustomTo(events, item.name, item.payload)
        }
        // 中断/异常结束的那一轮可能停在 running，历史里统一收尾（含子项）
        finishEvents(events)
        return events
      }

      threadId.value = id

      /** 给"发出去但没等到回复"的那条用户消息补一个占位气泡（只在前端） */
      const pushStopped = (userMessage: ChatMessage) => {
        built.push({
          id: `stopped-${userMessage.id}`,
          role: 'assistant',
          content: '',
          createdAt: userMessage.createdAt + 1,
          status: 'done',
          stopped: true,
          events: claimEvents(turn),
        })
      }

      data.messages.forEach((row, index) => {
        const createdAt = now - (data.messages.length - index) * 1000

        if (row.role === 'user') {
          // 上一条也是用户消息 → 那一轮被取消或中断了，没有回复，补个占位
          const prev = built[built.length - 1]
          if (prev && prev.role === 'user' && turn > 0) {
            pushStopped(prev)
          }

          turn += 1
          built.push({
            id: row.id,
            role: 'user',
            content: row.content,
            createdAt,
            status: 'done',
          })
          return
        }

        const events = claimEvents(turn)

        // 同一轮里模型可能说好几段（说一句 → 调工具 → 再说一句），
        // 合并成一个气泡，和实时流式的表现保持一致
        const prev = built[built.length - 1]
        if (prev && prev.role === 'assistant') {
          prev.content = prev.content
            ? `${prev.content}\n\n${row.content}`
            : row.content

          if (events.length > 0) {
            prev.events = [...(prev.events ?? []), ...events]
          }
          return
        }

        built.push({
          id: row.id,
          role: 'assistant',
          content: row.content,
          createdAt,
          status: 'done',
          events: events.length > 0 ? events : undefined,
        })
      })

      // 最后一条也是用户消息：这一轮被取消了，同样补个占位
      // 但如果还挂着审批，就不算"停止"——卡片会重新出现，等用户确认
      const last = built[built.length - 1]
      if (last && last.role === 'user' && !data.interrupt) {
        pushStopped(last)
      }

      // 刷新时把待处理的审批/追问恢复出来，否则用户只能重发一遍
      pendingInterrupt.value = data.interrupt ?? null

      messages.value = built
      plan.value = data.todos
    } catch (error) {
      errorText.value =
        error instanceof Error ? error.message : '会话加载失败'
    }
  }

  /** 刷新后恢复上次打开的会话 */
  async function restoreLastThread() {
    let id: string | null = null

    try {
      id = localStorage.getItem(ACTIVE_KEY)
    } catch {
      return
    }

    if (!id) return

    // 会话可能已经被删掉了
    if (!threads.value.some((item) => item.id === id)) {
      try {
        localStorage.removeItem(ACTIVE_KEY)
      } catch {
        // 忽略
      }
      return
    }

    await loadThread(id)
  }

  return {
    messages,
    plan,
    threads,
    threadId,
    isStreaming,
    errorText,
    pendingInterrupt,
    isEmpty,
    send,
    stop,
    respondInterrupt,
    newThread,
    loadThread,
    restoreLastThread,
    rename,
    remove,
    refreshThreads,
  }
}
