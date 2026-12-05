<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { AgentEvent } from '../api/chat'
import { formatMs } from '../utils/format'
import { hideTooltip, showTooltip } from '../composables/useTooltip'
import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    events: AgentEvent[]
    defaultOpen?: boolean
    /** 这条消息还在流式输出 */
    active?: boolean
    /** 正在等用户填表（ask_user 中断） */
    waiting?: boolean
    /** 这一轮被用户中止了，不算"已完成" */
    stopped?: boolean
  }>(),
  { defaultOpen: false, active: false, waiting: false, stopped: false },
)

const expanded = ref(props.defaultOpen)

const cardEl = ref<HTMLElement | null>(null)

/**
 * 高度动画结束后，Chrome 偶尔不会擦掉上一帧的边框像素（表现为卡片下方
 * 残留一条线）。这里抖一下 transform，强制整块重绘。
 */
function nudgeRepaint(event: TransitionEvent) {
  if (event.propertyName !== 'grid-template-rows') return

  const el = cardEl.value
  if (!el) return

  el.style.transform = 'translateZ(0.01px)'
  requestAnimationFrame(() => {
    if (el) el.style.transform = 'translateZ(0)'
  })
}

/** 用户手动点过之后，就不再自动展开/收起了 */
let manual = false

function toggleHeader() {
  // 没有子状态时整张卡就是个状态条，点了也没东西可展开
  if (!hasContent.value) return

  manual = true
  expanded.value = !expanded.value
}

/** 哪几条「主行」展开了子项 */
const openIds = ref<Record<string, boolean>>({})

function toggle(id: string) {
  openIds.value[id] = !openIds.value[id]
}

/** 列表底部渐隐：还有内容没滚完时提示一下 */
const listEl = ref<HTMLElement | null>(null)
const showFade = ref(false)
/** 用户是否还贴着底部（决定新步骤要不要自动跟随） */
let pinned = true

function updateFade() {
  const el = listEl.value

  if (!el) {
    showFade.value = false
    return
  }

  const overflow = el.scrollHeight - el.clientHeight > 4
  const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - 4
  showFade.value = overflow && !atBottom
}

function onScroll() {
  const el = listEl.value
  updateFade()
  hideTooltip()

  if (!el) return
  pinned = el.scrollTop + el.clientHeight >= el.scrollHeight - 24
}

/** 只有真的被省略号截断了才弹浮层，没截断时不打扰 */
function onTitleEnter(event: MouseEvent, text: string) {
  const el = event.currentTarget

  if (!(el instanceof HTMLElement)) return
  if (el.scrollWidth <= el.clientWidth + 1) return

  showTooltip(event, text)
}

// 收起/展开会让锚点移动甚至消失，浮层必须跟着收掉，否则会卡在半空
watch(expanded, hideTooltip)
onBeforeUnmount(hideTooltip)

onMounted(() => {
  void nextTick(updateFade)
})

watch(
  [() => props.events, expanded],
  async () => {
    // 执行过程中新步骤要跟到底部，像日志一样往下滚
    if (expanded.value && pinned) {
      await nextTick()
      const el = listEl.value
      if (el) el.scrollTop = el.scrollHeight
    }

    void nextTick(updateFade)
  },
  { deep: true },
)

const running = computed(() => props.events.find((event) => event.state === 'running'))

/** 正在重试模型调用：属于调用层状态，冒泡到外层标题，不算一步动作 */
const retrying = computed(() =>
  props.events.find((event) => event.kind === 'retry' && event.state === 'running'),
)

/** 重试过但没收尾成功：用失败态样式（红叉）表示 */
const retries = computed(() =>
  props.events.filter((event) => event.kind === 'retry'),
)

const lastRetry = computed(() => retries.value[retries.value.length - 1])

/** 这一轮是「重试后失败」收尾，用失败态图标 */
const failed = computed(
  () =>
    !props.active &&
    !props.waiting &&
    !finished.value &&
    retries.value.length > 0,
)

/** 只有思考、没有工具调用 —— 纯问答，不需要时间线；重试要留下痕迹 */
const hasActivity = computed(() =>
  props.events.some((event) => event.kind !== 'think'),
)

/** 步数只算真正的动作，思考和重试都不算一步 */
const steps = computed(() =>
  props.events.filter((event) => event.kind !== 'think' && event.kind !== 'retry'),
)

/** 自己或任意后代还在跑 */
function hasRunningChild(event: AgentEvent): boolean {
  if (event.state === 'running') return true
  return (event.children ?? []).some((child) => hasRunningChild(child))
}

const doneCount = computed(
  () => steps.value.filter((event) => !hasRunningChild(event)).length,
)
const finished = computed(
  () => steps.value.length > 0 && doneCount.value === steps.value.length,
)

