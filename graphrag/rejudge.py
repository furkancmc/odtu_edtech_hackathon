"""Tüm kayıtlı cevapları (v1 ve v2) AYNI hakemle (DeepSeek) yeniden puanlar.
Çıktı: data/answers_ds.jsonl ve data/answers_v2_ds.jsonl (answer_report.py ile okunur).
Kullanım: python -X utf8 graphrag/rejudge.py
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ["JUDGE_BACKEND"] = "deepseek"
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = sys.argv[:1]                 # answer_eval modülü argv'ye bakıyor (v2 bayrağı)
import answer_eval as A  # noqa: E402
import evaluate as E  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
SET = {r["id"]: r for r in E.load_testset()}


def isle(d):
    d = dict(d)
    d["hakem"] = A.hakem(SET[d["id"]], d["cevap"])
    return d


TUM = [("answers.jsonl", "answers_ds.jsonl"), ("answers_v2.jsonl", "answers_v2_ds.jsonl")]
SECIM = os.environ.get("REJUDGE_ONLY")           # v1 | v2 | (hepsi)
for kaynak, hedef in [t for t in TUM if not SECIM or (SECIM == "v2") == ("v2" in t[0])]:
    kay = [json.loads(l) for l in (DATA / kaynak).read_text("utf-8").splitlines()]
    cikti = DATA / hedef
    yapilan = set()
    if cikti.exists():
        yapilan = {(d["id"], d["sistem"]) for d in map(json.loads, cikti.read_text("utf-8").splitlines())}
    is_ = [d for d in kay if (d["id"], d["sistem"]) not in yapilan]
    print(f"{kaynak}: {len(is_)} kayıt puanlanacak (zaten {len(yapilan)})", flush=True)
    with ThreadPoolExecutor(6) as ex, open(cikti, "a", encoding="utf-8") as f:
        for i, d in enumerate(ex.map(isle, is_), 1):
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()
            if i % 50 == 0:
                print(f"  {i}/{len(is_)}", flush=True)
