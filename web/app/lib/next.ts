export function safeNext(params: URLSearchParams, fallback: string) {
  const next = params.get("next");
  return next && /^\/(?![/\\])/.test(next) ? next : fallback;
}
