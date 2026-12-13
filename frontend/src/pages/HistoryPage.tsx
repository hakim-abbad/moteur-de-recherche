import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError, SearchLog } from "../api";

const METHOD_FR: Record<string, string> = {
  hybrid: "Hybride",
  vector: "Vectoriel",
  bm25: "Mots-clés",
  image: "Photo",
};

export default function HistoryPage() {
  const [rows, setRows] = useState<SearchLog[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .history()
      .then(setRows)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Erreur inattendue"));
  }, []);

  const clear = async () => {
    if (!window.confirm("Effacer tout votre historique ?")) return;
    await api.clearHistory();
    setRows([]);
  };

  if (error) return <p className="alert">{error}</p>;
  if (rows === null) return <p className="muted">Chargement…</p>;

  return (
    <div className="page">
      <div className="page-head">
        <h1>Mes recherches</h1>
        {rows.length > 0 && (
          <button type="button" className="link-button" onClick={clear}>
            Effacer l'historique
          </button>
        )}
      </div>
      {rows.length === 0 ? (
        <p className="empty">
          Aucune recherche pour l'instant. <Link to="/">Lancer une recherche</Link>
        </p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Recherche</th>
              <th>Méthode</th>
              <th>Filtres</th>
              <th className="num">Résultats</th>
              <th className="num">Temps</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.created_at).toLocaleString("fr-MA")}</td>
                <td>
                  {r.kind === "text" ? (
                    <Link to={`/?q=${encodeURIComponent(r.query)}&method=${r.method}`}>{r.query}</Link>
                  ) : (
                    <span>Photo : {r.query}</span>
                  )}
                </td>
                <td>{METHOD_FR[r.method] ?? r.method}</td>
                <td className="muted">
                  {Object.entries(r.filters)
                    .map(([k, v]) => `${k}=${v}`)
                    .join(", ") || "—"}
                </td>
                <td className="num">{r.n_results}</td>
                <td className="num">{Math.round(r.latency_ms)} ms</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
