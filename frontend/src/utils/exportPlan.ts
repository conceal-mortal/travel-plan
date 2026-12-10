import html2canvas from 'html2canvas'
import jsPDF from 'jspdf'

const EXPORT = {
  paper: '#f6f4ef',
  sheet: '#ffffff',
  ink: '#151b18',
  fontBody: '"Plus Jakarta Sans", "Noto Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif',
  fontDisplay: '"Noto Serif SC", "Source Han Serif SC", "Songti SC", "Cormorant Garamond", Georgia, serif',
} as const

function replaceMapWithSnapshot(container: HTMLElement): void {
  const liveMap = document.getElementById('amap-container')
  const cloneTarget = container.querySelector<HTMLElement>('#amap-container')
  if (!liveMap || !cloneTarget) return
  const layers = Array.from(liveMap.querySelectorAll('canvas'))
  const { clientWidth: width, clientHeight: height } = liveMap
  if (!layers.length || !width || !height) return
  try {
    const composed = document.createElement('canvas')
    composed.width = width
    composed.height = height
    const ctx = composed.getContext('2d')
    if (!ctx) return
    ctx.fillStyle = EXPORT.sheet
    ctx.fillRect(0, 0, width, height)
    const parentRect = liveMap.getBoundingClientRect()
    for (const layer of layers) {
      const r = layer.getBoundingClientRect()
      ctx.drawImage(layer, r.left - parentRect.left, r.top - parentRect.top, r.width, r.height)
    }
    const img = document.createElement('img')
    img.src = composed.toDataURL('image/png')
    Object.assign(img.style, { width: '100%', height: '100%', objectFit: 'cover', display: 'block' })
    cloneTarget.replaceChildren(img)
  } catch { /* 跨域瓦片污染 canvas 时跳过地图截图，保证导出继续 */ }
}

async function renderSnapshot(): Promise<HTMLCanvasElement> {
  const el = document.querySelector<HTMLElement>('[data-export-root]')
  if (!el) throw new Error('页面上没有可导出的内容，行程可能尚未渲染完成')
  const width = Math.round(el.getBoundingClientRect().width)
  if (!width) throw new Error('内容宽度为 0，无法导出')

  const clone = document.createElement('div')
  Object.assign(clone.style, {
    width: `${width}px`, padding: '32px', backgroundColor: EXPORT.paper, color: EXPORT.ink,
    fontFamily: EXPORT.fontBody, position: 'absolute', left: '-9999px', top: '0',
  })
  clone.innerHTML = el.innerHTML
  replaceMapWithSnapshot(clone)

  clone.querySelectorAll<HTMLElement>('.masthead-card__top, .day-nav, .day__focus, .plate__pager, .back-top').forEach((n) => (n.style.display = 'none'))
  clone.querySelectorAll<HTMLElement>('.plate, .dossier-col, .mobile-submit').forEach((n) => Object.assign(n.style, { position: 'static', top: 'auto', bottom: 'auto' }))
  clone.querySelectorAll<HTMLElement>('.plate__map').forEach((n) => Object.assign(n.style, { height: '420px', minHeight: '420px' }))
  clone.querySelectorAll<HTMLElement>('h1, h2, h3, .summary__value').forEach((n) => (n.style.fontFamily = EXPORT.fontDisplay))

  document.body.appendChild(clone)
  try {
    return await html2canvas(clone, { backgroundColor: EXPORT.paper, scale: 2, logging: false, useCORS: true, windowWidth: width })
  } finally {
    document.body.removeChild(clone)
  }
}

const buildFilename = (city: string, ext: string) =>
  `旅行计划_${city.replace(/[\\/:*?"<>|]/g, '')}_${new Date().toISOString().replace(/[:.]/g, '-')}.${ext}`

export async function exportPlanAsImage(city: string): Promise<void> {
  const canvas = await renderSnapshot()
  const a = document.createElement('a')
  a.download = buildFilename(city, 'png')
  a.href = canvas.toDataURL('image/png')
  a.click()
}

export async function exportPlanAsPdf(city: string): Promise<void> {
  const canvas = await renderSnapshot()
  const imgData = canvas.toDataURL('image/png')
  const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const pw = pdf.internal.pageSize.getWidth()
  const ph = pdf.internal.pageSize.getHeight()
  const ih = (canvas.height * pw) / canvas.width
  let left = ih
  pdf.addImage(imgData, 'PNG', 0, 0, pw, ih)
  left -= ph
  while (left > 0) {
    pdf.addPage()
    pdf.addImage(imgData, 'PNG', 0, left - ih, pw, ih)
    left -= ph
  }
  pdf.save(buildFilename(city, 'pdf'))
}
