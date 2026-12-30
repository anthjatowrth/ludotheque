"""Reporte les infos BGG dans data/jeux.json : id BGG, image de boîte et miniature.
Les chiffres (joueurs, durée, âge, poids) ne sont pas écrasés : ils sont listés pour relecture."""
import json
jeux = json.load(open("data/jeux.json", encoding="utf-8"))
bgg = json.load(open("data/bgg.json", encoding="utf-8"))
ecarts = []
for g in jeux:
    b = bgg.get(g["id"])
    if not b:
        continue
    g["bgg_id"] = b["bgg_id"]
    if not (g.get("img_boite") or "").startswith("img/"):  # une boîte fournie à la main reste prioritaire
        g["img_boite"] = b.get("image_fr") or b["image"] or g.get("img_boite") or ""
        g["img_mini"] = b.get("miniature_fr") or b["miniature"] or ""
    e = {}
    for k in ("joueurs", "duree"):
        if all(b[k]) and b[k] != g.get(k): e[k] = (g.get(k), b[k])
    if b["age"] and b["age"] != g.get("age"): e["age"] = (g.get("age"), b["age"])
    if b["poids"] and g.get("poids") and abs(b["poids"] - g["poids"]) >= 0.5: e["poids"] = (g["poids"], b["poids"])
    if e: ecarts.append((g["titre"], e))
json.dump(jeux, open("data/jeux.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(ecarts, open("/tmp/ecarts.json", "w"), ensure_ascii=False)
print(sum(1 for g in jeux if g.get("img_boite")), "images;", len(ecarts), "jeux avec écarts")
