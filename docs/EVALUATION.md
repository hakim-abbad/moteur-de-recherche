# Résultats de l'évaluation

Généré le 30/12/2026 22:20 — 44412 produits, 200 requêtes texte, 50 requêtes image.

Pertinence : 2 = même type, même couleur, genre compatible ; 1 = même type, autre couleur.
P@10, nDCG@10, MRR et Hit@10 sur les 10 premiers résultats ; temps par requête sur CPU.

## Résumé

| type | lang | method | p@10 | ndcg@10 | mrr | hit@10 | latency_p50_ms | latency_p95_ms | n_queries |
|---|---|---|---|---|---|---|---|---|---|
| image | image | image | 0.268 | 0.464 | 0.517 | 0.860 | 146.436 | 167.356 | 50 |
| text | en | bm25 | 0.552 | 0.577 | 0.634 | 0.840 | 25.329 | 46.648 | 100 |
| text | en | hybrid | 0.619 | 0.693 | 0.880 | 0.980 | 228.560 | 245.675 | 100 |
| text | en | hybrid_bm25=0 | 0.473 | 0.541 | 0.705 | 0.930 | 230.084 | 251.944 | 100 |
| text | en | hybrid_bm25=0.3 | 0.619 | 0.693 | 0.880 | 0.980 | 230.555 | 250.939 | 100 |
| text | en | hybrid_bm25=0.5 | 0.656 | 0.732 | 0.911 | 0.990 | 230.708 | 251.288 | 100 |
| text | en | hybrid_bm25=1 | 0.681 | 0.752 | 0.932 | 1.000 | 231.779 | 255.567 | 100 |
| text | en | vector | 0.473 | 0.541 | 0.705 | 0.930 | 194.914 | 211.527 | 100 |
| text | fr | bm25 | 0.015 | 0.024 | 0.041 | 0.050 | 29.558 | 46.699 | 100 |
| text | fr | hybrid | 0.268 | 0.325 | 0.468 | 0.670 | 231.648 | 258.157 | 100 |
| text | fr | hybrid_bm25=0 | 0.266 | 0.325 | 0.467 | 0.670 | 231.835 | 252.144 | 100 |
| text | fr | hybrid_bm25=0.3 | 0.268 | 0.325 | 0.468 | 0.670 | 231.567 | 250.214 | 100 |
| text | fr | hybrid_bm25=0.5 | 0.267 | 0.323 | 0.468 | 0.680 | 230.750 | 250.033 | 100 |
| text | fr | hybrid_bm25=1 | 0.176 | 0.224 | 0.443 | 0.630 | 230.604 | 251.889 | 100 |
| text | fr | vector | 0.266 | 0.325 | 0.467 | 0.670 | 195.000 | 211.436 | 100 |

## Requêtes les moins bien servies

### bm25

| query_id | query | ndcg@10 | mrr | top5 |
|---|---|---|---|---|
| t000_fr | montre orange pour femme | 0.000 | 0.000 | Hugo Boss Women Femme Deo [0] ; Puma Women Femme Fatale T-shirt [0] ; Streetwear Fiery Femme Nail Polish # 18 [0] ; Puma Women Femme White Sports Shoes [0] ; Boss Women Femme Perfume [0] |
| t001_fr | short marron pour homme | 0.000 | 0.000 | Rasasi Men Pour Homme Perfume [0] ; Versace Men Pour Homme Perfume [0] ; Paco Rabanne Men Pour Homme Perfume [0] ; Bulgari Men Aqua Pour Homme Perfume [0] ; Salvatore Ferragamo Men Incanto Pour Homme Perfume [0] |
| t002_fr | cravate jaune pour homme | 0.000 | 0.000 | Rasasi Men Pour Homme Perfume [0] ; Versace Men Pour Homme Perfume [0] ; Paco Rabanne Men Pour Homme Perfume [0] ; Bulgari Men Aqua Pour Homme Perfume [0] ; Dolce & Gabbana Men Pour Homme Perfume [0] |
| t003_fr | sandales noires pour homme | 0.000 | 0.000 | Rasasi Men Pour Homme Perfume [0] ; Versace Men Pour Homme Perfume [0] ; Paco Rabanne Men Pour Homme Perfume [0] ; Bulgari Men Aqua Pour Homme Perfume [0] ; Dolce & Gabbana Men Pour Homme Perfume [0] |
| t004_fr | chaussures décontractées grises pour femme | 0.000 | 0.000 | Hugo Boss Women Femme Deo [0] ; Puma Women Femme Fatale T-shirt [0] ; Streetwear Fiery Femme Nail Polish # 18 [0] ; Puma Women Femme White Sports Shoes [0] ; Boss Women Femme Perfume [0] |
| t005_fr | lunettes de soleil grises | 0.000 | 0.000 | Puma Women Soleil White Sneakers [0] ; Puma Women Soleil Black Shoe [0] ; Puma Women Soleil Cat White Shoes [0] ; Puma Women Soleil Cat Black Shoes [0] ; Puma Women Soleil Cat Black Casual Shoes [0] |
| t006_fr | portefeuille marron | 0.000 | 0.000 | Murcia Women  Marron Handbag [0] ; Adrika Marron Teracotta Jewellery Set [0] |
| t007_fr | chaussettes noires pour femme | 0.000 | 0.000 | Hugo Boss Women Femme Deo [0] ; Puma Women Femme Fatale T-shirt [0] ; Streetwear Fiery Femme Nail Polish # 18 [0] ; Puma Women Femme White Sports Shoes [0] ; Boss Women Femme Perfume [0] |
| t008_fr | montre noire | 0.000 | 0.000 | Quechua Arpenaz 300 Noire [0] |
| t009_fr | tongs jaunes pour homme | 0.000 | 0.000 | Rasasi Men Pour Homme Perfume [0] ; Versace Men Pour Homme Perfume [0] ; Paco Rabanne Men Pour Homme Perfume [0] ; Bulgari Men Aqua Pour Homme Perfume [0] ; Dolce & Gabbana Men Pour Homme Perfume [0] |