/**
 * 总耗时：从第一个动作开始到最后一步结束的跨度。
 * 用跨度而不是"各轮相加"，因为轮与轮之间还有空档，跨度更接近用户的等待感受。
 * 全部结束后才显示，避免中途出现一个不断跳变的数字。
 */
const totalDuration = computed(() => {
  if (!finished.value) return ''

  const times = steps.value.filter(
    (event) => event.startedAt && event.endedAt,
  )
  if (times.length === 0) return ''

  const start = Math.min(...times.map((event) => event.startedAt as number))
  const end = Math.max(...times.map((event) => event.endedAt as number))

  return end > start ? formatMs(end - start) : ''
})

/**
 * 可见性：一发送就让它出现（作为实时指示），
 * 一轮结束而确实没有任何工具调用时再隐藏，纯问答不留空壳。
 * 被中止的那一轮例外——要让用户看到"停在哪一步"。
 */
const visible = computed(
  () => props.active || props.stopped || hasActivity.value,
)

/** 还在跑：有运行中的事件，或者消息本身还在流式 */
const busy = computed(() => Boolean(running.value) || props.active)

/** 不同事件类型配不同图标，一眼能看出是在思考还是在调工具 */
const kindIcons: Record<string, string> = {
  think: 'sparkle',
  tool: 'terminal',
  subagent: 'user',
}

function isTask(event: AgentEvent): boolean {
  return event.kind === 'tool' && event.label === '调用 task'
}

function overlap(a: AgentEvent, b: AgentEvent): boolean {
  if (typeof a.startedAt !== 'number' || typeof b.startedAt !== 'number') {
    return false
  }

  const aEnd = a.endedAt ?? Number.POSITIVE_INFINITY
  const bEnd = b.endedAt ?? Number.POSITIVE_INFINITY
  return a.startedAt < bEnd && b.startedAt < aEnd
}

/**
 * 把时间上重叠的 task 调用收成一个「并行委派」组。
 * 后端给每个事件带了 ts，重叠与否是算出来的，不是猜的。
 */
const displayEvents = computed<AgentEvent[]>(() => {
  const list = props.events
  const tasks = list.filter(isTask)

  if (tasks.length < 2) return list

  const clusters: AgentEvent[][] = []
  for (const task of tasks) {
    const cluster = clusters.find((group) =>
      group.some((member) => overlap(member, task)),
    )

    if (cluster) cluster.push(task)
    else clusters.push([task])
  }

  const parallel = clusters.filter((cluster) => cluster.length > 1)
  if (parallel.length === 0) return list

  const groupByAnchor = new Map<string, AgentEvent>()
  const merged = new Set<string>()

  for (const cluster of parallel) {
    const starts = cluster.map((task) => task.startedAt ?? 0)
    const ends = cluster.map((task) => task.endedAt ?? Date.now())
    const runningGroup = cluster.some((task) => task.state === 'running')

    const children: AgentEvent[] = []

    for (const task of cluster) {
      const duration =
        task.startedAt && task.endedAt
          ? formatMs(task.endedAt - task.startedAt)
          : ''

      if (task.children?.length) {
        for (const child of task.children) {
          children.push({
            ...child,
            detail: [duration, child.detail].filter(Boolean).join(' · '),
          })
        }
      } else {
        children.push({ ...task, detail: duration || task.detail })
      }

      merged.add(task.id)
    }

    const anchor = cluster[0]!
    groupByAnchor.set(anchor.id, {
      id: `group-${anchor.id}`,
      kind: 'tool',
      // 合并成一行仍叫「调用 task」，不再出现「并行委派 ×N」这种额外概念
      label: '调用 task',
      // 全跑完才谈耗时：中途用当前时间兜底只能算出"发起间隔"这种假数字
      detail: runningGroup
        ? `${cluster.length} 个子任务 · 进行中`
        : `${cluster.length} 个子任务 · 总耗时 ${formatMs(
            Math.max(...ends) - Math.min(...starts),
          )}`,
      state: runningGroup ? 'running' : 'done',
      // 带上起止时间，轮标题的耗时才算得出来；
      // 全部返回前不给结束时间，总耗时只在收尾后出现
      startedAt: Math.min(...starts),
      endedAt: runningGroup ? undefined : Math.max(...ends),
      children,
    })
  }

  const result: AgentEvent[] = []
  for (const event of list) {
    const group = groupByAnchor.get(event.id)

    if (group) {
      result.push(group)
      continue
    }

    if (merged.has(event.id)) continue
    result.push(event)
  }

  return result
})

interface Round {
  id: string
  title: string
  state: 'running' | 'done'
  items: AgentEvent[]
  meta: string
}

/** 这些是后端的兜底文案，说明模型这一轮没说话 */
const GENERIC_TITLES = new Set(['观察工具结果', '分析需求', '思考中', '执行'])

