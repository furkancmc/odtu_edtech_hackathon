"""Adım 7: Birleşik graf = 4857 grafı + 50 dava.

Yeni düğümler : dava (D1..D50), dava_chunk, dis_madde (örn. TBK:49), dava_turu
Yeni kenarlar : PARCASI (chunk->dava), DAVA_ATIF (dava->M#, fıkra özniteliğiyle),
                DAVA_DIS_ATIF (dava->dis_madde), DAVA_KANUN (dava->K#, mevcutsa), TURU (dava->dava_turu)
Çıktı         : data/graph_unified.json
Kullanım      : python -X utf8 graphrag/07_graph_unified.py
"""
import json
import re
from collections import Counter
from pathlib import Path

import networkx as nx

DATA = Path(__file__).resolve().parent / "data"
ATIF = re.compile(r"^\s*(.+?)\s+md\.?\s*(\d+)(?:\s*/\s*(.+))?\s*$", re.I)


def build() -> nx.MultiDiGraph:
    g = nx.node_link_graph(json.loads((DATA / "graph.json").read_text("utf-8")),
                           edges="edges", multigraph=True, directed=True)
    davalar = json.loads((DATA / "davalar.json").read_text("utf-8"))
    chunks = json.loads((DATA / "dava_chunks.json").read_text("utf-8"))
    cozulemeyen = []

    for d in davalar:
        g.add_node(d["id"], tur="dava", dava_turu=d["dava_turu"], karar_yonu=d["karar_yonu"],
                   tarih=d["tarih"], dosya_no=d["dosya_no"], daire=d["daire"], sehir=d["sehir"])
        dt = f"DT:{d['dava_turu']}"
        if dt not in g:
            g.add_node(dt, tur="dava_turu", ad=d["dava_turu"])
        g.add_edge(d["id"], dt, tur="TURU")

        for m in d["maddeler"]:
            p = ATIF.match(m)
            if not p:
                cozulemeyen.append((d["id"], m))
                continue
            kanun = re.sub(r"\s+", "_", p.group(1).strip().rstrip(".")).upper()
            no, fikra = int(p.group(2)), p.group(3)
            if kanun == "4857":
                hedef = f"M{no}"
                if hedef in g:
                    g.add_edge(d["id"], hedef, tur="DAVA_ATIF", fikra=fikra)
                else:
                    cozulemeyen.append((d["id"], m))
                continue
            dm = f"X:{kanun}:{no}"
            if dm not in g:
                g.add_node(dm, tur="dis_madde", kanun=kanun, no=no)
            g.add_edge(d["id"], dm, tur="DAVA_DIS_ATIF", fikra=fikra)
            if kanun.isdigit() and f"K{kanun}" in g:       # 7036 gibi 4857'yi değiştiren kanun
                g.add_edge(d["id"], f"K{kanun}", tur="DAVA_KANUN")

    for c in chunks:
        g.add_node(c["chunk_id"], tur="dava_chunk", bolum=c["bolum"], doc=c["doc_id"])
        g.add_edge(c["chunk_id"], c["doc_id"], tur="PARCASI")
    return g, cozulemeyen


if __name__ == "__main__":
    g, coz = build()
    (DATA / "graph_unified.json").write_text(
        json.dumps(nx.node_link_data(g, edges="edges"), ensure_ascii=False), "utf-8")
    print("düğüm:", g.number_of_nodes(), dict(Counter(d["tur"] for _, d in g.nodes(data=True))))
    print("kenar:", g.number_of_edges(), dict(Counter(d["tur"] for *_, d in g.edges(data=True))))
    print("çözülemeyen atıf:", coz)
    ortak = sorted(((g.in_degree(n), n) for n, d in g.nodes(data=True) if d["tur"] == "dis_madde"),
                   reverse=True)[:6]
    print("en çok davaya bağlı dış maddeler:", ortak)
    kopru = [(u, v) for u, v, d in g.edges(data=True) if d["tur"] in ("DAVA_ATIF", "DAVA_KANUN")]
    print("kanun<->dava köprü kenarları:", len(kopru), kopru[:8])
