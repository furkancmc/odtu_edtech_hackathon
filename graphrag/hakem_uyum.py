"""v1 cevaplarında Gemini hakemi ile DeepSeek hakemi ne kadar örtüşüyor?"""
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
oku = lambda f: {(d["id"], d["sistem"]): d for d in map(json.loads, (DATA / f).read_text("utf-8").splitlines())}  # noqa
g, d = oku("answers.jsonl"), oku("answers_ds.jsonl")
ortak = [k for k in g if k in d]
ayni = sum(g[k]["hakem"]["dogru"] == d[k]["hakem"]["dogru"] for k in ortak)
print(f"{len(ortak)} cevap; hakemler aynı karar: {ayni} ({ayni/len(ortak):.0%})")
print("Gemini doğru oranı:   ", round(sum(g[k]["hakem"]["dogru"] for k in ortak) / len(ortak), 3))
print("DeepSeek doğru oranı: ", round(sum(d[k]["hakem"]["dogru"] for k in ortak) / len(ortak), 3))
fark = Counter((g[k]["hakem"]["dogru"], d[k]["hakem"]["dogru"]) for k in ortak)
print("(Gemini, DeepSeek) çiftleri:", dict(fark))
print("\nÖrnek anlaşmazlıklar:")
n = 0
for k in ortak:
    if g[k]["hakem"]["dogru"] != d[k]["hakem"]["dogru"] and n < 4:
        n += 1
        print(f"- {k} Gemini={g[k]['hakem']['dogru']} DeepSeek={d[k]['hakem']['dogru']}\n"
              f"  cevap: {g[k]['cevap']['cevap'][:130]}\n  DS gerekçe: {d[k]['hakem']['gerekce'][:160]}")
