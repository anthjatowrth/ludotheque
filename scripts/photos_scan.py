"""Cherche automatiquement des visuels de jeu sur les sites des éditeurs.

Pour chaque jeu sans photos : on prend son éditeur français (champ "editeur" de data/jeux.json),
on lit le plan du site de cet éditeur (sitemap, en respectant robots.txt), on repère la page du jeu,
puis on télécharge les images de cette page (hors logos et vignettes) dans img/jeux/.
Les sites sont listés dans data/editeurs_sites.json -> {"Nom éditeur BGG": ["https://site", ...]}.
Sorties : data/photos_log.json (url -> fichier), pilote/scan_rapport.md, pilote/scan_N.jpg (planches à trier).
"""
import gzip, html, io, json, os, re, time, unicodedata, urllib.parse, urllib.request, urllib.robotparser
from PIL import Image, ImageDraw

UA = "Mozilla/5.0 (compatible; ludotheque-perso; +https://github.com/anthjatowrth/ludotheque)"
MAX_PAR_JEU = 8
os.makedirs("img/jeux", exist_ok=True)

def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        if url.endswith(".gz") or r.headers.get("Content-Encoding") == "gzip":
            try: data = gzip.decompress(data)
            except OSError: pass
        return data, r.geturl()

def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

robots = {}
def allowed(url):
    p = urllib.parse.urlparse(url); base = f"{p.scheme}://{p.netloc}"
    if base not in robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            txt, _ = fetch(base + "/robots.txt", 15); rp.parse(txt.decode("utf-8", "ignore").splitlines())
        except Exception:
            rp.parse([])
        robots[base] = rp
    return robots[base].can_fetch(UA, url)

def sitemap_urls(site):
    seen, pages, todo = set(), [], []
    base = site.rstrip("/")
    try:
        txt, _ = fetch(base + "/robots.txt", 15)
        todo += re.findall(r"(?im)^sitemap:\s*(\S+)", txt.decode("utf-8", "ignore"))
    except Exception:
        pass
    todo += [base + x for x in ("/sitemap_index.xml", "/sitemap.xml", "/wp-sitemap.xml", "/1_index_sitemap.xml", "/1_fr_0_sitemap.xml",
             "/sitemap/sitemap.xml", "/fr/sitemap.xml", "/sitemap_products_1.xml", "/product-sitemap.xml", "/page-sitemap.xml", "/jeux-sitemap.xml")]
    while todo and len(seen) < 60:
        u = todo.pop(0)
        if u in seen: continue
        seen.add(u)
        try:
            data, _ = fetch(u, 30)
        except Exception:
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", data.decode("utf-8", "ignore"))
        for l in locs:
            l = html.unescape(l)
            if re.search(r"\.xml(\.gz)?($|\?)", l) or "sitemap" in l.lower():
                if not re.search(r"(image|video|author|tag|categor|attachment|media)", l): todo.append(l)
            else:
                pages.append(l)
        time.sleep(0.5)
    return list(dict.fromkeys(pages))

STOP = {"le", "la", "les", "de", "des", "du", "the", "of", "a", "et", "and", "un", "une", "jeu", "edition", "l", "d"}
def match(titre, alias, pages, classement=False, seuil=None):
    best, bscore = None, 0
    tous = {}
    variantes = [titre] + list(alias or [])
    for v in variantes:
        toks = [t for t in norm(v).split() if t not in STOP]
        if not toks: continue
        for p in pages:
            path = norm(urllib.parse.unquote(urllib.parse.urlparse(p).path))
            ptoks = path.split()
            if not ptoks: continue
            hit = sum(1 for t in toks if t in ptoks) / len(toks)
            if hit < (seuil if seuil is not None else (1 if len(toks) <= 2 else 0.75)): continue
            segs = [x for x in urllib.parse.urlparse(p).path.split("/") if x]
            dossier = set(norm(segs[-2]).split()) if len(segs) >= 2 else set()
            extra = len([t for t in ptoks if t not in toks and not t.isdigit() and t not in dossier and t not in ("fr", "en", "jeu", "jeux", "game", "games", "produit", "product", "products", "boutique", "shop", "vf")])
            score = hit * 10 - extra * 0.8 - (3 if re.search(r"/(en|de|es|it|nl)/", p) else 0) + (1 if re.search(r"/(jeux?|games?|produits?|products?)/", p) else 0)
            if re.search(r"(extension|expansion|promo|news|actu|blog|regle|rule|faq|tutoriel|video|occasion|bargain|bundle|tapis|playmat|sleeve|insert|goodies|accessoire|protege|deluxe|kickstarter|collector)", path): score -= 4
            tous[p] = max(tous.get(p, -99), score)
            if score > bscore: best, bscore = p, score
    if classement:
        return sorted(tous.items(), key=lambda x: -x[1])[:6]
    return best if bscore >= 6 else None

