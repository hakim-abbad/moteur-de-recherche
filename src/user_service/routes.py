"""Routes du service utilisateurs.

Routes publiques (exposées par la passerelle Traefik) :
  POST   /auth/register     inscription
  POST   /auth/login        connexion (JSON) -> jeton JWT, utilisée par React
  POST   /auth/token        connexion (formulaire OAuth2), utilisée par /docs
  GET    /auth/me           profil de l'utilisateur connecté
  GET    /me/history        mes recherches (les miennes seulement)
  DELETE /me/history        effacer mon historique
  POST   /feedback          « ce produit est pertinent / pas pertinent »
  GET    /admin/stats       statistiques globales (administrateur)
Route interne (appelée par le service de recherche, jamais exposée) :
  POST   /internal/searches enregistre une recherche dans l'historique de l'utilisateur
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Feedback, SearchLog, User, get_db
from .metrics import FEEDBACK, LOGINS, REGISTRATIONS, SEARCHES_RECORDED
from .security import (ADMIN_EMAIL, create_access_token, get_current_user, hash_password,
                       require_admin, require_internal_key, verify_password)

router = APIRouter()
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# ---------- schémas ----------
class RegisterIn(BaseModel):
    email: str = Field(..., max_length=254, pattern=EMAIL_PATTERN, examples=["achraf@emsi.ma"])
    password: str = Field(..., min_length=8, max_length=72)  # 72 : limite de bcrypt
    full_name: str = Field("", max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SearchLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    query: str
    method: str
    filters: dict
    result_ids: list[int]
    n_results: int
    latency_ms: float
    created_at: datetime


class FeedbackIn(BaseModel):
    product_id: int
    relevant: bool
    search_id: Optional[int] = Field(None, description="Recherche concernée (en-tête X-Search-Id)")


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    relevant: bool
    search_id: Optional[int]


class SearchRecordIn(BaseModel):
    """Envoyé par le service de recherche après chaque recherche d'un utilisateur connecté."""
    kind: Literal["text", "image"]
    query: str = Field(..., max_length=500)
    method: str = Field(..., max_length=20)
    filters: dict = Field(default_factory=dict)
    result_ids: list[int] = Field(default_factory=list)
    latency_ms: float = Field(0.0, ge=0)


class SearchRecordOut(BaseModel):
    search_id: int


class MethodStats(BaseModel):
    method: str
    searches: int
    avg_latency_ms: float
    feedback: int
    relevant_rate: Optional[float]


class AdminStats(BaseModel):
    users: int
    searches: int
    feedback: int
    by_method: list[MethodStats]


# ---------- authentification ----------
def _token_response(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user), user=UserOut.model_validate(user))


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        LOGINS.labels("failure").inc()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email ou mot de passe incorrect")
    LOGINS.labels("success").inc()
    return user


@router.post("/auth/register", response_model=TokenOut, status_code=201, tags=["comptes"])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    role = "admin" if ADMIN_EMAIL and body.email == ADMIN_EMAIL else "user"
    user = User(email=body.email, full_name=body.full_name.strip(),
                password_hash=hash_password(body.password), role=role)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")
    REGISTRATIONS.inc()
    return _token_response(user)


@router.post("/auth/login", response_model=TokenOut, tags=["comptes"])
def login(body: LoginIn, db: Session = Depends(get_db)):
    return _token_response(_authenticate(db, body.email, body.password))


@router.post("/auth/token", response_model=TokenOut, tags=["comptes"],
             summary="Connexion (formulaire OAuth2, pour le bouton Authorize de /docs)")
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return _token_response(_authenticate(db, form.username, form.password))


@router.get("/auth/me", response_model=UserOut, tags=["comptes"])
def me(user: User = Depends(get_current_user)):
    return user


# ---------- historique ----------
@router.get("/me/history", response_model=list[SearchLogOut], tags=["historique"])
def my_history(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SearchLog).where(SearchLog.user_id == user.id)
                      .order_by(SearchLog.created_at.desc(), SearchLog.id.desc())
                      .offset(offset).limit(limit))
    return list(rows)


@router.delete("/me/history", status_code=204, tags=["historique"])
def clear_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for row in db.scalars(select(SearchLog).where(SearchLog.user_id == user.id)):
        db.delete(row)
    db.commit()
    return Response(status_code=204)


@router.post("/internal/searches", response_model=SearchRecordOut, status_code=201,
             tags=["interne"], dependencies=[Depends(require_internal_key)])
def record_search(body: SearchRecordIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Le jeton JWT de l'utilisateur est transmis tel quel par le service de recherche :
    c'est ce service-ci qui le vérifie (lui seul connaît les comptes)."""
    row = SearchLog(user_id=user.id, kind=body.kind, query=body.query, method=body.method,
                    filters=body.filters, result_ids=body.result_ids,
                    n_results=len(body.result_ids), latency_ms=round(body.latency_ms, 1))
    db.add(row)
    db.commit()
    SEARCHES_RECORDED.labels(body.kind).inc()
    return SearchRecordOut(search_id=row.id)


# ---------- retours de pertinence ----------
@router.post("/feedback", response_model=FeedbackOut, tags=["retours"])
def give_feedback(body: FeedbackIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    if body.search_id is not None:
        search = db.get(SearchLog, body.search_id)
        if search is None or search.user_id != user.id:  # autorisation : ses recherches seulement
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Recherche introuvable")
    existing = db.scalar(select(Feedback).where(
        Feedback.user_id == user.id, Feedback.product_id == body.product_id,
        Feedback.search_id.is_(None) if body.search_id is None
        else Feedback.search_id == body.search_id))
    if existing:  # un nouveau clic remplace l'avis précédent
        existing.relevant = body.relevant
        fb = existing
    else:
        fb = Feedback(user_id=user.id, search_id=body.search_id,
                      product_id=body.product_id, relevant=body.relevant)
        db.add(fb)
    db.commit()
    FEEDBACK.labels(str(body.relevant).lower()).inc()
    return fb


# ---------- administration ----------
@router.get("/admin/stats", response_model=AdminStats, tags=["administration"])
def admin_stats(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    searches = db.execute(select(SearchLog.method, func.count(SearchLog.id),
                                 func.avg(SearchLog.latency_ms))
                          .group_by(SearchLog.method)).all()
    feedback = db.execute(select(SearchLog.method, func.count(Feedback.id),
                                 func.avg(cast(Feedback.relevant, Integer)))
                          .join(SearchLog, Feedback.search_id == SearchLog.id)
                          .group_by(SearchLog.method)).all()
    fb_by_method = {m: (n, rate) for m, n, rate in feedback}
    by_method = [MethodStats(method=m, searches=n, avg_latency_ms=round(float(lat or 0), 1),
                             feedback=fb_by_method.get(m, (0, None))[0],
                             relevant_rate=(None if fb_by_method.get(m, (0, None))[1] is None
                                            else round(float(fb_by_method[m][1]), 3)))
                 for m, n, lat in searches]
    return AdminStats(users=db.scalar(select(func.count(User.id))),
                      searches=db.scalar(select(func.count(SearchLog.id))),
                      feedback=db.scalar(select(func.count(Feedback.id))),
                      by_method=by_method)
