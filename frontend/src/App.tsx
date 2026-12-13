import { ReactNode } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import AdminPage from "./pages/AdminPage";
import AuthPage from "./pages/AuthPage";
import HistoryPage from "./pages/HistoryPage";
import ProductPage from "./pages/ProductPage";
import SearchPage from "./pages/SearchPage";

// Autorisation côté interface ; l'API vérifie de toute façon chaque jeton et chaque rôle.
function Protected({ children, admin = false }: { children: ReactNode; admin?: boolean }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <p className="muted">Chargement…</p>;
  if (!user) return <Navigate to="/connexion" replace state={{ from: location.pathname }} />;
  if (admin && user.role !== "admin") return <p className="alert">Page réservée aux administrateurs.</p>;
  return <>{children}</>;
}

export default function App() {
  const { user, logout } = useAuth();
  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-mark" aria-hidden>
            ◎
          </span>
          Vitrine
        </Link>
        <nav>
          <NavLink to="/" end>
            Recherche
          </NavLink>
          {user && <NavLink to="/historique">Historique</NavLink>}
          {user?.role === "admin" && <NavLink to="/admin">Tableau de bord</NavLink>}
        </nav>
        <div className="account">
          {user ? (
            <>
              <span className="muted">{user.full_name || user.email}</span>
              <button type="button" className="link-button" onClick={logout}>
                Déconnexion
              </button>
            </>
          ) : (
            <>
              <NavLink to="/connexion">Connexion</NavLink>
              <Link to="/inscription" className="button-small">
                Créer un compte
              </Link>
            </>
          )}
        </div>
      </header>
      <main className="container">
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/produit/:id" element={<ProductPage />} />
          <Route path="/connexion" element={<AuthPage mode="login" />} />
          <Route path="/inscription" element={<AuthPage mode="register" />} />
          <Route
            path="/historique"
            element={
              <Protected>
                <HistoryPage />
              </Protected>
            }
          />
          <Route
            path="/admin"
            element={
              <Protected admin>
                <AdminPage />
              </Protected>
            }
          />
          <Route path="*" element={<p className="empty">Page introuvable.</p>} />
        </Routes>
      </main>
      <footer className="footer muted small">
        Projet EMSI — Développement et déploiement d'applications intelligentes · Recherche multimodale (CLIP + Qdrant)
      </footer>
    </>
  );
}