BAD = re.compile(r"(logo|icon|favicon|avatar|flag|drapeau|picto|button|btn|badge|award|prix|sprite|placeholder|loader|cookie|newsletter|social|facebook|instagram|youtube|tiktok|twitter|banner-?pub|payment|paiement|cb\.|visa|mastercard)", re.I)
def images(page_html, page_url):
    cands = re.findall(r'(?:src|data-src|data-lazy-src|data-large_image|data-full|href|content|data-zoom-image)=["\']([^"\']+\.(?:jpe?g|png|webp)(?:\?[^"\']*)?)["\']', page_html, re.I)
    for ss in re.findall(r'srcset=["\']([^"\']+)["\']', page_html, re.I):
        parts = [x.strip().split(" ") for x in ss.split(",") if x.strip()]
        parts = [(p[0], int(re.sub(r"\D", "", p[1]) or 0) if len(p) > 1 else 0) for p in parts]
        if parts: cands.append(max(parts, key=lambda x: x[1])[0])
    out, vus = [], set()
    for c in cands:
        u = urllib.parse.urljoin(page_url, html.unescape(c))
        u = re.sub(r"-(small|medium|home|cart|thickbox|default|category|product)_default", "-large_default", u)
        if BAD.search(u): continue
        if re.search(r"-(\d{2,3})x(\d{2,3})\.(jpe?g|png|webp)", u): continue  # vignettes WordPress
        cle = re.sub(r"(-\d+x\d+|-scaled|_\d+x\d+)", "", urllib.parse.urlparse(u).path.lower())
        if cle in vus: continue
        vus.add(cle); out.append(u)
    return out

def deviner(g, base, prefixes):
    """Essaie des adresses de fiche plausibles sur une boutique ; renvoie la première qui répond et parle du jeu."""
    variantes = [g["titre"]] + list(g.get("alias") or [])
    variantes += [re.split(r"\s[:(]", v)[0] for v in variantes]
    slugs = list(dict.fromkeys(norm(v).replace(" ", "-") for v in variantes if norm(v)))
    toks = [t for t in norm(g["titre"]).split() if len(t) >= 4 and t not in STOP] or norm(g["titre"]).split()
    for sl in slugs:
        for pre in prefixes:
            u = f"{base}/{pre}{sl}.html"
            if not allowed(u): continue
            try:
                data, fin = fetch(u, 20)
            except Exception:
                continue
            titre = re.search(r"<title>(.*?)</title>", data.decode("utf-8", "ignore"), re.S | re.I)
            if titre and any(t in norm(html.unescape(titre.group(1))) for t in toks):
                return fin
            time.sleep(0.3)
    return None

def candidats():
    jeux = json.load(open("data/jeux.json", encoding="utf-8"))
    sites = os.environ["CANDIDATS"].split(",")
    pages = {s: sitemap_urls(s) for s in sites}
    out = []
    for g in jeux:
        if g.get("photos"): continue
        out.append(f"## {g['id']} | {g['titre']} | {g.get('editeur') or '?'}")
        for s in sites:
            for p, sc in match(g["titre"], g.get("alias"), pages[s], classement=True, seuil=0.5):
                out.append(f"- {sc:.1f} {p}")
    os.makedirs("pilote", exist_ok=True)
    open("pilote/candidats.md", "w", encoding="utf-8").write("\n".join(out) + "\n")