/**
 * 一次「思考」就是一轮决策，后面跟着它调起来的工具。
 *
 * 只有模型真的说了话才开新的一轮；没说话（标题还是兜底文案）就把工具
 * 并进上一轮 —— 否则会出现「轮标题 调用 task / 子项 调用 task」这种重复。
 */
const rounds = computed<Round[]>(() => {
  const result: Round[] = []
  let current: Round | null = null

  function ensureRound(): Round {
    if (current) return current

    const created: Round = {
      id: 'round-start',
      title: '执行',
      state: 'done',
      items: [],
      meta: '',
    }
    result.push(created)
    current = created
    return created
  }

  // 子 Agent 还在跑，这一轮就不算结束
  const stillRunning = (item: AgentEvent): boolean =>
    item.state === 'running' ||
    (item.children ?? []).some((child) => stillRunning(child))

  for (const event of displayEvents.value) {
    // 重试是调用层状态，走外层标题，不占一轮里的动作位
    if (event.kind === 'retry') continue

    if (event.kind === 'think') {
      const title = (event.detail ?? '').trim()

      // 模型没说话，这一轮不单独成行
      if (!title || GENERIC_TITLES.has(title)) continue

      current = {
        id: `round-${event.id}`,
        title,
        state: event.state,
        items: [],
        meta: '',
      }
      result.push(current)
      continue
    }

    const round = ensureRound()

    round.items.push(event)
    if (stillRunning(event)) round.state = 'running'
  }

  // 一轮里一个动作都没有（模型直接回答），没必要留一行
  const visible = result.filter(
    (round) => round.items.length > 0 || round.state === 'running',
  )

  visible.forEach((round) => {
    if (round.state === 'running') {
      round.meta = '进行中'
      return
    }

    if (round.items.length === 0) {
      round.meta = ''
      return
    }

    const start = round.items[0]?.startedAt
    const end = round.items[round.items.length - 1]?.endedAt
    const duration = start && end ? formatMs(end - start) : ''

    round.meta = [`${round.items.length} 个动作`, duration]
      .filter(Boolean)
      .join(' · ')
  })

  return visible
})

/** 正在执行的那一轮自动展开，结束后自动收起；手动点过的以手动为准 */
const openRounds = ref<Record<string, boolean>>({})

function isRoundOpen(round: Round): boolean {
  const explicit = openRounds.value[round.id]
  return explicit === undefined ? round.state === 'running' : explicit
}

function toggleRound(round: Round) {
  openRounds.value[round.id] = !isRoundOpen(round)
}

/** 有没有可展开的内容（只有思考事件时没有） */
const hasContent = computed(() => rounds.value.length > 0)

// 开始执行就展开，整轮结束才收起（用户手动点过的除外）。
// 没有内容时保持一行，不拉成空盒子。必须 immediate：
// 消息一发出 active 就是 true，等不到「变化」就不会展开。
watch(
  [busy, hasContent],
  ([running, content]) => {
    if (!content) {
      expanded.value = false
      return
    }

    if (running) {
      manual = false
      expanded.value = true
      pinned = true
      return
    }

    if (!manual) expanded.value = false
  },
  { immediate: true },
)

/** 正在跑的那一轮（收起时，外层直接用它的标题） */
const activeRound = computed(() => {
  // 从后往前找「整轮还在跑」的，避免后面已结束的轮挡住正在执行的那一轮
  for (let i = rounds.value.length - 1; i >= 0; i -= 1) {
    const round = rounds.value[i]!
    if (round.state === 'running') return round
  }

  return undefined
})

const headline = computed(() => {
  // 正在重试模型调用：最高优先级，让用户直接看到卡在哪一步
  if (retrying.value) return `${retrying.value.label}…`

  // 执行中：把当前轮的标题同步到外层
  if (activeRound.value) return activeRound.value.title

  // 等用户填表：既不是「已完成」，也不是在跑
  if (props.waiting) return '等待你确认…'

  // 模型在输出答案——输出本身也是一种思考，不再单列「生成中」
  if (props.active) return '思考中…'

  // 被用户中止：不管做了几步，都不能说"已完成"
  if (props.stopped) return '已停止'

  if (finished.value) return '已完成'

  // 失败收尾：沿用最后一次重试事件的原文，链路更直观
  const note = (lastRetry.value?.detail ?? '').trim()
  if (note) return note

  return retries.value.length > 0 ? `重试 ${retries.value.length} 次后失败` : '已停止'
})

// 调试用：顶部标题每次变化都打一行，方便对照「那一刻应该显示什么」
if (import.meta.env.DEV) {
  watch(headline, (value) => {
    console.log(
      '[timeline] headline →',
      value,
      rounds.value.map((round) => `${round.title.slice(0, 12)}(${round.state})`),
    )
  })
}
</script>

