/**
 * Enhanced page extraction — stability wait, lazy-load scroll, Readability, Turndown Markdown.
 */

import { Readability } from '@mozilla/readability'
import TurndownService from 'turndown'
import type { ImageInfo, PagePayload } from '../shared/types'

const MAX_LINKS = 100
const STABILITY_WAIT_MS = 1500
const SCROLL_STEP_DELAY_MS = 300
const SCROLL_BOTTOM_WAIT_MS = 800

const NOISE_SELECTORS =
  'script, style, noscript, nav, footer, aside, form, input, textarea, button, select, [type="password"]'

const turndown = new TurndownService({
  headingStyle: 'atx',
  codeBlockStyle: 'fenced',
  emDelimiter: '*',
})

turndown.addRule('fencedCode', {
  filter: (node: HTMLElement) =>
    node.nodeName === 'PRE' &&
    node.firstChild !== null &&
    node.firstChild.nodeName === 'CODE',
  replacement: (_content: string, node: HTMLElement) => {
    const code = node.innerText || ''
    return `\n\`\`\`\n${code}\n\`\`\`\n`
  },
})

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function getScrollDepth(): number {
  const scrollHeight = document.documentElement.scrollHeight
  if (scrollHeight <= 0) return 0
  const scrolled = window.scrollY + window.innerHeight
  return Math.min(100, Math.round((scrolled / scrollHeight) * 100))
}

/** Scroll to bottom in steps to trigger lazy load, then restore position */
async function scrollToLoadLazyContent(): Promise<void> {
  const originalY = window.scrollY
  const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight)
  const step = Math.max(window.innerHeight, 400)

  for (let y = 0; y <= maxScroll; y += step) {
    window.scrollTo(0, y)
    await sleep(SCROLL_STEP_DELAY_MS)
  }

  window.scrollTo(0, maxScroll)
  await sleep(SCROLL_BOTTOM_WAIT_MS)
  window.scrollTo(0, originalY)
  await sleep(200)
}

function getCanonical(): string {
  const link = document.querySelector('link[rel="canonical"]') as HTMLLinkElement | null
  return link?.href || location.href
}

function getMetaDescription(): string {
  const meta =
    document.querySelector('meta[name="description"]') ||
    document.querySelector('meta[property="og:description"]')
  return meta?.getAttribute('content')?.trim() || ''
}

/** Clone body and remove noise nodes */
function cleanBodyClone(): HTMLElement {
  const clone = document.body.cloneNode(true) as HTMLElement
  clone.querySelectorAll(NOISE_SELECTORS).forEach((el) => el.remove())
  clone.querySelectorAll('[contenteditable="true"]').forEach((el) => el.remove())
  return clone
}

function extractHeadings(root: ParentNode): string[] {
  const headings: string[] = []
  root.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach((el) => {
    const text = (el as HTMLElement).innerText?.trim()
    if (text) headings.push(text)
  })
  return headings
}

function extractParagraphs(root: ParentNode): string[] {
  const paragraphs: string[] = []
  root.querySelectorAll('p').forEach((el) => {
    const text = (el as HTMLElement).innerText?.trim()
    if (text && text.length > 10) paragraphs.push(text)
  })
  return paragraphs.slice(0, 200)
}

function extractTables(root: ParentNode): string[] {
  const tables: string[] = []
  root.querySelectorAll('table').forEach((el) => {
    const text = (el as HTMLElement).innerText?.trim()
    if (text) tables.push(text.slice(0, 5000))
  })
  return tables.slice(0, 20)
}

function extractCodeBlocks(root: ParentNode): string[] {
  const blocks: string[] = []
  root.querySelectorAll('pre, code').forEach((el) => {
    const text = (el as HTMLElement).innerText?.trim()
    if (text && text.length > 5) blocks.push(text.slice(0, 10000))
  })
  return [...new Set(blocks)].slice(0, 50)
}

function extractImages(root: ParentNode): ImageInfo[] {
  const images: ImageInfo[] = []
  root.querySelectorAll('img[src]').forEach((el) => {
    const img = el as HTMLImageElement
    images.push({
      alt: img.alt?.trim() || '',
      src: img.src,
    })
  })
  return images.slice(0, 100)
}

function extractLinks(root: ParentNode): string[] {
  const links = new Set<string>()
  root.querySelectorAll('a[href]').forEach((el) => {
    const href = (el as HTMLAnchorElement).href
    if (href && !href.startsWith('javascript:')) links.add(href)
  })
  return Array.from(links).slice(0, MAX_LINKS)
}

/** Readability main content; fall back to cleaned body on failure */
function extractMainContent(): { html: string; text: string; title: string } {
  try {
    const docClone = document.cloneNode(true) as Document
    const reader = new Readability(docClone, { charThreshold: 100 })
    const article = reader.parse()
    if (article?.content) {
      return {
        html: article.content,
        text: article.textContent?.replace(/\s+/g, ' ').trim() || '',
        title: article.title || document.title || '',
      }
    }
  } catch {
    // Readability failed — use fallback
  }

  const cleaned = cleanBodyClone()
  return {
    html: cleaned.innerHTML,
    text: cleaned.innerText.replace(/\s+/g, ' ').trim(),
    title: document.title || '',
  }
}

function htmlToMarkdown(html: string): string {
  try {
    return turndown.turndown(html)
  } catch {
    return ''
  }
}

/**
 * Enhanced extraction flow:
 * 1. Wait for page stability
 * 2. Scroll to trigger lazy loading
 * 3. Structured extract + Readability + Turndown
 */
export async function enhancedExtractPage(): Promise<PagePayload> {
  await sleep(STABILITY_WAIT_MS)
  await scrollToLoadLazyContent()

  const scrollDepth = getScrollDepth()
  const cleaned = cleanBodyClone()
  const main = extractMainContent()

  const htmlExcerpt = main.html
  const markdown = htmlToMarkdown(main.html)
  const rawText = main.text || cleaned.innerText.replace(/\s+/g, ' ').trim()

  return {
    title: main.title || document.title || '',
    url: location.href,
    hostname: location.hostname,
    canonical: getCanonical(),
    meta_description: getMetaDescription(),
    captured_at: new Date().toISOString(),
    raw_text: rawText,
    html_excerpt: htmlExcerpt,
    markdown,
    headings: extractHeadings(cleaned),
    paragraphs: extractParagraphs(cleaned),
    tables: extractTables(cleaned),
    code_blocks: extractCodeBlocks(cleaned),
    images: extractImages(cleaned),
    links: extractLinks(cleaned),
    scroll_depth: scrollDepth,
  }
}
