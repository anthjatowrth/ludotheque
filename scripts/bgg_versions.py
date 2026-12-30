"""Outil de vérification : liste les éditions françaises de quelques jeux BGG et fait une planche de leurs boîtes.

Entrée : pilote/versions_req.json -> {"cle": 12345 | "recherche"}
Sortie : pilote/versions.json et pilote/versions_<cle>.jpg (boîtes numérotées par id de version).
"""
import io, json, urllib.request
from PIL import Image, ImageDraw
from bgg_sync import get, search

req = json.load(open("pilote/versions_req.json", encoding="utf-8"))
out = {}
for cle, q in req.items():
    ids = []
    for x in (q if isinstance(q, list) else [q]):
        ids += [str(x)] if isinstance(x, int) else (search(x, True) or search(x, False))[:6]
    ids = list(dict.fromkeys(ids))[:12]
    root = get("thing", id=",".join(ids), versions=1)
    res = []
    for it in root.findall("item"):
        nom = next((n.get("value") for n in it.findall("name") if n.get("type") == "primary"), "")
        for v in it.findall("versions/item"):
            langs = [l.get("value") for l in v.findall("link") if l.get("type") == "language"]
            if "French" not in langs:
                continue
            vn = v.find("name")
            yp = v.find("yearpublished")
            res.append({"jeu": nom, "bgg_id": int(it.get("id")), "version_id": int(v.get("id")),
                        "nom": vn.get("value") if vn is not None else "", "annee": yp.get("value") if yp is not None else "",
                        "editeurs": [l.get("value") for l in v.findall("link") if l.get("type") == "boardgamepublisher"],
                        "langues": langs, "image": (v.findtext("image") or "").strip(),
                        "miniature": (v.findtext("thumbnail") or "").strip()})
    out[cle] = res
    tiles = []
    for r in res:
        if not r["miniature"]:
            continue
        try:
            data = urllib.request.urlopen(urllib.request.Request(r["miniature"], headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception:
            continue
        im.thumbnail((220, 220))
        t = Image.new("RGB", (240, 270), "white")
        t.paste(im, ((240 - im.width) // 2, 5))
        d = ImageDraw.Draw(t)
        d.text((5, 232), f"v{r['version_id']} {r['annee']}", fill="black")
        d.text((5, 250), (r["nom"] or r["jeu"])[:38], fill="black")
        tiles.append(t)
    if tiles:
        cols = min(5, len(tiles)); rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (240 * cols, 270 * rows), "white")
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * 240, (i // cols) * 270))
        sheet.save(f"pilote/versions_{cle}.jpg", quality=80)
json.dump(out, open("pilote/versions.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
