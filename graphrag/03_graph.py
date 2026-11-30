"""Adım 3: Bilgi grafını kurar (NetworkX) ve data/graph.json olarak kaydeder.

Düğümler : madde (M/EK/GEC), bolum, konu, kanun (değiştiren kanun)
Kenarlar : ATIF, YAPTIRIM (madde->madde), BOLUMDE (madde->bolum),
           SONRAKI (madde->madde), KONU (madde->konu), DEGISTIREN (kanun->madde)
Kullanım : python -X utf8 graphrag/03_graph.py
"""
import importlib.util
import json
from pathlib import Path

import networkx as nx

DATA = Path(__file__).resolve().parent / "data"


def load_konular(maddeler):
    spec = importlib.util.spec_from_file_location("konular", Path(__file__).parent / "02_konular.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.assign(maddeler)


def build() -> nx.MultiDiGraph:
    maddeler = json.loads((DATA / "maddeler.json").read_text("utf-8"))
    bolumler = json.loads((DATA / "bolumler.json").read_text("utf-8"))
    konular = load_konular(maddeler)
    g = nx.MultiDiGraph()

    bolum_id = {b["bolum"]: f"B{i+1}" for i, b in enumerate(bolumler)}
    for b in bolumler:
        g.add_node(bolum_id[b["bolum"]], tur="bolum", ad=b["ad"], etiket=b["bolum"],
                   ilk=b["ilk"], son=b["son"])

    for a in maddeler:
        g.add_node(a["id"], tur=a["tip"], no=a["no"], baslik=a["baslik"],
                   mulga=a["mulga"], bolum=a["bolum"], metin=a["metin"])
        if a["bolum"]:
            g.add_edge(a["id"], bolum_id[a["bolum"]], tur="BOLUMDE")

    # madde sırası: M1 -> M2 -> ... (yalnızca ana maddeler)
    ana = sorted((a for a in maddeler if a["tip"] == "madde"), key=lambda a: a["no"])
    for x, y in zip(ana, ana[1:]):
        g.add_edge(x["id"], y["id"], tur="SONRAKI")

    for a in maddeler:
        for r in a["atiflar"]:
            if r["hedef"] in g:
                g.add_edge(a["id"], r["hedef"], tur=r["tur"])
        for d in a["degisiklikler"]:
            kid = f"K{d['kanun']}"
            if kid not in g:
                g.add_node(kid, tur="kanun", ad=f"{d['kanun']} sayılı Kanun")
            g.add_edge(kid, a["id"], tur="DEGISTIREN", islem=d["tur"], tarih=d["tarih"])

    for konu, ids in konular.items():
        kid = f"T:{konu}"
        g.add_node(kid, tur="konu", ad=konu)
        for mid in ids:
            g.add_edge(mid, kid, tur="KONU")
    return g


if __name__ == "__main__":
    g = build()
    (DATA / "graph.json").write_text(
        json.dumps(nx.node_link_data(g, edges="edges"), ensure_ascii=False), "utf-8")
    from collections import Counter
    print("düğüm:", g.number_of_nodes(), dict(Counter(d["tur"] for _, d in g.nodes(data=True))))
    print("kenar:", g.number_of_edges(), dict(Counter(d["tur"] for *_, d in g.edges(data=True))))
