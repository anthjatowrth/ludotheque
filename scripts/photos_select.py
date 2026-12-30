"""Applique une sélection de photos : python scripts/photos_select.py '{"jeu": [1, 3], ...}'
Les numéros gardés (dans l'ordre d'affichage) vont dans data/jeux.json, les autres images du jeu sont supprimées."""
import json, os, re, subprocess, sys
sel = json.loads(sys.argv[1])
log = json.load(open("data/photos_log.json", encoding="utf-8"))
cred = {v["fichier"]: v["credit"] for v in log.values()}
jeux = json.load(open("data/jeux.json", encoding="utf-8"))
for g in jeux:
    if g["id"] in sel:
        g["photos"] = [{"src": f"img/jeux/{g['id']}-{n}.jpg", "credit": cred.get(f"img/jeux/{g['id']}-{n}.jpg", "")} for n in sel[g["id"]]]
        garde = {p["src"] for p in g["photos"]}
        rm = [f"img/jeux/{f}" for f in os.listdir("img/jeux") if re.fullmatch(re.escape(g["id"]) + r"-\d+\.jpg", f) and f"img/jeux/{f}" not in garde]
        if rm: subprocess.run(["git", "rm", "-q", "--ignore-unmatch", *rm], check=True)
        for f in rm:
            if os.path.exists(f): os.remove(f)
json.dump(jeux, open("data/jeux.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(sum(1 for g in jeux if g.get("photos")), "jeux avec photos")
