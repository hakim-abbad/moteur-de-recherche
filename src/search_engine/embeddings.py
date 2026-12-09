"""Encodeurs CLIP : images et textes projetés dans le même espace vectoriel.

- Images : clip-ViT-B-32
- Textes : clip-ViT-B-32-multilingual-v1 (aligné sur CLIP, comprend le français)
Les vecteurs sont normalisés : produit scalaire = similarité cosinus.
"""
from __future__ import annotations

from functools import cached_property
from typing import Iterable, Sequence

import numpy as np
from PIL import Image

from .config import settings


class MultimodalEncoder:
    def __init__(self, image_model: str = settings.image_model,
                 text_model: str = settings.text_model, device: str | None = None):
        self.image_model_name = image_model
        self.text_model_name = text_model
        self.device = device

    @cached_property
    def _image_model(self):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(self.image_model_name, device=self.device)

    @cached_property
    def _text_model(self):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(self.text_model_name, device=self.device)

    def encode_texts(self, texts: Sequence[str], batch_size: int = 64) -> np.ndarray:
        return self._text_model.encode(
            list(texts), batch_size=batch_size, normalize_embeddings=True,
            convert_to_numpy=True, show_progress_bar=len(texts) > batch_size,
        )

    def encode_images(self, paths_or_images: Iterable, batch_size: int = 32) -> np.ndarray:
        items = list(paths_or_images)
        vectors = []
        for start in range(0, len(items), batch_size):
            batch = [self._to_image(x) for x in items[start:start + batch_size]]
            vectors.append(self._image_model.encode(
                batch, batch_size=batch_size, normalize_embeddings=True,
                convert_to_numpy=True, show_progress_bar=False,
            ))
        return np.vstack(vectors) if vectors else np.empty((0, settings.vector_size))

    @staticmethod
    def _to_image(x) -> Image.Image:
        if isinstance(x, Image.Image):
            return x.convert("RGB")
        with Image.open(x) as img:
            return img.convert("RGB")
