import type { Report, Library } from './trace'
export type Input = File | number
const errors: Record<string, string> = {
  NOT_ELIGIBLE: '请重新核对所选案例和裁定状态。',
  INVALID_REQUEST: '提交内容不完整，请刷新后重试。',
  LOCKED: '口令无效，请重新解锁。',
  SIZE_LIMIT: '请选择非空且不超过 32 MB 的轨迹。',
  LINE_LIMIT: '最多支持 50,000 条记录。',
  LINE_SIZE: '发现空行或超过 4 MB 的记录。',
  MIXED_SESSION: '文件包含多个会话，请分开导入。',
  UNKNOWN_FORMAT: '无法识别首条记录。请选择 Codex 会话或 exec JSONL。',
  SOURCE_CHANGED: '来源或配置已改变，请重新预览后再批准。',
  ORIGIN_CONFLICT: '同一会话已有不同内容的报告。原报告已保留。',
  REVIEW_CHANGED: '标注与来源摘要不一致。',
  NOT_FOUND: '报告已删除、过期或不可用。',
  UNAVAILABLE: '本机服务暂时不可用，请检查终端。',
  DAMAGED: '报告完整性检查失败。',
  INVALID_POLICY: '无法读取本机来源清单。',
  INVALID_EXPERIMENT: '实验包校验失败。请核对计划、运行意图与独立收据。',
}
export async function request<T>(
  path: string,
  token = '',
  method = 'GET',
  body?: File | string,
  approval?: string,
): Promise<T> {
  const headers: Record<string, string> = { 'X-SameScale': 'studio' }
  if (token) headers.Authorization = 'Bearer ' + token
  if (body)
    headers['Content-Type'] = typeof body === 'string' ? 'application/json' : 'application/octet-stream'
  if (approval) headers['X-Approve'] = approval
  const response = await fetch('/api/' + path, {
    method,
    headers,
    body,
    redirect: 'error',
    cache: 'no-store',
  })
  if (!response.ok) {
    const { code } = await response.json().catch(() => ({}))
    throw new Error(
      errors[code] ??
        (response.status === 422
          ? '记录无法解析，请核对格式、版本和完整性。'
          : '无法完成操作，请检查本机服务。'),
    )
  }
  return response.status === 204 ? (undefined as T) : response.json()
}
export const listing = (token: string) => request<Library>('library', token)
export function preview(input: Input, token: string, approval?: string) {
  if (typeof input === 'number')
    return request<Report>('registered/' + input, token, 'POST', undefined, approval)
  if (!input.size || input.size > 32_000_000) throw new Error(errors.SIZE_LIMIT)
  return request<Report>('file', token, 'POST', input, approval)
}
export function download(data: Report) {
  const { keyLines: _index, ...evidence } = data
  const a = document.createElement('a')
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(evidence, null, 2)], { type: 'application/json' }),
  )
  a.download = 'samescale-' + data.id.slice(0, 12) + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 3000)
}
