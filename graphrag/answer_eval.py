"""Cevap düzeyinde değerlendirme: RAG@k vs GraphRAG@k (AYNI k).

Her sorgu için: bağlamı getir -> Gemini cevaplar (JSON, atıflı, yetersizse reddeder)
-> hakem Gemini altın maddelerin metnine göre doğru/yanlış der.
Sonuçlar data/answers.jsonl içinde önbelleğe alınır (yarıda kalırsa devam eder).

Kullanım: python -X utf8 graphrag/answer_eval.py [k=10] [limit]
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).parent))
import evaluate as E  # noqa: E402
import retrieve as R  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
ANS_MODEL, JUDGE_MODEL = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"
load_dotenv(ROOT / ".env")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                      http_options=types.HttpOptions(timeout=60_000))  # takılan çağrı olmasın
MADDE = {a["id"]: a for a in json.loads((DATA / "maddeler.json").read_text("utf-8"))}


V2 = len(sys.argv) > 3 and sys.argv[3] == "v2"      # v2: bölüm yapısı + mülga + değişiklik bilgisi bağlamda
BOLUMLER = json.loads((DATA / "bolumler.json").read_text("utf-8"))
BOL = {b["bolum"]: b for b in BOLUMLER}
ICINDEKILER = "KANUN YAPISI (bölümler):\n" + "\n".join(
    f"- {b['bolum']} - {b['ad']}: madde {b['ilk']}-{b['son']}" for b in BOLUMLER)


def baslik(mid):
    a = MADDE[mid]
    ad = {"madde": "Madde", "ek": "Ek Madde", "gecici": "Geçici Madde"}[a["tip"]]
    return f"[{mid}] {ad} {a['no']} - {a['baslik'] or ''}"


def ek_bilgi(mid):
    """v2: maddenin bölümü, mülga durumu ve değişiklik geçmişi."""
    a = MADDE[mid]
    s = []
    if a["bolum"]:
        b = BOL[a["bolum"]]
        s.append(f"Bölüm: {b['bolum']} - {b['ad']} (madde {b['ilk']}-{b['son']})")
    if a["mulga"]:
        s.append("DURUM: MÜLGA (yürürlükten kaldırılmıştır)")
    if a["degisiklikler"]:
        s.append("Değişiklikler: " + "; ".join(
            f"{d['kanun']} sayılı Kanun ({d['tur']}, {d['tarih']})" for d in a["degisiklikler"][:4]))
    return ("\n".join(s) + "\n") if s else ""


def baglam(ids):
    govde = "\n\n".join(
        f"{baslik(m)}\n{ek_bilgi(m) if V2 else ''}{MADDE[m]['metin'][:3500]}" for m in ids)
    return f"{ICINDEKILER}\n\n{govde}" if V2 else govde


def llm(model, prompt, schema):
    for _ in range(8):
        try:
            r = client.models.generate_content(model=model, contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json",
                                                   response_schema=schema, temperature=0))
            return json.loads(r.text)
        except Exception as e:  # 429 / geçici hatalar
            s = str(e)
            if "per day" in s:          # günlük kota doldu: beklemek işe yaramaz
                raise RuntimeError(f"GÜNLÜK KOTA DOLDU ({model}): {s[:200]}")
            geciciler = ("429", "500", "503", "504", "DEADLINE", "imeout", "timed out", "Connect")
            if any(x in s for x in geciciler):
                time.sleep(15)
                continue
            raise
    raise RuntimeError("LLM çağrısı başarısız")


ANS_SCHEMA = {"type": "OBJECT", "properties": {
    "cevap": {"type": "STRING"}, "atif": {"type": "ARRAY", "items": {"type": "STRING"}},
    "yeterli": {"type": "BOOLEAN"}}, "required": ["cevap", "atif", "yeterli"]}
JUDGE_SCHEMA = {"type": "OBJECT", "properties": {
    "dogru": {"type": "BOOLEAN"}, "gerekce": {"type": "STRING"}}, "required": ["dogru", "gerekce"]}


def cevapla(soru, ids):
    p = ("Sen 4857 sayılı İş Kanunu asistanısın. SADECE aşağıdaki madde metinlerine dayanarak "
         "soruyu Türkçe, kısa ve net cevapla. Cevabı dayandırdığın maddelerin kimliklerini "
         "(köşeli parantezdeki, örn. M41, EK2) 'atif' listesine yaz. Bağlam soruyu cevaplamaya "
         "yetmiyorsa veya konu bu kanunda düzenlenmemişse 'yeterli' alanını false yap ve "
         "cevapta bunu belirt; bilgi uydurma.\n\n"
         f"MADDELER:\n{baglam(ids)}\n\nSORU: {soru}")
    if os.environ.get("ANSWER_BACKEND") == "deepseek":
        return deepseek_cevap(p)
    return llm(ANS_MODEL, p, ANS_SCHEMA)


def deepseek_cevap(prompt):
    import httpx
    govde = {"model": "deepseek-chat", "temperature": 0, "response_format": {"type": "json_object"},
             "messages": [{"role": "user", "content": prompt +
                           '\n\nYalnızca şu JSON biçiminde yanıt ver: {"cevap": "...", '
                           '"atif": ["M41", "EK2"], "yeterli": true veya false}'}]}
    for _ in range(8):
        try:
            r = httpx.post("https://api.deepseek.com/chat/completions", json=govde, timeout=90,
                           headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"})
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10)
                continue
            r.raise_for_status()
            j = json.loads(r.json()["choices"][0]["message"]["content"])
            return {"cevap": str(j["cevap"]), "atif": [str(x) for x in j.get("atif", [])],
                    "yeterli": bool(j["yeterli"])}
        except (httpx.TimeoutException, httpx.TransportError):
            time.sleep(10)
    raise RuntimeError("DeepSeek cevap çağrısı başarısız")


def hakem(r, cevap):
    if not r["gold"]:
        ref = ("Bu soru 4857 sayılı Kanunda DÜZENLENMEMİŞ bir konuyu soruyor. Doğru cevap, "
               "kanunda bu konunun düzenlenmediğini/bulunmadığını belirtmektir. Konuyla ilgili "
               "uydurma bir hüküm söyleyen cevap YANLIŞTIR.")
    else:
        g = r["gold"]
        metin = "\n\n".join(f"{baslik(m)}\n{MADDE[m]['metin'][:3500]}" for m in g[:4])
        ref = (f"Doğru cevap şu maddelere dayanır: {', '.join(g)}.\n" +
               (f"Referans madde metinleri:\n{metin}" if len(g) <= 4 else
                f"(Çok maddeli liste sorusu.) Referans maddeler ve başlıkları:\n"
                + "\n".join(baslik(m) for m in g)))
    p = ("Bir hukuk asistanının cevabını değerlendir. Referansa göre cevap esasen DOĞRU mu? "
         "Referansta olmayan, ona aykırı ya da uydurma bilgi veriyorsa veya sorunun asıl "
         "noktasını kaçırıyorsa 'dogru' false olsun. Kelimesi kelimesine eşleşme aranmaz; "
         "liste sorularında cevap referans maddelerin çoğunu kapsıyorsa doğru say.\n\n"
         f"SORU: {r['q']}\n\nREFERANS:\n{ref}\n\nASİSTAN CEVABI: {cevap['cevap']}\n"
         f"(Asistanın dayandığı maddeler: {cevap['atif']}; yeterli bağlam var mı: {cevap['yeterli']})")
    return judge_call(p)


def deepseek_json(prompt):
    import httpx
    anahtar = os.environ["DEEPSEEK_API_KEY"]
    govde = {"model": "deepseek-chat", "temperature": 0, "response_format": {"type": "json_object"},
             "messages": [{"role": "user", "content": prompt +
                           '\n\nYalnızca şu JSON biçiminde yanıt ver: {"dogru": true veya false, "gerekce": "kısa gerekçe"}'}]}
    for _ in range(8):
        try:
            r = httpx.post("https://api.deepseek.com/chat/completions", json=govde, timeout=90,
                           headers={"Authorization": f"Bearer {anahtar}"})
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10)
                continue
            r.raise_for_status()
            j = json.loads(r.json()["choices"][0]["message"]["content"])
            return {"dogru": bool(j["dogru"]), "gerekce": str(j.get("gerekce", ""))}
        except (httpx.TimeoutException, httpx.TransportError):
            time.sleep(10)
    raise RuntimeError("DeepSeek çağrısı başarısız")


def judge_call(p):
    """JUDGE_BACKEND: deepseek | none (puanlama yapma) | (varsayılan) gemini."""
    b = os.environ.get("JUDGE_BACKEND", "gemini")
    if b == "none":
        return {"dogru": None, "gerekce": "puanlanmadı"}
    if b == "deepseek":
        return deepseek_json(p)
    return llm(JUDGE_MODEL, p, JUDGE_SCHEMA)


def calis(args):
    r, v, sistem, k = args
    ids = R.rag(v, k) if sistem == "RAG" else R.graph_rag(v, r["q"], k=k)
    c = cevapla(r["q"], ids)
    h = hakem(r, c)
    return {"id": r["id"], "tip": r["tip"], "sistem": sistem, "k": k, "ids": ids,
            "cevap": c, "hakem": h}


def main():
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    rows = E.load_testset()
    qv = E.query_vectors(rows)
    cache = DATA / ("answers_v2.jsonl" if V2 else "answers.jsonl")
    done = {}
    if cache.exists():
        for ln in cache.read_text("utf-8").splitlines():
            d = json.loads(ln)
            done[(d["id"], d["sistem"], d["k"])] = d
    isler = [(r, v, s, k) for r, v in list(zip(rows, qv))[:limit] for s in ("RAG", "GraphRAG")
             if (r["id"], s, k) not in done]
    print(f"{len(isler)} iş (önbellekte {len(done)})", flush=True)
    with ThreadPoolExecutor(4) as ex, open(cache, "a", encoding="utf-8") as f:
        for i, d in enumerate(ex.map(calis, isler), 1):
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            f.flush()
            if i % 10 == 0:
                print(f"  {i}/{len(isler)}", flush=True)


if __name__ == "__main__":
    main()
