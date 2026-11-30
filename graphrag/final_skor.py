"""Nihai skor: RAG vs GraphRAG, AYNI k=10, retrieval düzeyi + eşleştirilmiş bootstrap GA."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as E  # noqa: E402
import retrieve as R  # noqa: E402

K = 10
tum = E.load_testset()
qv = dict(zip([r["id"] for r in tum], E.query_vectors(tum)))
rows = [r for r in tum if r["gold"]]               # altınsız 4 distractor retrieval'da ölçülmez


def m(pred, gold):
    g, p = set(gold), set(pred)
    return len(g & p) / len(g), float(g <= p), len(g & p) / len(p)


R_ = np.array([m(R.rag(qv[r["id"]], K), r["gold"]) for r in rows])
G_ = np.array([m(R.graph_rag(qv[r["id"]], r["q"], k=K), r["gold"]) for r in rows])
rng = np.random.default_rng(0)


def ga(a, b):
    f = [(b[i] - a[i]).mean() for i in (rng.integers(0, len(a), len(a)) for _ in range(5000))]
    return np.percentile(f, [2.5, 97.5])


print(f"RETRIEVAL (k={K}, n={len(rows)})")
print("| Metrik | RAG | GraphRAG | Fark | %95 GA |")
print("|---|---|---|---|---|")
for j, ad in enumerate(["Recall", "Tam isabet", "Precision"]):
    lo, hi = ga(R_[:, j], G_[:, j])
    print(f"| {ad} | {R_[:, j].mean():.3f} | {G_[:, j].mean():.3f} | {G_[:, j].mean()-R_[:, j].mean():+.3f} | [{lo:+.3f}, {hi:+.3f}] |")
print("\ntip bazında recall:")
for t in ["baseline", "crossref", "multihop", "entity", "aggregation", "structural", "comparison"]:
    ix = [i for i, r in enumerate(rows) if r["tip"] == t]
    print(f"  {t:<12} n={len(ix):>2}  RAG {R_[ix,0].mean():.2f}  Graph {G_[ix,0].mean():.2f}")
