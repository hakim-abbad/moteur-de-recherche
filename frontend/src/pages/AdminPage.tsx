import { useEffect, useState } from "react";
import { AdminStats, api, ApiError } from "../api";

export default function AdminPage() {
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .adminStats()
      .then(setStats)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Erreur inattendue"));
  }, []);

  if (error) return <p className="alert">{error}</p>;
  if (!stats) return <p className="muted">Chargement…</p>;

  return (
    <div className="page">
      <h1>Tableau de bord</h1>
      <div className="kpis">
        <div className="kpi">
          <span>Utilisateurs</span>
          <strong>{stats.users}</strong>
        </div>
        <div className="kpi">
          <span>Recherches</span>
          <strong>{stats.searches}</strong>
        </div>
        <div className="kpi">
          <span>Retours</span>
          <strong>{stats.feedback}</strong>
        </div>
      </div>
      <h2>Par méthode</h2>
      <table className="table">
        <thead>
          <tr>
            <th>Méthode</th>
            <th className="num">Recherches</th>
            <th className="num">Temps moyen</th>
            <th className="num">Retours</th>
            <th className="num">Jugés pertinents</th>
          </tr>
        </thead>
        <tbody>
          {stats.by_method.map((m) => (
            <tr key={m.method}>
              <td>{m.method}</td>
              <td className="num">{m.searches}</td>
              <td className="num">{m.avg_latency_ms} ms</td>
              <td className="num">{m.feedback}</td>
              <td className="num">{m.relevant_rate === null ? "—" : `${Math.round(m.relevant_rate * 100)} %`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
