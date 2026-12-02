import { ref } from 'vue'

type Theme = 'light' | 'dark'

const STORAGE_KEY = 'vue-chat-theme'

function readInitialTheme(): Theme {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'light' || saved === 'dark') return saved
  } catch {
    // 隐私模式下 localStorage 可能不可用，忽略即可
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
}

const theme = ref<Theme>(readInitialTheme())

function apply(value: Theme) {
  const root = document.documentElement

  // 切换瞬间关掉所有过渡：各元素过渡时长不一致，会露出「一半亮一半暗」
  // 的中间态（深色文字压在深色背景上）。一次性换色更干净。
  root.classList.add('theme-switching')
  root.dataset.theme = value

  window.requestAnimationFrame(() => {
    window.requestAnimationFrame(() => {
      root.classList.remove('theme-switching')
    })
  })
}

// index.html 里已经预置过一次，这里再同步一次，保证两者一致
apply(theme.value)

export function useTheme() {
  function setTheme(value: Theme) {
    theme.value = value
    apply(value)
    try {
      localStorage.setItem(STORAGE_KEY, value)
    } catch {
      // 存不进去也不影响使用
    }
  }

  function toggleTheme() {
    setTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  return { theme, setTheme, toggleTheme }
}
