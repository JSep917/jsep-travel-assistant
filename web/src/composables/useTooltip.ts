import { reactive } from 'vue'

/** 全局只有一个浮层，避免同时冒出两个 */
export const tooltip = reactive({
  visible: false,
  text: '',
  top: 0,
  above: true,
  /** 左边的元素用 left 锚定 */
  left: null as number | null,
  /** 右边的元素用 right 锚定，浮层从元素右缘往左展开，不会被宽度钳制推远 */
  right: null as number | null,
  maxWidth: 420,
})

/** 悬浮多久才显示：太快弹出来反而干扰阅读 */
const DEFAULT_DELAY = 900

let timer: number | undefined
let anchor: HTMLElement | null = null

/**
 * 在鼠标位置上显示提示（默认延迟 900ms）。
 * 用法：`@mouseenter="showTooltip($event, text)" @mouseleave="hideTooltip"`
 */
export function showTooltip(
  event: MouseEvent,
  text?: string | null,
  delay = DEFAULT_DELAY,
) {
  const content = (text ?? '').trim()
  if (!content) return

  const target = event.currentTarget
  if (!(target instanceof HTMLElement)) return

  window.clearTimeout(timer)
  anchor = target

  timer = window.setTimeout(() => {
    // 元素可能已经滚走或被移除
    if (!anchor || !anchor.isConnected) return

    const rect = anchor.getBoundingClientRect()
    const maxWidth = Math.min(420, window.innerWidth - 24)
    const above = rect.top > 120

    // 靠右的元素用 right 锚定：浮层从元素右缘向左长，
    // 否则会被 max-width 钳制推到左边很远，看起来像飘到了别的地方
    const nearRight = rect.left + maxWidth > window.innerWidth - 12

    Object.assign(tooltip, {
      visible: true,
      text: content,
      top: above ? rect.top : rect.bottom,
      above,
      left: nearRight ? null : Math.max(12, rect.left),
      right: nearRight ? Math.max(12, window.innerWidth - rect.right) : null,
      maxWidth,
    })
  }, delay)
}

export function hideTooltip() {
  window.clearTimeout(timer)
  anchor = null

  if (tooltip.visible) tooltip.visible = false
}
