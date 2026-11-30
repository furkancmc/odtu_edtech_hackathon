"""Bağlam ablasyonu: v1 (yalnız madde metni) vs v2 (+bölüm tablosu, mülga, değişiklik geçmişi).
Cevap ve hakem AYNI model (DeepSeek); sorgular 066-100. Çıktı: data/ablasyon_baglam.jsonl
Kullanım: python -X utf8 graphrag/ablasyon_baglam.py
"""
import json
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["JUDGE_BACKEND"] = "deepseek"
os.environ["ANSWER_BACKEND"] = "deepseek"
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = sys.argv[:1]
import numpy as np  # noqa: E402

import answer_eval as A  # noqa: E402
import evaluate as E  # noqa: E402
import retrieve as R  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
CIKTI = DATA / "ablasyon_baglam.jsonl"
K = 10

rows = E.load_testset()
qv = dict(zip([r["id"] for r in rows], E.query_vectors(rows)))
secili = [r for r in rows if 66 <= int(r["id"]) <= 100]

done = set()
if CIKTI.exists():
    done = {(d["id"], d["sistem"], d["surum"]) for d in map(json.loads, CIKTI.read_text("utf-8").splitlines())}


def calis(args):
    r, sistem, surum = args
    A.V2 = surum == "v2"                      # bağlam üretimi bu bayrağa bakıyor
    v = qv[r["id"]]
    ids = R.rag(v, K) if sistem == "RAG" else R.graph_rag(v, r["q"], k=K)
    c = A.cevapla(r["q"], ids)
    h = A.hakem(r, c)
    return {"id": r["id"], "tip": r["tip"], "sistem": sistem, "surum": surum, "ids": ids,
            "cevap": c, "hakem": h}


# V2 bayrağı global olduğu için sürümleri sırayla (iş parçacığı karışmadan) çalıştır
for surum in ("v1", "v2"):
    isler = [(r, s, surum) for r in secili for s in ("RAG", "GraphRAG") if (r["id"], s, surum) not in done]
    print(f"{surum}: {len(isler)} iş", flush=True)
    with ThreadPoolExecutor(6) as ex, open(CIKTI, "a", encoding="utf-8") as f:
        for d in ex.map(calis, isler):
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()

kay = [json.loads(l) for l in CIKTI.read_text("utf-8").splitlines()]
tab = defaultdict(lambda: defaultdict(list))
for d in kay:
    for grup in (d["tip"], "TÜMÜ"):
        tab[(grup, d["sistem"])][d["surum"]].append(d["hakem"]["dogru"])
print("\n| Tip | Sistem | n | v1 doğruluk | v2 doğruluk | fark |")
print("|---|---|---|---|---|---|")
for (g, s), v in sorted(tab.items(), key=lambda x: (x[0][0] == "TÜMÜ", x[0])):
    a, b = np.mean(v["v1"]), np.mean(v["v2"])
    print(f"| {g} | {s} | {len(v['v1'])} | {a:.2f} | {b:.2f} | {b-a:+.2f} |")
