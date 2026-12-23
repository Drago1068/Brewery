export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

const BREWERY_ID_KEY = "brewing.breweryId";
/** The brewery this page is showing. Another tab can open a different one, and a save from this
 * page must then be refused, not land in the wrong brewery; the server compares the header. */
let pageBrewery: string | null | undefined;

const breweryOnPage = () => (pageBrewery === undefined ? (pageBrewery = window.localStorage.getItem(BREWERY_ID_KEY)) : pageBrewery);

/** Call with the brewery that is open now, or null after signing out. */
export function setPageBrewery(id: string | null) {
  pageBrewery = id;
  if (id) window.localStorage.setItem(BREWERY_ID_KEY, id);
  else window.localStorage.removeItem(BREWERY_ID_KEY);
}

/** What the server says is open. A page already showing another brewery keeps its own until it is
 * reloaded, so its saves are refused; the next page load starts with the right one. */
export function noteOpenBrewery(id: string) {
  if (!breweryOnPage()) pageBrewery = id;
  window.localStorage.setItem(BREWERY_ID_KEY, id);
}

let bootstrapping: Promise<void> | undefined;

/** One request however many callers are waiting: each one replaces the last token. */
function bootstrapCsrf(): Promise<void> {
  bootstrapping ??= (async () => {
    try {
      const bootstrap = await fetch("/api/v1/auth/csrf", { credentials: "include" });
      if (bootstrap.ok) {
        const body = await bootstrap.json();
        if (body.csrf_token) sessionStorage.setItem("csrf_token", body.csrf_token);
      }
    } catch {
      /* brew-day remains usable via manual retry after login */
    }
  })().finally(() => { bootstrapping = undefined; });
  return bootstrapping;
}

export async function apiFetch<T>(path: string, init?: RequestInit, retried = false): Promise<T> {
  if (typeof window !== "undefined" && !sessionStorage.getItem("csrf_token") && path !== "/auth/login") {
    await bootstrapCsrf();
  }
  const csrf = typeof window !== "undefined" ? sessionStorage.getItem("csrf_token") : null;
  const brewery = typeof window !== "undefined" ? breweryOnPage() : null;
  const headers: Record<string, string> = {
    ...(csrf ? { "X-CSRF-Token": csrf } : {}),
    ...(brewery ? { "X-Brewery-Id": brewery } : {}),
    ...(init?.headers as Record<string, string> | undefined),
  };
  const isForm = typeof FormData !== "undefined" && init?.body instanceof FormData;
  if (!isForm && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers,
  });
  if (path === "/auth/login" && response.ok) {
    const body = await response.clone().json().catch(() => null);
    if (body?.csrf_token) sessionStorage.setItem("csrf_token", body.csrf_token);
    if (body?.brewery_id) setPageBrewery(body.brewery_id);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: "Request failed" }));
    if (body.code === "CSRF_REJECTED" && !retried) {
      // Another tab asked for a token since, which replaced this tab's: get a new one and resend.
      sessionStorage.removeItem("csrf_token");
      return apiFetch<T>(path, init, true);
    }
    if (body.code === "BREWERY_CHANGED") {
      throw new ApiError("Another brewery was opened in this browser. Switch back to it to save here, or reload this page.", response.status);
    }
    const detail = body.detail;
    let message = "Request failed";
    if (typeof detail === "string") message = detail;
    else if (Array.isArray(detail)) {
      message = detail
        .map((item: { msg?: string } | string) =>
          typeof item === "string" ? item : item?.msg ?? JSON.stringify(item),
        )
        .join("; ");
    } else if (detail && typeof detail === "object") {
      message = detail.message || detail.msg || JSON.stringify(detail);
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
