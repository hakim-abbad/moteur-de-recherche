import { FormEvent, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, ApiError, Facets, Filters, HistoryStatus, Method, Product } from "../api";
import { useAuth } from "../auth";
import FiltersPanel from "../components/FiltersPanel";
import ImagePicker from "../components/ImagePicker";
import ProductCard from "../components/ProductCard";

type Mode = "text" | "image";

const METHODS: { value: Method; label: string; hint: string }[] = [
  { value: "hybrid", label: "Hybride", hint: "Vecteurs CLIP + mots-clés" },
  { value: "vector", label: "Vectoriel", hint: "Sens de la phrase (CLIP)" },
  { value: "bm25", label: "Mots-clés", hint: "BM25, référence" },
];

const EXAMPLES = ["robe bleue pour femme", "chaussures de sport noires", "montre dorée", "black leather wallet"];

export default function SearchPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [mode, setMode] = useState<Mode>("text");
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [method, setMethod] = useState<Method>((params.get("method") as Method) || "hybrid");
  const [file, setFile] = useState<File | null>(null);
  const [filters, setFilters] = useState<Filters>({});
  const [facets, setFacets] = useState<Facets | null>(null);
  const [results, setResults] = useState<Product[] | null>(null);
  const [searchId, setSearchId] = useState<number | null>(null);
  const [latency, setLatency] = useState<number | null>(null);
  const [history, setHistory] = useState<HistoryStatus | null>(null);
  const [instance, setInstance] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.facets().then(setFacets).catch(() => setFacets(null));
  }, []);

  const run = useCallback(
    async (m: Mode, q: string, meth: Method, f: File | null, flt: Filters) => {
      if (m === "text" && !q.trim()) return;
      if (m === "image" && !f) return;
      setLoading(true);
      setError(null);
      try {
        const res = m === "text" ? await api.searchText(q.trim(), meth, flt) : await api.searchImage(f!, flt);
        setResults(res.products);
        setSearchId(res.searchId);
        setLatency(res.latencyMs);
        setHistory(res.history);
        setInstance(res.instance);
        if (m === "text") setParams({ q: q.trim(), method: meth }, { replace: true });
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Erreur inattendue");
        setResults(null);
      } finally {
        setLoading(false);
      }
    },
    [setParams],
  );

  // Recherche initiale depuis l'URL (lien de l'historique)
  useEffect(() => {
    const q = params.get("q");
    if (q) run("text", q, (params.get("method") as Method) || "hybrid", null, {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Relancer quand les filtres ou la méthode changent, s'il y a déjà des résultats
  useEffect(() => {
    if (results !== null) run(mode, query, method, file, filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, method]);

  // Lancer dès qu'une photo est choisie
  useEffect(() => {
    if (mode === "image" && file) run("image", "", method, file, filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [file]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(mode, query, method, file, filters);
  };

  const switchMode = (m: Mode) => {
    setMode(m);
    setResults(null);
    setSearchId(null);
    setError(null);
  };

  return (
    <div className="search-page">
      <section className="hero">
        <h1>Trouvez un produit avec vos mots, ou avec une photo.</h1>
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={mode === "text"} className="tab" onClick={() => switchMode("text")}>
            Par description
          </button>
          <button role="tab" aria-selected={mode === "image"} className="tab" onClick={() => switchMode("image")}>
            Par photo
          </button>
        </div>

        {mode === "text" ? (
          <form className="searchbar" onSubmit={submit}>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="ex. robe bleue d'été pour femme"
              aria-label="Description du produit"
              maxLength={300}
              autoFocus
            />
            <button type="submit" className="button-primary" disabled={loading || !query.trim()}>
              {loading ? "Recherche…" : "Rechercher"}
            </button>
          </form>
        ) : (
          <ImagePicker file={file} onChange={setFile} />
        )}

        {mode === "text" && (
          <div className="hero-foot">
            <div className="segmented" role="radiogroup" aria-label="Méthode de recherche">
              {METHODS.map((m) => (
                <button
                  key={m.value}
                  type="button"
                  role="radio"
                  aria-checked={method === m.value}
                  title={m.hint}
                  className={method === m.value ? "seg seg-on" : "seg"}
                  onClick={() => setMethod(m.value)}
                >
                  {m.label}
                </button>
              ))}
            </div>
            {results === null && (
              <p className="examples">
                Essayez :{" "}
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    className="link-button"
                    onClick={() => {
                      setQuery(ex);
                      run("text", ex, method, null, filters);
                    }}
                  >
                    {ex}
                  </button>
                ))}
              </p>
            )}
          </div>
        )}
      </section>

      <div className="layout">
        <FiltersPanel facets={facets} value={filters} onChange={setFilters} />

        <section className="results" aria-live="polite">
          {error && <p className="alert">{error}</p>}
          {results !== null && !error && (
            <div className="results-head">
              <p>
                <strong>{results.length}</strong> résultat{results.length > 1 ? "s" : ""}
                {latency !== null && <span className="muted"> · {Math.round(latency)} ms</span>}
                {instance && <span className="muted"> · instance {instance.slice(0, 12)}</span>}
              </p>
              {!user && <p className="muted">Connectez-vous pour noter les résultats et garder l'historique.</p>}
            </div>
          )}
          {history === "degraded" && user && (
            <p className="notice">
              Service utilisateurs momentanément indisponible : la recherche fonctionne, mais elle n'est pas
              enregistrée dans votre historique et les retours sont désactivés.
            </p>
          )}
          {results !== null && results.length === 0 && !error && (
            <p className="empty">Aucun produit ne correspond. Essayez d'élargir les filtres.</p>
          )}
          <div className="grid">
            {results?.map((p, i) => (
              <ProductCard key={p.id} product={p} rank={i + 1} searchId={user && history === "recorded" ? searchId : null} />
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