<template>
  <div
    v-if="visible"
    ref="cardEl"
    class="timeline"
    :class="{ 'timeline--collapsed': !expanded }"
  >
    <button
      class="timeline__head"
      :class="{ 'timeline__head--static': !hasContent }"
      type="button"
      :aria-expanded="hasContent ? expanded : undefined"
      @click="toggleHeader"
    >
      <span class="timeline__status" :class="{ 'is-failed': failed }">
        <span v-if="busy" class="spinner" />
        <AppIcon
          v-else
          :name="stopped ? 'stop' : finished && !waiting ? 'check' : failed ? 'close' : 'dot'"
          :size="13"
        />
      </span>

      <span class="timeline__title">{{ headline }}</span>
      <span v-if="steps.length" class="timeline__meta">
        {{ doneCount }}/{{ steps.length }} 步
        <template v-if="totalDuration"> · {{ totalDuration }}</template>
      </span>

      <AppIcon
        v-if="hasContent"
        class="timeline__chevron"
        :name="expanded ? 'chevron' : 'chevron-right'"
        :size="14"
      />
    </button>

    <div class="timeline__body" @transitionend="nudgeRepaint">
      <div class="timeline__clip">
        <ul ref="listEl" class="timeline__list" @scroll.passive="onScroll">
          <li v-for="round in rounds" :key="round.id" class="timeline__round">
            <button
              class="timeline__round-head"
              type="button"
              :aria-expanded="isRoundOpen(round)"
              @click="toggleRound(round)"
            >
              <span class="timeline__icon">
                <span v-if="round.state === 'running'" class="spinner spinner--sm" />
                <AppIcon v-else name="check" :size="13" />
              </span>

              <span class="timeline__text">
                <span
                  class="timeline__label"
                  @mouseenter="onTitleEnter($event, round.title)"
                  @mouseleave="hideTooltip"
                >
                  {{ round.title }}
                </span>
                <span v-if="round.meta" class="timeline__detail">
                  {{ round.meta }}
                </span>

                <AppIcon
                  v-if="round.items.length"
                  class="timeline__chevron-inline"
                  :name="isRoundOpen(round) ? 'chevron' : 'chevron-right'"
                  :size="13"
                />
              </span>
            </button>

            <div
              v-if="round.items.length"
              class="timeline__children-slot"
              :class="{ 'is-open': isRoundOpen(round) }"
            >
              <div class="timeline__children-clip">
                <ul class="timeline__round-items">
                  <li
                    v-for="event in round.items"
                    :key="event.id"
                    class="timeline__row"
                  >
                    <div
                      class="timeline__item"
                      :class="[
                        `is-${event.state}`,
                        { 'is-expandable': event.children?.length },
                      ]"
                      @click="event.children?.length ? toggle(event.id) : undefined"
                    >
                      <span class="timeline__icon">
                        <span
                          v-if="event.state === 'running'"
                          class="spinner spinner--sm"
                        />
                        <AppIcon
                          v-else
                          :name="kindIcons[event.kind] ?? 'dot'"
                          :size="13"
                        />
                      </span>

                      <span class="timeline__text">
                        <span class="timeline__label">{{ event.label }}</span>
                        <span v-if="event.detail" class="timeline__detail">
                          {{ event.detail }}
                        </span>

                        <AppIcon
                          v-if="event.children?.length"
                          class="timeline__chevron-inline"
                          :name="openIds[event.id] ? 'chevron' : 'chevron-right'"
                          :size="13"
                        />
                      </span>
                    </div>

                    <div
                      v-if="event.children?.length"
                      class="timeline__children-slot"
                      :class="{ 'is-open': openIds[event.id] }"
                    >
                      <div class="timeline__children-clip">
                        <ul class="timeline__children">
                          <li
                            v-for="child in event.children"
                            :key="child.id"
                            class="timeline__item timeline__item--child"
                            :class="`is-${child.state}`"
                          >
                            <span class="timeline__icon">
                              <span
                                v-if="child.state === 'running'"
                                class="spinner spinner--sm"
                              />
                              <AppIcon
                                v-else
                                :name="kindIcons[child.kind] ?? 'dot'"
                                :size="12"
                              />
                            </span>

                            <span class="timeline__text">
                              <span class="timeline__label">{{ child.label }}</span>
                              <span v-if="child.detail" class="timeline__detail">
                                {{ child.detail }}
                              </span>
                            </span>
                          </li>
                        </ul>
                      </div>
                    </div>
                  </li>
                </ul>
              </div>
            </div>
          </li>
        </ul>

        <div class="timeline__fade" :class="{ 'is-visible': showFade }" />
      </div>
    </div>
  </div>
</template>
