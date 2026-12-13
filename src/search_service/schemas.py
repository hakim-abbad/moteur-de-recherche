"""Schémas Pydantic de l'API : ce sont eux qui fixent le contrat avec le frontend React."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from search_engine.search import Filters


class FiltersIn(BaseModel):
    """Filtres de recherche, tous optionnels."""
    category: Optional[str] = Field(None, examples=["Apparel"],
                                    description="Catégorie principale (Apparel, Footwear, …)")
    article_type: Optional[str] = Field(None, examples=["Tshirts"])
    gender: Optional[str] = Field(None, examples=["Women"])
    colour: Optional[str] = Field(None, examples=["Blue"])
    price_min: Optional[float] = Field(None, ge=0)
    price_max: Optional[float] = Field(None, ge=0)

    @model_validator(mode="after")
    def check_price_range(self):
        if self.price_min is not None and self.price_max is not None \
                and self.price_min > self.price_max:
            raise ValueError("price_min doit être inférieur ou égal à price_max")
        return self

    def to_engine(self) -> Filters:
        return Filters(master_category=self.category or None,
                       article_type=self.article_type or None,
                       gender=self.gender or None, colour=self.colour or None,
                       price_min=self.price_min, price_max=self.price_max)


class TextSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=300, examples=["robe bleue pour femme"])
    method: Literal["hybrid", "vector", "bm25"] = "hybrid"
    filters: FiltersIn = Field(default_factory=FiltersIn)
    limit: int = Field(20, ge=1, le=100)


class Product(BaseModel):
    id: int
    name: str
    article_type: str
    colour: str
    gender: str
    category: str
    price_mad: float
    image_url: str
    score: Optional[float] = Field(None, description="Score de pertinence (absent sur la fiche)")


class Facets(BaseModel):
    """Valeurs possibles des filtres, pour remplir les listes déroulantes du frontend."""
    categories: list[str]
    article_types: list[str]
    genders: list[str]
    colours: list[str]
    price_min: float
    price_max: float


class Health(BaseModel):
    status: Literal["ok"]
    service: str = "search-service"
    instance: str
    products: int
    user_service_breaker: Literal["closed", "open", "half-open"]