def main():
    if os.environ.get("CANDIDATS"):
        return candidats()
    jeux = json.load(open("data/jeux.json", encoding="utf-8"))
    sites = json.load(open("data/editeurs_sites.json", encoding="utf-8"))
    log = json.load(open("data/photos_log.json", encoding="utf-8")) if os.path.exists("data/photos_log.json") else {}
    deja = {v["jeu"] for v in log.values()}
    cible = os.environ.get("JEUX", "").split(",") if os.environ.get("JEUX") else None
    boutique = os.environ.get("BOUTIQUE", "")
    manuel = json.load(open("data/photos_pages.json", encoding="utf-8")) if os.path.exists("data/photos_pages.json") else {}
    cache_pages, rapport, nouveaux = {}, [], []
    for g in jeux:
        if g.get("photos"): continue
        if cible and g["id"] not in cible: continue
        if g["id"] in deja and g["id"] not in manuel and not boutique and not os.environ.get("DEVINE"): continue
        eds = [e for e in (g.get("editeur") or "").split(", ") if e in sites]
        page = None
        if os.environ.get("DEVINE") and g["id"] not in manuel:
            page = deviner(g, "https://www.espritjeu.com", ["", "jeux-de-strategie/", "jeux-d-ambiance/", "jeu-d-ambiance/", "jeux-ambiance/", "jeu-de-societe/", "jeux-de-societe/", "jeu-de-strategie/", "jeux-enfants/", "jeux-de-cartes/"])
            credit, eds = "", []
        elif boutique and g["id"] not in manuel:
            if boutique not in cache_pages:
                cache_pages[boutique] = sitemap_urls(boutique)
                print(boutique, len(cache_pages[boutique]), "pages", flush=True)
            page, credit, eds = match(g["titre"], g.get("alias"), cache_pages[boutique]), "", []
        elif g["id"] in manuel:
            m = manuel[g["id"]]
            page, credit = (m["page"], m.get("credit", "")) if isinstance(m, dict) else (m, (g.get("editeur") or "").split(", ")[0])
            eds = []
        for e in eds:
            for s in sites[e]:
                if s not in cache_pages:
                    cache_pages[s] = sitemap_urls(s)
                    print(s, len(cache_pages[s]), "pages", flush=True)
                page = match(g["titre"], g.get("alias"), cache_pages[s])
                if page: credit = e; break
            if page: break
        if not page:
            rapport.append(f"| {g['titre']} | {g.get('editeur') or '?'} | page introuvable | 0 |"); continue
        if not allowed(page):
            rapport.append(f"| {g['titre']} | {credit} | {page} (robots.txt interdit) | 0 |"); continue
        try:
            data, finale = fetch(page); time.sleep(1)
        except Exception as ex:
            rapport.append(f"| {g['titre']} | {credit} | {page} ({ex}) | 0 |"); continue
        n = 0
        toks = [t for t in norm(g["titre"] + " " + " ".join(g.get("alias") or [])).split() if len(t) >= 4 and t not in STOP]
        imgs = images(data.decode("utf-8", "ignore"), finale)
        debug = f"{len(data)} o, {len(imgs)} img : " + " ".join(imgs[:4])
        for u in imgs:
            if (boutique or os.environ.get("DEVINE") or re.search(r"(philibert|espritjeu|ludum|play-in)", page)) and toks and not any(t in norm(urllib.parse.unquote(u)) for t in toks): continue
            if n >= MAX_PAR_JEU: break
            if u in log: continue
            try:
                raw, _ = fetch(u, 40); im = Image.open(io.BytesIO(raw))
            except Exception:
                continue
            if min(im.size) < 380: continue
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); fond = Image.new("RGB", im.size, "white"); fond.paste(im, mask=im.split()[-1]); im = fond
            im = im.convert("RGB"); im.thumbnail((1400, 1400))
            k = 1
            while os.path.exists(f"img/jeux/{g['id']}-{k}.jpg"): k += 1
            dest = f"img/jeux/{g['id']}-{k}.jpg"
            im.save(dest, "JPEG", quality=80, optimize=True, progressive=True)
            log[u] = {"fichier": dest, "jeu": g["id"], "credit": credit, "page": page}
            nouveaux.append(dest); n += 1; time.sleep(0.3)
        rapport.append(f"| {g['titre']} | {credit} | {page} | {n} | {debug} |")
        json.dump(log, open("data/photos_log.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs("pilote", exist_ok=True)
    with open("pilote/scan_rapport.md", "w", encoding="utf-8") as f:
        f.write("| Jeu | Éditeur | Page | Images |\n|---|---|---|---|\n" + "\n".join(rapport) + "\n")
    for f in os.listdir("pilote"):
        if f.startswith("scan_") and f.endswith(".jpg"): os.remove(os.path.join("pilote", f))
    W, H, PAR = 260, 215, 48
    for b in range(0, len(nouveaux), PAR):
        lot = nouveaux[b:b + PAR]; cols = 6; rows = (len(lot) + cols - 1) // cols
        sheet = Image.new("RGB", (W * cols, H * rows), "white")
        for i, fpath in enumerate(lot):
            im = Image.open(fpath); im.thumbnail((W - 8, H - 26))
            x, y = (i % cols) * W, (i // cols) * H
            sheet.paste(im, (x + (W - im.width) // 2, y + 3))
            ImageDraw.Draw(sheet).text((x + 4, y + H - 20), os.path.basename(fpath)[:40], fill="black")
        sheet.save(f"pilote/scan_{b // PAR + 1}.jpg", quality=72)
    print(len(nouveaux), "images")

if __name__ == "__main__":
    main()
