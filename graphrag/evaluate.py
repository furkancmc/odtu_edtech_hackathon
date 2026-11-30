"""Test setini okur, RAG ve GraphRAG'i karşılaştırır (tip bazında).

Kullanım: python -X utf8 graphrag/evaluate.py [esik]
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import importlib.util  # noqa: E402

import retrieve  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"


def load_testset():
    rows = []
    for ln in (ROOT / "test_set_son.txt").read_text("utf-8").splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) < 5 or not c[0].isdigit():
            continue
        gold_raw = re.sub(r"\(.*?\)", "", c[4])
        gold = [f"EK{m[0]}" if m[0] else f"GEC{m[1]}" if m[1] else f"M{m[2]}"
                for m in re.findall(r"Ek-(\d+)|Geç-(\d+)|(\d+)", gold_raw)]
        rows.append({"id": c[0], "tip": c[1], "q": c[3], "gold": gold})
    return rows


def query_vectors(rows):
    cache = DATA / "q_emb.npy"
    if cache.exists():
        return np.load(cache)
    spec = importlib.util.spec_from_file_location("emb", Path(__file__).parent / "04_embed.py")
    emb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(emb)
    v = emb.embed([r["q"] for r in rows], "RETRIEVAL_QUERY")
    np.save(cache, v)
    return v


def recall(pred, gold):
    return len(set(pred) & set(gold)) / len(gold)


def main():
    esik = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
    rows = load_testset()
    qv = query_vectors(rows)
    sistemler = {
        "RAG@5": lambda v, q: retrieve.rag(v, 5, esik),
        "RAG@10": lambda v, q: retrieve.rag(v, 10, esik),
        "GraphRAG": lambda v, q: retrieve.graph_rag(v, q, esik=esik),
    }
    puan = defaultdict(lambda: defaultdict(list))   # tip -> sistem -> [recall]
    kesin = defaultdict(lambda: defaultdict(list))  # tüm altınlar bulundu mu
    ret_sayi = defaultdict(list)
    for r, v in zip(rows, qv):
        for ad, f in sistemler.items():
            pred = f(v, r["q"])
            if r["tip"] == "distractor" and not r["gold"]:
                ok = 1.0 if not pred else 0.0          # boş dönmesi doğru
            elif r["tip"] == "distractor":
                ok = recall(pred, r["gold"])
            else:
                ok = recall(pred, r["gold"])
            puan[r["tip"]][ad].append(ok)
            kesin[r["tip"]][ad].append(1.0 if ok == 1.0 else 0.0)
            ret_sayi[ad].append(len(pred))

    tipler = ["baseline", "crossref", "multihop", "entity", "aggregation",
              "structural", "comparison", "distractor"]
    print(f"esik={esik}   (hücre: ortalama recall / tam isabet oranı)")
    print(f"{'tip':<12}{'n':>3}  " + "  ".join(f"{a:>16}" for a in sistemler))
    toplam = defaultdict(list)
    for t in tipler:
        n = len(puan[t]["RAG@5"])
        hucre = []
        for a in sistemler:
            hucre.append(f"{np.mean(puan[t][a]):.2f} / {np.mean(kesin[t][a]):.2f}".rjust(16))
            toplam[a] += puan[t][a]
        print(f"{t:<12}{n:>3}  " + "  ".join(hucre))
    print(f"{'GENEL':<12}{len(rows):>3}  " + "  ".join(
        f"{np.mean(toplam[a]):.2f}".rjust(16) for a in sistemler))
    print(f"{'ort. madde':<15}  " + "  ".join(
        f"{np.mean(ret_sayi[a]):.1f}".rjust(16) for a in sistemler))
    print("NOT: distractor satırı retrieval için anlamsız; ret/abstain cevap aşamasında ölçülecek.")


if __name__ == "__main__":
    main()
