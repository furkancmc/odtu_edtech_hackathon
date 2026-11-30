import json, statistics
from pathlib import Path
DATA = Path(__file__).resolve().parent / "data"
Q = [json.loads(l) for l in open(DATA / "dava_testset.jsonl", encoding="utf-8")]
D = {d["id"]: d for d in json.load(open(DATA / "davalar.json", encoding="utf-8"))}
tek = [q for q in Q if q["tip"] in ("olay", "hukuki", "olgu")]
siz = 0
for q in tek:
    d = D[q["gold_docs"][0]]
    ql = q["q"].lower()
    if (d["dosya_no"] and d["dosya_no"].lower() in ql) or d["dava_turu"].lower() in ql \
            or (d["dava_konusu"] or "x" * 99).lower() in ql:
        siz += 1
print("dava turu/konu/dosya no AYNEN gecen soru:", siz, "/", len(tek))
print("soru uzunlugu ort:", int(statistics.mean(len(q["q"]) for q in tek)))
print("benzer dava olan:", sum(1 for q in tek if q["benzer_dava"]), "/", len(tek))
print("kaynak_bolum:", {b: sum(q["gold_bolum"] == b for q in tek) for b in ("kunye", "istinaf", "gerekce", "hukum")})
for tip in ("olay", "hukuki", "olgu"):
    q = [x for x in tek if x["tip"] == tip][3]
    print(f"\n[{tip}] {q['qid']} gold={q['gold_docs']} bolum={q['gold_bolum']}\n S: {q['q']}\n C: {q['gold_cevap'][:170]}")
k = [x for x in Q if x["tip"] == "kategori"]
print("\n[kategori]", [(x["q"], x["gold_docs"]) for x in k[:3]])
