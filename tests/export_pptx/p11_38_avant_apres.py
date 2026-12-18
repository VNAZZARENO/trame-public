"""Mesure + captures de tous les cas ; sortie JSON dans le dossier donné (usage : python p11_38_avant_apres.py <nom> <dossier>)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from p11_38_banc import mesurer, verrou_navigateur
from p11_38_cas import cas

nom, dossier = sys.argv[1], Path(sys.argv[2])
c = cas()
for k, e in c.items():
    e["_nom"] = f"{nom}_{k}"
with verrou_navigateur():
    m = mesurer(list(c.values()), dossier)
res = dict(zip(c.keys(), m))
(dossier / f"mesures_{nom}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
for k, v in res.items():
    pl = v["plot"]
    print(k, "plot", None if not pl else (round(pl["L"], 2), round(pl["R"], 2)), {s: (round(d["first"][0], 2), round(d["last"][0], 2)) for s, d in v["series"].items()}, "ticks", [(t["t"], round(t["x"], 1)) for t in v["ticks"]][:2], "...", [(t["t"], round(t["x"], 1)) for t in v["ticks"]][-1:])
