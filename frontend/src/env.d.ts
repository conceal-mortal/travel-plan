/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** 后端地址；留空则走相对路径（由 dev proxy / 生产反代转发） */
  readonly VITE_API_BASE_URL?: string
  /** 高德 Web 端（JS API）Key */
  readonly VITE_AMAP_WEB_JS_KEY: string
  /** 高德 JS API 安全密钥；2021-12 之后申请的 Key 必填 */
  readonly VITE_AMAP_SECURITY_JS_CODE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
