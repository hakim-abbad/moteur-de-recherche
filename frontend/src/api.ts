// Client de l'API FastAPI. Toutes les routes passent par /api (proxy Vite ou nginx).
export const API_BASE: string = import.meta.env.VITE_API_URL ?? "/api";

export type Method = "hybrid" | "vector" | "bm25";

export interface Product {
  id: number;
  name: string;
  article_type: string;
  colour: string;
  gender: string;
  category: string;
  price_mad: number;
  image_url: string;
  score: number | null;
}

export interface Filters {
  category?: string;
  article_type?: string;
  gender?: string;
  colour?: string;
  price_min?: number;
  price_max?: number;
}

export interface Facets {
  categories: string[];
  article_types: string[];
  genders: string[];
  colours: string[];
  price_min: number;
  price_max: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "user" | "admin";
  created_at: string;
}

export interface SearchLog {
  id: number;
  kind: "text" | "image";
  query: string;
  method: string;
  filters: Filters;
  result_ids: number[];
  n_results: number;
  latency_ms: number;
  created_at: string;
}

export interface AdminStats {
  users: number;
  searches: number;
  feedback: number;
  by_method: {
    method: string;
    searches: number;
    avg_latency_ms: number;
    feedback: number;
    relevant_rate: number | null;
  }[];
}

export type HistoryStatus = "recorded" | "anonymous" | "degraded";

export interface SearchResponse {
  products: Product[];
  searchId: number | null;
  latencyMs: number | null;
  history: HistoryStatus | null; // "degraded" : service utilisateurs indisponible
  instance: string | null; // instance du service de recherche qui a répondu
}

// ---------- jeton de connexion ----------
const TOKEN_KEY = "vitrine_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* stockage indisponible : la session reste en mémoire */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function errorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
    return `${field ? field + " : " : ""}${first.msg ?? "donnée invalide"}`;
  }
  return `Erreur ${status}`;
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Impossible de joindre l'API. Est-elle lancée ?");
  }
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* corps vide */
    }
    if (res.status === 401 && token) setToken(null); // jeton expiré
    if (res.status === 429) throw new ApiError(429, "Trop de requêtes : patientez quelques secondes.");
    throw new ApiError(res.status, errorMessage(detail, res.status));
  }
  return res;
}

async function json<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await request(path, init);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

function jsonBody(body: unknown): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

function cleanFilters(f: Filters): Filters {
  const out: Filters = {};
  (Object.keys(f) as (keyof Filters)[]).forEach((k) => {
    const v = f[k];
    if (v !== undefined && v !== null && v !== "" && !(typeof v === "number" && Number.isNaN(v))) {
      (out as Record<string, unknown>)[k] = v;
    }
  });
  return out;
}

async function searchResponse(res: Response): Promise<SearchResponse> {
  const id = res.headers.get("X-Search-Id");
  const ms = res.headers.get("X-Search-Time-Ms");
  return {
    products: (await res.json()) as Product[],
    searchId: id ? Number(id) : null,
    latencyMs: ms ? Number(ms) : null,
    history: res.headers.get("X-History") as HistoryStatus | null,
    instance: res.headers.get("X-Instance"),
  };
}

export const imageUrl = (p: Product | number): string =>
  typeof p === "number" ? `${API_BASE}/products/${p}/image` : `${API_BASE}${p.image_url}`;

export const api = {
  facets: () => json<Facets>("/facets"),

  searchText: async (query: string, method: Method, filters: Filters, limit = 24) =>
    searchResponse(
      await request("/search/text", jsonBody({ query, method, filters: cleanFilters(filters), limit })),
    ),

  searchImage: async (file: File, filters: Filters, limit = 24) => {
    const form = new FormData();
    form.append("image", file);
    form.append("limit", String(limit));
    Object.entries(cleanFilters(filters)).forEach(([k, v]) => form.append(k, String(v)));
    return searchResponse(await request("/search/image", { method: "POST", body: form }));
  },

  product: (id: number) => json<Product>(`/products/${id}`),
  similar: (id: number, limit = 8) => json<Product[]>(`/products/${id}/similar?limit=${limit}`),

  register: (email: string, password: string, full_name: string) =>
    json<{ access_token: string; user: User }>("/auth/register", jsonBody({ email, password, full_name })),
  login: (email: string, password: string) =>
    json<{ access_token: string; user: User }>("/auth/login", jsonBody({ email, password })),
  me: () => json<User>("/auth/me"),

  history: (limit = 50) => json<SearchLog[]>(`/me/history?limit=${limit}`),
  clearHistory: () => json<void>("/me/history", { method: "DELETE" }),
  feedback: (product_id: number, relevant: boolean, search_id: number | null) =>
    json("/feedback", jsonBody({ product_id, relevant, search_id })),

  adminStats: () => json<AdminStats>("/admin/stats"),
};
