"""Dava retrieval değerlendirmesi: bge-m3 dense / sparse / hibrit, belge düzeyi (parça max-toplama).
Kullanım: python -X utf8 graphrag/eval_dava.py"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import retrieve_u as U  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
Q = [json.loads(l) for l in open(DATA / "dava_testset.jsonl", encoding="utf-8")]
ITEMS = U.ITEMS
CHUNK_DOC = {i: it["ref"] for i, it in enumerate(ITEMS) if it["tur"] == "dava_chunk"}


def doc_sirasi(s):
    """Parça skorlarından belge sıralaması (belge skoru = en iyi parçası)."""
    d = defaultdict(lambda: -1e9)
    for i, doc in CHUNK_DOC.items():
        d[doc] = max(d[doc], s[i])
    return [k for k, _ in sorted(d.items(), key=lambda x: -x[1])]


def skor(qd, qs, mod, karisik):
    dn, sp = U.skorlar(qd, qs)
    if mod == "dense":
        return dn
    if mod == "sparse":
        return sp
    if karisik:                          # RRF sıralaması kanun maddeleriyle birlikte hesaplanır
        return U.rrf(dn, sp)
    m = U.TUR == "dava_chunk"            # yalnız dava parçaları arasında RRF
    r = np.full(len(dn), -1e9)
    sub_d, sub_s = dn[m], sp[m]
    r[m] = U.rrf.__wrapped__(sub_d, sub_s) if hasattr(U.rrf, "__wrapped__") else _rrf_sub(sub_d, sub_s)
    return r


def _rrf_sub(*ss, k=60):
    out = np.zeros(len(ss[0]))
    for s in ss:
        out[np.argsort(-s)] += 1.0 / (k + np.arange(1, len(s) + 1))
    return out


def metrik(sira, gold):
    g = set(gold)
    rec = {k: len(g & set(sira[:k])) / len(g) for k in (1, 3, 5)}
    rr = next((1.0 / (i + 1) for i, d in enumerate(sira) if d in g), 0.0)
    return rec[1], rec[3], rec[5], rr


def main():
    cevaplanabilir = [q for q in Q if q["gold_docs"]]
    qd, qs = U.encode_queries([q["q"] for q in cevaplanabilir])
    SIS = [("dense", False), ("sparse", False), ("hibrit", False), ("hibrit", True)]
    ad = lambda m, k: f"{m}{' (karışık)' if k else ''}"  # noqa: E731
    print("hücre: R@1 / R@3 / R@5 / MRR\n")
    for baslik, filtre in [("TÜM (dev+test)", lambda q: True), ("DEV", lambda q: q["split"] == "dev"),
                           ("TEST", lambda q: q["split"] == "test")]:
        print(f"### {baslik}")
        print("| Tip (n) | " + " | ".join(ad(m, k) for m, k in SIS) + " |")
        print("|---|" + "---|" * len(SIS))
        gruplar = [("olay", lambda q: q["tip"] == "olay"), ("hukuki", lambda q: q["tip"] == "hukuki"),
                   ("olgu", lambda q: q["tip"] == "olgu"), ("kategori", lambda q: q["tip"] == "kategori"),
                   ("benzer-dava olanlar", lambda q: q["benzer_dava"]),
                   ("benzeri olmayan", lambda q: q["tip"] != "kategori" and not q["benzer_dava"]),
                   ("**GENEL**", lambda q: True)]
        for gad, gf in gruplar:
            idx = [i for i, q in enumerate(cevaplanabilir) if filtre(q) and gf(q)]
            if not idx:
                continue
            hucre = []
            for m, k in SIS:
                ms = np.array([metrik(doc_sirasi(skor(qd[i], qs[i], m, k)), cevaplanabilir[i]["gold_docs"])
                               for i in idx])
                hucre.append(" / ".join(f"{x:.2f}" for x in ms.mean(0)))
            print(f"| {gad} ({len(idx)}) | " + " | ".join(hucre) + " |")
        print()


main()
