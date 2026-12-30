"""Cherche sur Wikimedia Commons des photos libres de chaque jeu (partie installée, matériel).

Sortie : img/cand/<id>-cN.jpg (candidats à trier), data/commons_cand.json (auteur, licence, page),
pilote/commons_N.jpg (planches : une ligne par jeu, photos actuelles à gauche puis candidats).
Variable JEUX : ids séparés par des virgules (vide = tous).
"""
import html, io, json, os, re, time, urllib.parse, urllib.request
from PIL import Image, ImageDraw

UA = "ludotheque-perso/1.0 (https://github.com/anthjatowrth/ludotheque)"
API = "https://commons.wikimedia.org/w/api.php"
os.makedirs("img/cand", exist_ok=True)

def api(**p):
    p.update(format="json")
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(p), headers={"User-Agent": UA})
    for i in range(4):
        try:
            return json.load(urllib.request.urlopen(req, timeout=40))
        except Exception:
            time.sleep(5 * (i + 1))
    return {}

def recherche(q, n=8):
    d = api(action="query", generator="search", gsrsearch=f"filetype:bitmap {q}", gsrnamespace=6, gsrlimit=n,
            prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=1200)
    pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        txt = lambda k: re.sub(r"<[^>]+>", "", html.unescape((meta.get(k) or {}).get("value", ""))).strip()
        if min(ii.get("width", 0), ii.get("height", 0)) < 500: continue
        out.append({"titre": p.get("title", ""), "url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"),
                    "auteur": txt("Artist")[:80], "licence": txt("LicenseShortName")})
    return out

def main():
    jeux = json.load(open("data/jeux.json", encoding="utf-8"))
    bgg = json.load(open("data/bgg.json", encoding="utf-8"))
    cible = [x for x in os.environ.get("JEUX", "").split(",") if x]
    res = json.load(open("data/commons_cand.json", encoding="utf-8")) if os.path.exists("data/commons_cand.json") else {}
    for g in jeux:
        if cible and g["id"] not in cible: continue
        b = bgg.get(g["id"]) or {}
        noms = list(dict.fromkeys([b.get("nom") or "", re.split(r"\s[:(]", g["titre"])[0]]))
        vus, cands = set(), []
        for nom in [n for n in noms if n]:
            for q in (f'"{nom}" board game', f'"{nom}" jeu'):
                for c in recherche(q):
                    if c["url"] in vus: continue
                    vus.add(c["url"]); cands.append(c)
                time.sleep(0.5)
        garde = []
        for c in cands[:8]:
            try:
                raw = urllib.request.urlopen(urllib.request.Request(c["url"], headers={"User-Agent": UA}), timeout=40).read()
                im = Image.open(io.BytesIO(raw)).convert("RGB"); im.thumbnail((1400, 1400))
            except Exception:
                continue
            f = f"img/cand/{g['id']}-c{len(garde) + 1}.jpg"
            im.save(f, "JPEG", quality=80, optimize=True)
            garde.append({**c, "fichier": f})
            time.sleep(0.3)
        res[g["id"]] = garde
        print(g["id"], len(garde), flush=True)
        json.dump(res, open("data/commons_cand.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # planches de tri : une ligne par jeu
    os.makedirs("pilote", exist_ok=True)
    for f in os.listdir("pilote"):
        if f.startswith("commons_") and f.endswith(".jpg"): os.remove(os.path.join("pilote", f))
    lignes = []
    for g in jeux:
        if cible and g["id"] not in cible: continue
        act = [p["src"] for p in g.get("photos", [])]
        cand = [c["fichier"] for c in res.get(g["id"], [])]
        if act or cand: lignes.append((g["id"], act, cand))
    T, PAR = 150, 22
    for b in range(0, len(lignes), PAR):
        lot = lignes[b:b + PAR]
        sheet = Image.new("RGB", (220 + T * 12, (T + 8) * len(lot)), "white")
        d = ImageDraw.Draw(sheet)
        for r, (gid, act, cand) in enumerate(lot):
            y = r * (T + 8)
            d.text((4, y + 4), gid[:32], fill="black")
            for i, f in enumerate((act + cand)[:12]):
                try:
                    im = Image.open(f); im.thumbnail((T - 6, T - 20))
                except Exception:
                    continue
                x = 220 + i * T
                sheet.paste(im, (x, y + 2))
                lab = f"A{i + 1}" if i < len(act) else f"c{i - len(act) + 1}"
                d.rectangle([x, y + T - 18, x + 26, y + T - 4], fill="yellow" if i < len(act) else "white")
                d.text((x + 2, y + T - 17), lab, fill="black")
        sheet.save(f"pilote/commons_{b // PAR + 1}.jpg", quality=70)

if __name__ == "__main__":
    main()
