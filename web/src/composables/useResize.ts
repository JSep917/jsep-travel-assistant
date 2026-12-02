import { ref } from 'vue'

interface Options {
  initial: number
  min: number
  max: number
  /** 1 = 向右拖变宽（左侧栏）；-1 = 向左拖变宽（右侧栏） */
  dir: 1 | -1
  storageKey: string
}

function clamp(value: number, min: number, max: number) {
  return Math.min(Math.max(value, min), max)
}

/**
 * 侧栏拖拽调宽：宽度写入 localStorage，下次打开沿用。
 * 用 pointer 事件而不是 mousemove，触摸板/触屏也能拖。
 */
export function useResize(options: Options) {
  const width = ref(options.initial)

  try {
    const saved = Number(localStorage.getItem(options.storageKey))

    if (Number.isFinite(saved) && saved > 0) {
      width.value = clamp(saved, options.min, options.max)
    }
  } catch {
    // 隐私模式下 localStorage 不可用，用默认宽度
  }

  let startX = 0
  let startWidth = 0

  function onPointerMove(event: PointerEvent) {
    const delta = (event.clientX - startX) * options.dir
    width.value = clamp(startWidth + delta, options.min, options.max)
  }

  function stop() {
    window.removeEventListener('pointermove', onPointerMove)
    window.removeEventListener('pointerup', stop)
    window.removeEventListener('pointercancel', stop)
    document.body.classList.remove('is-resizing')

    try {
      localStorage.setItem(options.storageKey, String(width.value))
    } catch {
      // 存不进去不影响使用
    }
  }

  function onPointerDown(event: PointerEvent) {
    event.preventDefault()
    startX = event.clientX
    startWidth = width.value

    document.body.classList.add('is-resizing')
    window.addEventListener('pointermove', onPointerMove)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
  }

  return { width, onPointerDown }
}
