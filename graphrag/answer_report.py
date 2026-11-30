"""answers.jsonl -> cevap düzeyi rapor (aynı k).  Kullanım: python -X utf8 graphrag/answer_report.py"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as E  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
TIPLER = ["baseline", "crossref", "multihop", "entity", "aggregation",
          "structural", "comparison", "distractor"]
GOLD = {r["id"]: r["gold"] for r in E.load_testset()}


def cite(d):
    g, a = set(GOLD[d["id"]]), set(d["cevap"]["atif"])
    return (len(g & a) / len(g) if g else None, len(g & a) / len(a) if a and g else 0.0)


def main():
    dosya = sys.argv[1] if len(sys.argv) > 1 else "answers.jsonl"
    print("dosya:", dosya)
    rec = [json.loads(l) for l in (DATA / dosya).read_text("utf-8").splitlines()]
    by = defaultdict(dict)
    for d in rec:
        by[d["id"]][d["sistem"]] = d
    ids = [i for i, v in by.items() if len(v) == 2]
    print(f"{len(ids)} sorgu, k={rec[0]['k']}, cevap=gemini-3.5-flash-lite, hakem=gemini-3.1-flash-lite\n")

    print("| Tip (n) | Doğruluk RAG | Doğruluk Graph | Atıf recall RAG | Atıf recall Graph | Reddetti RAG | Reddetti Graph |")
    print("|---|---|---|---|---|---|---|")
    tot = {s: defaultdict(list) for s in ("RAG", "GraphRAG")}
    for t in TIPLER:
        tid = [i for i in ids if by[i]["RAG"]["tip"] == t]
        if not tid:
            continue
        cells = []
        for key in ("acc", "cite", "ret"):
            for s in ("RAG", "GraphRAG"):
                if key == "acc":
                    v = [by[i][s]["hakem"]["dogru"] for i in tid]
                elif key == "cite":
                    v = [cite(by[i][s])[0] for i in tid if cite(by[i][s])[0] is not None]
                else:
                    v = [not by[i][s]["cevap"]["yeterli"] for i in tid]
                for i in tid:
                    pass
                cells.append(f"{np.mean(v):.2f}" if v else "-")
        print(f"| {t} ({len(tid)}) | " + " | ".join(cells) + " |")
    for s in ("RAG", "GraphRAG"):
        for i in ids:
            d = by[i][s]
            tot[s]["acc"].append(d["hakem"]["dogru"])
            c = cite(d)[0]
            if c is not None:
                tot[s]["cite"].append(c)
            tot[s]["ret"].append(not d["cevap"]["yeterli"])
    print("| **GENEL** | " + " | ".join(
        f"{np.mean(tot[s][k]):.2f}" for k in ("acc", "cite", "ret") for s in ("RAG", "GraphRAG")) + " |")

    # sahte-ret: cevaplanabilir sorularda reddetme; doğru ret: distractor (altınsız) sorularda reddetme
    cevaplanabilir = [i for i in ids if GOLD[i]]
    sahte = {s: np.mean([not by[i][s]["cevap"]["yeterli"] for i in cevaplanabilir]) for s in ("RAG", "GraphRAG")}
    dis = [i for i in ids if not GOLD[i]]
    dogru_ret = {s: np.mean([not by[i][s]["cevap"]["yeterli"] for i in dis]) for s in ("RAG", "GraphRAG")} if dis else {}
    print(f"\nSahte ret (cevaplanabilir {len(cevaplanabilir)} soruda reddetme): "
          f"RAG {sahte['RAG']:.2f}  Graph {sahte['GraphRAG']:.2f}")
    if dis:
        print(f"Doğru ret (altınsız distractor {len(dis)} soruda reddetme): "
              f"RAG {dogru_ret['RAG']:.2f}  Graph {dogru_ret['GraphRAG']:.2f}")

    # eşleştirilmiş karşılaştırma + bootstrap
    a = np.array([by[i]["RAG"]["hakem"]["dogru"] for i in ids], float)
    b = np.array([by[i]["GraphRAG"]["hakem"]["dogru"] for i in ids], float)
    kaz, kayip = int(((b == 1) & (a == 0)).sum()), int(((b == 0) & (a == 1)).sum())
    rng = np.random.default_rng(0)
    fark = [(b[ix] - a[ix]).mean() for ix in (rng.integers(0, len(ids), len(ids)) for _ in range(5000))]
    lo, hi = np.percentile(fark, [2.5, 97.5])
    print(f"\nEşleştirilmiş: Graph kazandı {kaz}, RAG kazandı {kayip}, ikisi de aynı {len(ids)-kaz-kayip}")
    print(f"Doğruluk farkı (Graph-RAG): {b.mean()-a.mean():+.3f}   %95 bootstrap GA [{lo:+.3f}, {hi:+.3f}]")
    for i in ids:
        if a[ids.index(i)] != b[ids.index(i)]:
            w = "Graph" if b[ids.index(i)] else "RAG"
            print(f"   {i} ({by[i]['RAG']['tip']}): yalnız {w} doğru")


main()
