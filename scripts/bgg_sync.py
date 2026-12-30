"""Associe chaque jeu de data/jeux.json à sa fiche BoardGameGeek (API XML officielle).

Lit le token dans la variable d'environnement BGG_TOKEN (secret GitHub, jamais dans le dépôt).
Écrit data/bgg.json (données BGG par jeu) et data/bgg_report.md (rapport à relire).
Corrections manuelles : data/bgg_ids.json -> {"id-du-jeu": 12345} pour forcer une fiche,
{"id-du-jeu": null} pour l'ignorer, ou {"id-du-jeu": "nom anglais"} pour changer la recherche,
{"id-du-jeu": {"id": 12345, "version": 678}} pour imposer aussi l'édition (image de boîte).
"""
import json, math, os, re, sys, time, unicodedata, urllib.parse, urllib.request, urllib.error
import xml.etree.ElementTree as ET

API = "https://boardgamegeek.com/xmlapi2/"
TOKEN = os.environ.get("BGG_TOKEN", "").strip()
if not TOKEN:
    sys.exit("BGG_TOKEN manquant")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "User-Agent": "ludotheque-anthony (github.com/anthjatowrth/ludotheque)"}
PAUSE = 2.0

def get(path, **params):
    url = API + path + "?" + urllib.parse.urlencode(params)
    for attempt in range(8):
        time.sleep(PAUSE)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
                if r.status == 202:
                    time.sleep(5); continue
                return ET.fromstring(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (202, 429, 500, 502, 503, 504):
                time.sleep(10 * (attempt + 1)); continue
            raise
        except urllib.error.URLError:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"échec : {path} {params}")

def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def trigrams(s):
    s = f"  {s} "
    return {s[i:i+3] for i in range(len(s) - 2)}

def sim(a, b):
    a, b = norm(a), norm(b)
    if a == b: return 1.0
    ta, tb = trigrams(a), trigrams(b)
    return len(ta & tb) / max(1, len(ta | tb))

def search(q, exact):
    root = get("search", query=q, type="boardgame", exact=1 if exact else 0)
    return [it.get("id") for it in root.findall("item")]

def queries(titre):
    qs = [titre]
    short = re.split(r"\s[:(–-]\s?|\s\(", titre)[0].strip()
    if short and short != titre: qs.append(short)
    return qs

def val(el, tag, attr="value", cast=int):
    x = el.find(tag)
    if x is None or x.get(attr) in (None, ""): return None
    try: return cast(x.get(attr))
    except ValueError: return None

def things(ids):
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 10):
        root = get("thing", id=",".join(ids[i:i+10]), stats=1, versions=1)
        for it in root.findall("item"):
            versions = []
            for v in it.findall("versions/item"):
                langs = [l.get("value") for l in v.findall("link") if l.get("type") == "language"]
                if "French" not in langs:
                    continue
                img = (v.findtext("image") or "").strip()
                if not img:
                    continue
                vn = v.find("name")
                versions.append({"id": int(v.get("id")), "nom": vn.get("value") if vn is not None else "", "annee": val(v, "yearpublished"),
                                 "editeurs": [l.get("value") for l in v.findall("link") if l.get("type") == "boardgamepublisher"],
                                 "langues": langs, "image": img, "miniature": (v.findtext("thumbnail") or "").strip() or None})
            names = [n.get("value") for n in it.findall("name")]
            primary = next((n.get("value") for n in it.findall("name") if n.get("type") == "primary"), names[0] if names else "")
            ratings = it.find("statistics/ratings")
            out[it.get("id")] = {
                "bgg_id": int(it.get("id")), "type": it.get("type"), "nom": primary, "noms": names,
                "annee": val(it, "yearpublished"),
                "image": (it.findtext("image") or "").strip() or None,
                "miniature": (it.findtext("thumbnail") or "").strip() or None,
                "joueurs": [val(it, "minplayers"), val(it, "maxplayers")],
                "duree": [val(it, "minplaytime"), val(it, "maxplaytime")],
                "age": val(it, "minage"),
                "poids": round(val(ratings, "averageweight", cast=float) or 0, 2) if ratings is not None else None,
                "votes": val(ratings, "usersrated") if ratings is not None else 0,
                "versions_fr": versions,
            }
    return out

