import AMapLoader from '@amap/amap-jsapi-loader'

/**
 * 高德 JS API 加载器。
 *
 * 关键点：2021-12-02 之后申请的 Web 端 Key 必须配合「安全密钥」
 * （securityJsCode）使用，且必须在加载 JS API **之前** 写入
 * `window._AMapSecurityConfig`。原项目完全没有这一步，导致地图必然
 * 加载失败，且失败信息只有一句「地图加载失败」。
 */

type AMapNamespace = Record<string, any>

declare global {
  interface Window {
    _AMapSecurityConfig?: { securityJsCode?: string }
    AMap?: AMapNamespace
  }
}

let loaderPromise: Promise<AMapNamespace> | null = null

const PLUGINS = [
  'AMap.Marker',
  'AMap.Polyline',
  'AMap.InfoWindow',
  'AMap.Scale',
  'AMap.ToolBar'
]

/** 返回一个（进程内缓存的）高德地图命名空间 */
export function loadAMap(): Promise<AMapNamespace> {
  if (loaderPromise) return loaderPromise

  const key = import.meta.env.VITE_AMAP_WEB_JS_KEY
  if (!key) {
    return Promise.reject(
      new Error('未配置 VITE_AMAP_WEB_JS_KEY，无法加载地图')
    )
  }

  const securityJsCode = import.meta.env.VITE_AMAP_SECURITY_JS_CODE
  if (securityJsCode) {
    window._AMapSecurityConfig = { securityJsCode }
  }

  loaderPromise = AMapLoader.load({
    key,
    version: '2.0',
    plugins: PLUGINS
  }).catch((error: unknown) => {
    // 失败后清空缓存，允许用户重试（例如网络恢复后）
    loaderPromise = null
    throw error
  })

  return loaderPromise
}

/** 把加载失败翻译成人话，避免只显示「地图加载失败」 */
export function describeAMapError(error: unknown): string {
  const raw = error instanceof Error ? error.message : String(error)
  const key = import.meta.env.VITE_AMAP_WEB_JS_KEY

  if (!key) return '未配置高德 Web 端 Key（VITE_AMAP_WEB_JS_KEY）'
  if (/INVALID_USER_SCODE|USERKEY_PLAT_NOMATCH|INVALID_USER_KEY/i.test(raw)) {
    return '高德 Key 无效或与安全密钥不匹配，请检查 Key 与 securityJsCode'
  }
  if (/NETWORK|Failed to fetch|timeout/i.test(raw)) {
    return '高德地图脚本加载失败，请检查网络或代理'
  }
  if (/Pixel\(NaN|Invalid Object|尺寸为 0/i.test(raw)) {
    return '地图容器尺寸异常（宽或高为 0），请检查页面布局'
  }
  return `地图加载失败：${raw}`
}
