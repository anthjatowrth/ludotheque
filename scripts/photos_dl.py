"""Télécharge les visuels de jeu listés dans data/photos_src.json et les range dans img/jeux/.

data/photos_src.json -> {"id-du-jeu": [{"url": "...", "credit": "Éditeur"}, ...]}
Chaque image est convertie en JPEG (1400 px max). data/photos_log.json garde la trace url -> fichier,
pour ne rien retélécharger. Une planche des nouveautés est écrite dans pilote/a_trier.jpg pour relecture.
"""
import io, json, os, urllib.request
from PIL import Image, ImageDraw

os.makedirs("img/jeux", exist_ok=True)
os.makedirs("pilote", exist_ok=True)
src = json.load(open("data/photos_src.json", encoding="utf-8"))
log = json.load(open("data/photos_log.json", encoding="utf-8")) if os.path.exists("data/photos_log.json") else {}
nouveaux, erreurs = [], []
for jeu, items in src.items():
    for it in items:
        url = it["url"]
        if url in log:
            continue
        n = 1
        while os.path.exists(f"img/jeux/{jeu}-{n}.jpg"):
            n += 1
        dest = f"img/jeux/{jeu}-{n}.jpg"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ludotheque perso; github.com/anthjatowrth/ludotheque)"})
            im = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=40).read()))
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); fond = Image.new("RGB", im.size, "white"); fond.paste(im, mask=im.split()[-1]); im = fond
            im = im.convert("RGB"); im.thumbnail((1400, 1400))
            im.save(dest, "JPEG", quality=80, optimize=True, progressive=True)
            log[url] = {"fichier": dest, "jeu": jeu, "credit": it.get("credit", "")}
            nouveaux.append(dest)
        except Exception as e:
            erreurs.append(f"{jeu} {url} {e}")
json.dump(log, open("data/photos_log.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(nouveaux), "nouvelles images ;", len(erreurs), "erreurs")
print("\n".join(erreurs))
open("pilote/photos_erreurs.txt", "w").write("\n".join(erreurs))
if nouveaux:
    W, H = 300, 255
    cols = 6; rows = (len(nouveaux) + cols - 1) // cols
    sheet = Image.new("RGB", (W * cols, H * rows), "white")
    for i, f in enumerate(nouveaux):
        im = Image.open(f); im.thumbnail((W - 10, H - 30))
        x, y = (i % cols) * W, (i // cols) * H
        sheet.paste(im, (x + (W - im.width) // 2, y + 5))
        ImageDraw.Draw(sheet).text((x + 5, y + H - 20), os.path.basename(f), fill="black")
    sheet.save("pilote/a_trier.jpg", quality=75)
