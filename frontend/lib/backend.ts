/** Returns headers for server-to-server calls to the FastAPI backend.
 *  Adds X-Backend-Token when BACKEND_API_TOKEN is set (never exposed to browser).
 */
export function backendHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token = process.env.BACKEND_API_TOKEN
  return token ? { 'X-Backend-Token': token, ...extra } : { ...extra }
}
