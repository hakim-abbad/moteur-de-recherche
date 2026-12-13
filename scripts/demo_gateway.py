"""Démonstration de la passerelle Traefik (stack Docker lancée).

Envoie des requêtes simultanées à /api/facets (route du service de recherche) et affiche :
  - la répartition entre les instances (en-tête X-Instance) : équilibrage de charge ;
  - les réponses 429 : limitation de débit de la passerelle.

Usage : python scripts/demo_gateway.py [--n 80] [--url http://localhost:8080]
"""
import argparse
import asyncio
from collections import Counter

import httpx


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=80, help="Nombre de requêtes simultanées")
    parser.add_argument("--url", default="http://localhost:8080")
    args = parser.parse_args()

    async with httpx.AsyncClient(base_url=args.url, timeout=30) as client:
        responses = await asyncio.gather(*[client.get("/api/facets") for _ in range(args.n)])

    codes = Counter(r.status_code for r in responses)
    instances = Counter(r.headers.get("X-Instance", "?") for r in responses if r.status_code == 200)
    print(f"{args.n} requêtes simultanées")
    print("Codes HTTP :", dict(codes), "(429 = limitation de débit de Traefik)")
    print("Réponses par instance :")
    for name, n in instances.most_common():
        print(f"  {name} : {n}")


if __name__ == "__main__":
    asyncio.run(main())
