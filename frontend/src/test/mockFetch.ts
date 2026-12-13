import { vi } from "vitest";
import { handleMock } from "../../mocks/fixtures";

/** Remplace fetch par le routeur factice ; retourne le mock pour inspecter les appels. */
export function installMockFetch(override?: (method: string, url: string, body?: unknown) => { status: number; body: unknown } | undefined) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
    const r = override?.(method, url, body) ?? handleMock(method, url, body);
    return new Response(JSON.stringify(r.body), {
      status: r.status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
