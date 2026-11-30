"""Detaylı rapor: tip bazında recall / tam isabet / en az 1 isabet / precision,
boyut-eşleşmiş RAG ve graf bileşen ablasyonu.  Kullanım: python -X utf8 graphrag/report.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as E  # noqa: E402
import retrieve as R  # noqa: E402

TIPLER = ["baseline", "crossref", "multihop", "entity", "aggregation",
          "structural", "comparison", "distractor"]

SISTEMLER = {
    "RAG@5": lambda v, q: R.rag(v, 5),
    "RAG@10": lambda v, q: R.rag(v, 10),
    "RAG@15": lambda v, q: R.rag(v, 15),
    "Graph(tam)": lambda v, q: R.graph_rag(v, q),
    "Graph-atif": lambda v, q: R.graph_rag(v, q, konu=False, yapi=False),
    "Graph-konu": lambda v, q: R.graph_rag(v, q, atif=False, yapi=False),
    "Graph-yapi": lambda v, q: R.graph_rag(v, q, atif=False, konu=False),
    "Graph-yapisiz": lambda v, q: R.graph_rag(v, q, yapi=False),
}


def metrik(pred, gold):
    p, g = set(pred), set(gold)
    return {"rec": len(p & g) / len(g), "tam": float(g <= p), "any": float(bool(p & g)),
            "prec": len(p & g) / len(p) if p else 0.0, "n": len(p)}


def main():
    rows = [r for r in E.load_testset() if r["gold"]]      # altını olmayan distractor'lar hariç
    qv = dict(zip([r["id"] for r in E.load_testset()], E.query_vectors(E.load_testset())))
    res = {s: {t: [] for t in TIPLER} for s in SISTEMLER}
    for r in rows:
        for s, f in SISTEMLER.items():
            res[s][r["tip"]].append(metrik(f(qv[r["id"]], r["q"]), r["gold"]))

    def tablo(baslik, anahtar, fmt="{:.2f}"):
        print(f"\n### {baslik}")
        print("| Tip (n) | " + " | ".join(SISTEMLER) + " |")
        print("|---|" + "---|" * len(SISTEMLER))
        for t in TIPLER:
            n = len(res["RAG@5"][t])
            if not n:
                continue
            print(f"| {t} ({n}) | " + " | ".join(
                fmt.format(np.mean([m[anahtar] for m in res[s][t]])) for s in SISTEMLER) + " |")
        print("| **GENEL** | " + " | ".join(
            fmt.format(np.mean([m[anahtar] for t in TIPLER for m in res[s][t]]))
            for s in SISTEMLER) + " |")

    tablo("Ortalama recall (altın maddelerin ne kadarı bulundu)", "rec")
    tablo("Tam isabet (TÜM altın maddeler bulundu)", "tam")
    tablo("En az bir isabet (hit rate)", "any")
    tablo("Precision (döndürülenlerin ne kadarı altın)", "prec")
    tablo("Ortalama döndürülen madde sayısı", "n", "{:.1f}")


main()
