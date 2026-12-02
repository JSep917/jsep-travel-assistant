import MarkdownIt from 'markdown-it'

const md = new MarkdownIt({
  html: false, // 不信任模型输出里的原始 HTML
  linkify: true,
  breaks: true,
})

const COPY_ICON =
  '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5.5A2.5 2.5 0 0 0 12.5 3H6a2 2 0 0 0-2 2v7.5A2.5 2.5 0 0 0 6.5 15"/></svg>'

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

/** 代码块加一条标题栏，右侧放复制按钮（点击事件在 MarkdownBody 里代理） */
md.renderer.rules.fence = (tokens, idx) => {
  const token = tokens[idx]!
  const info = (token.info || '').trim()
  const rawLang = info.split(/\s+/)[0] || 'text'
  const lang = escapeHtml(rawLang)
  const code = escapeHtml(token.content.replace(/\n$/, ''))

  return [
    '<div class="code-block">',
    '<div class="code-block__head">',
    `<span class="code-block__lang">${lang}</span>`,
    `<button class="code-copy" type="button" aria-label="复制代码">${COPY_ICON}<span>复制</span></button>`,
    '</div>',
    `<pre><code class="language-${lang}">${code}</code></pre>`,
    '</div>',
  ].join('')
}

/** 外部链接一律新开窗口 */
md.renderer.rules.link_open = (tokens, idx, options, _env, self) => {
  const token = tokens[idx]!
  token.attrSet('target', '_blank')
  token.attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, idx, options)
}

/** 表格外面套一层容器，窄屏时可以横向滚动而不是撑破布局 */
md.renderer.rules.table_open = () => '<div class="table-wrap"><table>\n'
md.renderer.rules.table_close = () => '</table></div>\n'

export function renderMarkdown(source: string): string {
  return md.render(source)
}
