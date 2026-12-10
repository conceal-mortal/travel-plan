import AMapLoader from '@amap/amap-jsapi-loader'

type AMapNamespace = Record<string, any>
declare global {
  interface Window { _AMapSecurityConfig?: { securityJsCode?: string }; AMap?: AMapNamespace }
}

let loaderPromise: Promise<AMapNamespace> | null = null
const PLUGINS = ['AMap.Marker', 'AMap.Polyline', 'AMap.InfoWindow', 'AMap.Scale', 'AMap.ToolBar']

export function loadAMap(): Promise<AMapNamespace> {
  if (loaderPromise) return loaderPromise
  const key = import.meta.env.VITE_AMAP_WEB_JS_KEY
  if (!key) return Promise.reject(new Error('未配置 VITE_AMAP_WEB_JS_KEY，无法加载地图'))
  const securityJsCode = import.meta.env.VITE_AMAP_SECURITY_JS_CODE
  if (securityJsCode) window._AMapSecurityConfig = { securityJsCode }
  loaderPromise = AMapLoader.load({ key, version: '2.0', plugins: PLUGINS }).catch((err: unknown) => {
    loaderPromise = null
    throw err
  })
  return loaderPromise
}

export function describeAMapError(error: unknown): string {
  const raw = error instanceof Error ? error.message : String(error)
  if (!import.meta.env.VITE_AMAP_WEB_JS_KEY) return '未配置高德 Web 端 Key（VITE_AMAP_WEB_JS_KEY）'
  if (/INVALID_USER_SCODE|USERKEY_PLAT_NOMATCH|INVALID_USER_KEY/i.test(raw)) return '高德 Key 无效或与安全密钥不匹配，请检查 Key 与 securityJsCode'
  if (/NETWORK|Failed to fetch|timeout/i.test(raw)) return '高德地图脚本加载失败，请检查网络或代理'
  if (/Pixel\(NaN|Invalid Object|尺寸为 0/i.test(raw)) return '地图容器尺寸异常，请检查页面布局'
  return `地图加载失败：${raw}`
}
