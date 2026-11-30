"""bge-m3 (dense / sparse / hibrit) vs Gemini embedding, 4857 test seti, aynı k.
Kullanım: python -X utf8 graphrag/eval_bge.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as E  # noqa: E402
import retrieve as R  # noqa: E402
import retrieve_u as U  # noqa: E402

K = 10
rows = [r for r in E.load_testset() if r["gold"]]
qd, qs = U.encode_queries([r["q"] for r in rows])
gem = np.load(Path(__file__).parent / "data" / "q_emb.npy")
gem_idx = {r["id"]: i for i, r in enumerate(E.load_testset())}

SIS = {
    "Gemini": lambda i, r: R.rag(gem[gem_idx[r["id"]]], K),
    "bge dense": lambda i, r: U.ara(qd[i], qs[i], "dense", K, "madde"),
    "bge sparse": lambda i, r: U.ara(qd[i], qs[i], "sparse", K, "madde"),
    "bge hibrit": lambda i, r: U.ara(qd[i], qs[i], "hibrit", K, "madde"),
    "bge hibrit (KARIŞIK)": lambda i, r: U.ara(qd[i], qs[i], "hibrit", K, None),
    "bge dense (KARIŞIK)": lambda i, r: U.ara(qd[i], qs[i], "dense", K, None),
}
TIPLER = ["baseline", "crossref", "multihop", "entity", "aggregation", "structural", "comparison"]
res = {s: {t: [] for t in TIPLER + ["distractor"]} for s in SIS}
kirlilik = {s: [] for s in SIS}
for i, r in enumerate(rows):
    for s, f in SIS.items():
        p = f(i, r)
        g, ps = set(r["gold"]), set(p)
        res[s][r["tip"]].append((len(g & ps) / len(g), float(g <= ps)))
        kirlilik[s].append(sum(x.startswith("D") and "#" in x for x in p) / len(p))

print(f"k={K}; hücre: recall / tam isabet   (n: " + ", ".join(
    f"{t} {len(res['Gemini'][t])}" for t in TIPLER) + ")")
print("| Tip | " + " | ".join(SIS) + " |")
print("|---|" + "---|" * len(SIS))
for t in TIPLER:
    print(f"| {t} | " + " | ".join(
        f"{np.mean([a for a, _ in res[s][t]]):.2f} / {np.mean([b for _, b in res[s][t]]):.2f}"
        for s in SIS) + " |")
allr = lambda s, j: np.mean([x[j] for t in res[s] for x in res[s][t]])  # noqa: E731
print("| **GENEL** | " + " | ".join(f"{allr(s,0):.2f} / {allr(s,1):.2f}" for s in SIS) + " |")
print("| dava parçası oranı | " + " | ".join(f"{np.mean(kirlilik[s]):.2f}" for s in SIS) + " |")
