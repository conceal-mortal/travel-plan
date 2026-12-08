import html2canvas from 'html2canvas'
import jsPDF from 'jspdf'

const CONTENT_SELECTOR = '[data-export-root]'
const MAP_CONTAINER_ID = 'amap-container'

/** 与 styles/tokens.css 保持一致，导出时无法读到 CSS 变量就退化为这些值 */
const EXPORT = {
  paper: '#f6f4ef',
  sheet: '#ffffff',
  ink: '#151b18',
  inkMid: '#4e5752',
  signal: '#1b4d3e',
  rule: 'rgba(21, 27, 24, 0.1)',
  fontBody:
    '"Plus Jakarta Sans", "Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif',
  fontDisplay:
    '"Noto Serif SC", "Source Han Serif SC", "Songti SC", "Cormorant Garamond", "STZhongsong", Georgia, serif',
} as const

function restyleClone(container: HTMLElement): void {
  // 导出图/PDF 中隐藏纯交互控件（返回、编辑、导出按钮、吸顶切换条、翻页按钮）
  container
    .querySelectorAll<HTMLElement>(
      '.masthead-card__top, .day-nav, .day__focus, .plate__pager, .back-top',
    )
    .forEach((element) => {
      element.style.setProperty('display', 'none')
    })

  container
    .querySelectorAll<HTMLElement>('.plate, .dossier-col, .mobile-submit')
    .forEach((element) => {
      element.style.setProperty('position', 'static')
      element.style.setProperty('top', 'auto')
      element.style.setProperty('bottom', 'auto')
    })

  container.querySelectorAll<HTMLElement>('.plate__map').forEach((element) => {
    element.style.setProperty('height', '450px')
    element.style.setProperty('min-height', '450px')
  })

  container.style.setProperty('background-color', EXPORT.paper)
  container.style.setProperty('color', EXPORT.ink)
  container.style.setProperty('font-family', EXPORT.fontBody)

  container.querySelectorAll<HTMLElement>('h1, h2, h3, .summary__value').forEach((element) => {
    element.style.setProperty('font-family', EXPORT.fontDisplay)
  })
}

function replaceMapWithSnapshot(container: HTMLElement): void {
  const liveMap = document.getElementById(MAP_CONTAINER_ID)
  const cloneTarget = container.querySelector<HTMLElement>(`#${MAP_CONTAINER_ID}`)
  if (!liveMap || !cloneTarget) return

  const layers = Array.from(liveMap.querySelectorAll('canvas'))
  if (layers.length === 0) return

  const width = liveMap.clientWidth
  const height = liveMap.clientHeight
  if (width === 0 || height === 0) return

  let snapshot: string
  try {
    const composed = document.createElement('canvas')
    composed.width = width
    composed.height = height
    const ctx = composed.getContext('2d')
    if (!ctx) return

    ctx.fillStyle = EXPORT.sheet
    ctx.fillRect(0, 0, width, height)

    for (const layer of layers) {
      const rect = layer.getBoundingClientRect()
      const parentRect = liveMap.getBoundingClientRect()
      ctx.drawImage(
        layer,
        rect.left - parentRect.left,
        rect.top - parentRect.top,
        rect.width,
        rect.height,
      )
    }

    snapshot = composed.toDataURL('image/png')
  } catch {
    return
  }

  const img = document.createElement('img')
  img.src = snapshot
  img.style.width = '100%'
  img.style.height = '100%'
  img.style.objectFit = 'cover'
  img.style.display = 'block'
  cloneTarget.replaceChildren(img)
}

async function renderSnapshot(): Promise<HTMLCanvasElement> {
  const element = document.querySelector<HTMLElement>(CONTENT_SELECTOR)
  if (!element) {
    throw new Error('页面上没有可导出的内容，行程可能尚未渲染完成')
  }

  const width = Math.round(element.getBoundingClientRect().width)
  if (width === 0) {
    throw new Error('内容宽度为 0，无法导出（页面可能被隐藏）')
  }

  const exportContainer = document.createElement('div')
  exportContainer.style.width = `${width}px`
  exportContainer.style.padding = '32px'
  exportContainer.style.backgroundColor = EXPORT.paper
  exportContainer.style.color = EXPORT.ink
  exportContainer.style.fontFamily = EXPORT.fontBody
  exportContainer.style.position = 'absolute'
  exportContainer.style.left = '-9999px'
  exportContainer.style.top = '0'
  exportContainer.innerHTML = element.innerHTML

  replaceMapWithSnapshot(exportContainer)
  restyleClone(exportContainer)

  document.body.appendChild(exportContainer)

  try {
    return await html2canvas(exportContainer, {
      backgroundColor: EXPORT.paper,
      scale: 2,
      logging: false,
      useCORS: true,
      windowWidth: width,
    })
  } finally {
    document.body.removeChild(exportContainer)
  }
}

function triggerDownload(href: string, filename: string): void {
  const link = document.createElement('a')
  link.download = filename
  link.href = href
  link.click()
}

function buildFilename(city: string, ext: string): string {
  const stamp = new Date().toISOString().replace(/[:.]/g, '-')
  const safeCity = city.replace(/[\\/:*?"<>|]/g, '')
  return `旅行计划_${safeCity}_${stamp}.${ext}`
}

export async function exportPlanAsImage(city: string): Promise<void> {
  const canvas = await renderSnapshot()
  triggerDownload(canvas.toDataURL('image/png'), buildFilename(city, 'png'))
}

export async function exportPlanAsPdf(city: string): Promise<void> {
  const canvas = await renderSnapshot()
  const imgData = canvas.toDataURL('image/png')

  const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const pageWidth = pdf.internal.pageSize.getWidth()
  const pageHeight = pdf.internal.pageSize.getHeight()
  const imgHeight = (canvas.height * pageWidth) / canvas.width

  let heightLeft = imgHeight
  let position = 0

  pdf.addImage(imgData, 'PNG', 0, position, pageWidth, imgHeight)
  heightLeft -= pageHeight

  while (heightLeft > 0) {
    position = heightLeft - imgHeight
    pdf.addPage()
    pdf.addImage(imgData, 'PNG', 0, position, pageWidth, imgHeight)
    heightLeft -= pageHeight
  }

  pdf.save(buildFilename(city, 'pdf'))
}