### hybrid

| query_id | query | ndcg@10 | mrr | top5 |
|---|---|---|---|---|
| t001_fr | short marron pour homme | 0.000 | 0.000 | United Colors of Benetton Women Solid Brown Stockings [0] ; Fabindia Men Beige Churidar [0] ; Ant Kids Girl's Tiger Print Kidswear [0] ; Rasasi Men Numero Uno Deo [0] ; Chromozome Men Brown Trunks [0] |
| t009_fr | tongs jaunes pour homme | 0.000 | 0.000 | Baggit Women Yellow Wallet [0] ; DUSG Women Uttarkashi Organic Endive Capri [0] ; Fabindia Men Yellow Mangalgiri Kurta [0] ; W Women Solid Yellow Kurtas [0] ; Madagascar 3 Infant Boys Yellow Booties [0] |
| t010_fr | short noir pour homme | 0.000 | 0.000 | United Colors of Benetton Women Solid Dark Brown Tights [0] ; Fabindia Men Beige Churidar [0] ; Gini and Jony Kids Girls Solid Black Skirts [0] ; Fabindia Men Beige Kurta [0] ; Gini and Jony Kids Girls Solid Black Skirts [0] |
| t017_fr | tongs dorées pour femme | 0.000 | 0.000 | Rreverie Pink Earrings [0] ; Baggit Women Slap Chamak Gold Clutch [0] ; Rreverie Gold Plated Earrings [0] ; Baggit Women Brown Chakde Lips Mobile Pouch [0] ; Lotus Herbals Pure Colours Crimson Red Lipstick 610 [0] |
| t019_fr | sac à dos vert olive | 0.000 | 0.000 | Baggit Women Olive Handbag [0] ; Baggit Women Olive Bag [0] ; OTLS Green Tote Bag [0] ; Be For Bag Women Combo pack Tote Bags [0] ; Baggit Women Olive Handbag [0] |
| t028_fr | sweat-shirt gris pour homme | 0.000 | 0.000 | Nike Men Solid Grey Tshirts [0] ; Nike Men Grey Tailwind T-shirt [0] ; Lee Men Check Grey Shirts [0] ; Nike Men's Swoosh Grey T-shirt [0] ; Lee Men Check Grey Shirts [0] |
| t030_fr | talons marron pour femme | 0.000 | 0.000 | United Colors of Benetton Women Solid Brown Stockings [0] ; Fabindia Men Beige Churidar [0] ; Femella Women Yellow T-shirt [0] ; Fabindia Men Beige Kurta [0] ; Bwitch Women Cream Briefs [0] |
| t031_fr | chaussures décontractées beiges pour femme | 0.000 | 0.000 | Rocia Women Silver Heels [0] ; Tiptopp Women Beige Sandals [0] ; Catwalk Women Gold Heels [0] ; Inc 5 Women Casual White Flats [0] ; Cobblerz Women Beige & Pink Peep Toes [0] |
| t033_fr | legging noir pour femme | 0.000 | 0.000 | Scullers For Her Women Layered Black Tunics [0] ; Femella Women Black Tiered Dress [0] ; Latin Quarters Women Black Dress [0] ; Femella Women Black Stockings [0] ; AND Women Solid Black Dresses [0] |
| t035_fr | talons gris pour femme | 0.000 | 0.000 | Reid & Taylor Men Printed Lavender Tie [0] ; W Women Solid Grey Kurtas [0] ; Carlton London Women Classy Silver Sandals [0] ; W Women Solid Grey Kurtas [0] ; United Colors of Benetton Women Solid Grey Stole [0] |