def main():
    jeux = json.load(open("data/jeux.json", encoding="utf-8"))
    forced = json.load(open("data/bgg_ids.json", encoding="utf-8")) if os.path.exists("data/bgg_ids.json") else {}
    cands, vforce = {}, {}
    for k, v in list(forced.items()):
        if isinstance(v, dict):
            vforce[k] = v.get("version")
            forced[k] = v["id"]
    for g in jeux:
        if g["id"] in forced and not isinstance(forced[g["id"]], str):
            cands[g["id"]] = [str(forced[g["id"]])] if forced[g["id"]] else []
            continue
        if g.get("bgg_id"):
            cands[g["id"]] = [str(g["bgg_id"])]; continue
        found = []
        qlist = [forced[g["id"]]] if isinstance(forced.get(g["id"]), str) else queries(g["titre"])
        for q in qlist:
            found = search(q, True) or search(q, False)[:8]
            if found: break
        cands[g["id"]] = found[:8]
        print(g["titre"], "->", len(found), "candidat(s)", flush=True)
    info = things([i for c in cands.values() for i in c])
    res, lignes = {}, []
    for g in jeux:
        opts = [info[i] for i in cands[g["id"]] if i in info]
        if not opts:
            res[g["id"]] = None
            lignes.append(f"| {g['titre']} | ❌ introuvable | | |")
            continue
        maxv = max(o["votes"] or 0 for o in opts)
        ref = forced[g["id"]] if isinstance(forced.get(g["id"]), str) else g["titre"]
        def score(o):
            s = max(sim(ref, n) for n in o["noms"] or [o["nom"]])
            bonus = 0.5 if norm(o["nom"]) == norm(ref) else 0
            return s * 3 + bonus + math.log10((o["votes"] or 0) + 1) / max(1, math.log10(maxv + 1))
        opts.sort(key=score, reverse=True)
        best = opts[0]
        s = max(sim(ref, n) for n in best["noms"] or [best["nom"]])
        forced_here = g["id"] in forced
        conf = ("requête" if isinstance(forced[g["id"]], str) else "forcé") if forced_here else ("sûr" if s == 1 and (len(opts) == 1 or best["votes"] == maxv) else ("probable" if s >= 0.6 else "douteux"))
        fr = best.pop("versions_fr", [])
        for o in opts: o.pop("versions_fr", None)
        if fr:
            fr.sort(key=lambda v: (v["id"] == vforce.get(g["id"]), sim(g["titre"], v["nom"]) + (0.3 if v["langues"] == ["French"] else 0), v["annee"] or 0), reverse=True)
            best["image_fr"], best["miniature_fr"], best["version_fr"] = fr[0]["image"], fr[0]["miniature"], f"{fr[0]['nom']} ({fr[0]['annee']})"
            best["editeurs_fr"] = fr[0]["editeurs"]
        res[g["id"]] = {**best, "confiance": conf, "autres": [{"bgg_id": o["bgg_id"], "nom": o["nom"], "annee": o["annee"], "votes": o["votes"]} for o in opts[1:7]]}
        ecarts = []
        if best["joueurs"] != g.get("joueurs"): ecarts.append(f"joueurs {g.get('joueurs')} → {best['joueurs']}")
        if best["duree"] != g.get("duree"): ecarts.append(f"durée {g.get('duree')} → {best['duree']}")
        if best["age"] and best["age"] != g.get("age"): ecarts.append(f"âge {g.get('age')} → {best['age']}")
        if best["poids"] and g.get("poids") and abs(best["poids"] - g["poids"]) >= 0.5: ecarts.append(f"poids {g['poids']} → {best['poids']}")
        if not fr: ecarts.append("pas de boîte FR sur BGG")
        alt = ", ".join(f"{a['nom']} ({a['annee']}, #{a['bgg_id']})" for a in res[g['id']]["autres"])
        lignes.append(f"| {g['titre']} | {best['nom']} ({best['annee']}, #{best['bgg_id']}) | {conf} | {'; '.join(ecarts)} | {alt} |")
    json.dump(res, open("data/bgg.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open("data/bgg_report.md", "w", encoding="utf-8") as f:
        f.write("# Rapprochement BoardGameGeek\n\n| Jeu | Fiche BGG retenue | Confiance | Écarts avec la fiche | Autres candidats |\n|---|---|---|---|---|\n")
        f.write("\n".join(lignes) + "\n")
    print("ok", sum(1 for v in res.values() if v), "/", len(res))

if __name__ == "__main__":
    main()
