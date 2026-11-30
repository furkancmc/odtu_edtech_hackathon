"""Retrieval: düz RAG (vektör) ve GraphRAG (vektör + graf genişletme)."""
import json
import re
from pathlib import Path

import networkx as nx
import numpy as np

DATA = Path(__file__).resolve().parent / "data"

_g = nx.node_link_graph(json.loads((DATA / "graph.json").read_text("utf-8")),
                        edges="edges", multigraph=True, directed=True)
_emb = np.load(DATA / "emb.npy")
_ids = json.loads((DATA / "emb_ids.json").read_text("utf-8"))
IDX = {n: i for i, n in enumerate(_ids)}


def vector_search(qvec: np.ndarray, k: int = 5) -> list[tuple[str, float]]:
    s = _emb @ qvec
    top = np.argsort(-s)[:k]
    return [(_ids[i], float(s[i])) for i in top]


def rag(qvec, k=5, esik=0.0):
    """Düz RAG: en benzer k madde. Üst benzerlik eşiğin altındaysa boş döner."""
    res = vector_search(qvec, k)
    return [] if res[0][1] < esik else [m for m, _ in res]


def graph_rag(qvec, query: str, k_seed=3, cap=10, konu_cap=15, esik=0.0,
              atif=True, konu=True, yapi=True, k=None):
    """k verilirse toplam döndürülen madde sayısı tam k olur (RAG@k ile adil kıyas)."""
    if k:
        cap, konu_cap = k, 0
    """GraphRAG: vektör tohumları + atıf komşuları + konu üyeleri + bölüm uçları."""
    seeds = vector_search(qvec, 5)
    if seeds[0][1] < esik:
        return []
    skor: dict[str, float] = {m: s for m, s in seeds[:k_seed]}

    def ekle(m, v):
        if m in _g and _g.nodes[m]["tur"] in ("madde", "ek", "gecici"):
            skor[m] = max(skor.get(m, 0.0), v)

    for m, s in (seeds[:k_seed] if atif else []):
        # 1) atıf komşuları (giden ve gelen; ATIF + YAPTIRIM)
        for _, h, d in _g.out_edges(m, data=True):
            if d["tur"] in ("ATIF", "YAPTIRIM"):
                ekle(h, 0.6 * s)
        for k_, _, d in _g.in_edges(m, data=True):
            if d["tur"] in ("ATIF", "YAPTIRIM"):
                ekle(k_, 0.5 * s)

    # 2) ortak konu: ilk 5 tohumdan en az 3'ü aynı konudaysa konunun tüm üyeleri
    sayac: dict[str, int] = {}
    for m, _ in seeds:
        for _, t, d in _g.out_edges(m, data=True):
            if d["tur"] == "KONU":
                sayac[t] = sayac.get(t, 0) + 1
    konu_uyeleri: set[str] = set()
    for t, c in (sayac.items() if konu else []):
        if c >= 3:
            for u, _, d in _g.in_edges(t, data=True):
                ekle(u, 0.55 * seeds[0][1])
                konu_uyeleri.add(u)

    # 3) yapısal sorgu: bölümün ilk ve son maddesi
    if yapi and re.search(r"bölüm|neresinde|nerede", query, re.I):
        for m, s in seeds[:2]:
            for _, b, d in _g.out_edges(m, data=True):
                if d["tur"] == "BOLUMDE":
                    ekle(f"M{_g.nodes[b]['ilk']}", 0.7 * s)
                    ekle(f"M{_g.nodes[b]['son']}", 0.7 * s)

    sirali = [m for m, _ in sorted(skor.items(), key=lambda x: -x[1])]
    sonuc = sirali[:cap]
    # konu kümesi tetiklendiyse üyeleri cap'e takılmadan eklenir (aggregation: küme cevabı)
    sonuc += [m for m in sirali if m in konu_uyeleri and m not in sonuc][:konu_cap]
    return sonuc
