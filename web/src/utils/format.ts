/** 把毫秒数格式化成看得懂的时长；没有数据才返回「—」 */
export function formatMs(value: unknown): string {
  // undefined / null / 空串 = 压根没上报耗时
  if (value === null || value === undefined || value === '') return '—'

  const ms = Number(value)
  if (!Number.isFinite(ms) || ms < 0) return '—'

  // 后端精度是 0.1ms，再小就只剩 0.0 了，别显示这个假数字
  if (ms < 0.05) return '< 0.1 ms'
  if (ms < 10) return `${ms.toFixed(1)} ms`

  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`
}

const MINUTE = 60_000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

/** 相对时间：刚刚 / N 分钟前 / N 小时前 / N 天前 / 月-日 */
export function formatRelative(iso: string, now = Date.now()): string {
  if (!iso) return ''

  const time = new Date(iso).getTime()
  if (Number.isNaN(time)) return ''

  const diff = now - time

  // 时钟误差导致的「未来时间」也当成刚刚
  if (diff < MINUTE) return '刚刚'
  if (diff < HOUR) return `${Math.floor(diff / MINUTE)} 分钟前`
  if (diff < DAY) return `${Math.floor(diff / HOUR)} 小时前`
  if (diff < 7 * DAY) return `${Math.floor(diff / DAY)} 天前`

  const date = new Date(time)
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日`
}
