"""Adım 8: Dava soru seti üretimi (dev/test belge bazlı bölünmüş).

 - olay / hukuki / olgu : Gemini, ÖZET VERİLMEDEN, karar metninden (belge başına 3)
 - kategori             : graftan programatik (altın cevap kesin)
 - distractor           : elle yazılmış, korpusta geçmediği doğrulanır
Bölme: tek numaralı belgeler -> dev, çift numaralı belgeler -> test (kategori sorularında
       ilk altın belgenin numarasına göre).
Çıktı: data/dava_testset.jsonl     Kullanım: python -X utf8 graphrag/08_dava_questions.py
"""
import json
import os
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
MODEL = "gemini-3.5-flash-lite"
load_dotenv(ROOT / ".env")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                      http_options=types.HttpOptions(timeout=90_000))

SCHEMA = {"type": "OBJECT", "properties": {"sorular": {"type": "ARRAY", "items": {
    "type": "OBJECT", "properties": {
        "tip": {"type": "STRING"}, "soru": {"type": "STRING"}, "cevap": {"type": "STRING"},
        "kaynak_bolum": {"type": "STRING"}},
    "required": ["tip", "soru", "cevap", "kaynak_bolum"]}}}, "required": ["sorular"]}

DISTRACTOR = [
    "Hırsızlık suçundan verilen hapis cezasının ertelenmesine ilişkin bir karar var mı?",
    "Gümrük kaçakçılığı nedeniyle uygulanan idari para cezasının iptali davasında ne karar verilmiş?",
    "Seçim kuruluna yapılan itiraz üzerine verilmiş bir karar bulunuyor mu?",
    "Anayasa Mahkemesine bireysel başvuru sonucunda hak ihlali bulunan bir dava var mı?",
    "Rekabet Kurulunun verdiği para cezasının iptali istenen bir davadan bahseder misin?",
    "Askeri disiplin mahkemesince verilen bir karar içeren dosya var mı?",
]


def llm(prompt):
    for _ in range(8):
        try:
            r = client.models.generate_content(model=MODEL, contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json",
                                                   response_schema=SCHEMA, temperature=0.4))
            return json.loads(r.text)
        except Exception as e:
            s = str(e)
            if "per day" in s:
                raise RuntimeError("günlük kota doldu: " + s[:150])
            if any(x in s for x in ("429", "500", "503", "504", "DEADLINE", "imeout", "Connect")):
                time.sleep(15)
                continue
            raise
    raise RuntimeError("LLM başarısız")


def doc_sorular(d, bol):
    metin = (f"KÜNYE:\n{bol['kunye']}\n\nİSTİNAF SEBEPLERİ:\n{bol['istinaf'][:2500]}\n\n"
             f"GEREKÇE:\n{bol['gerekce'][:6000]}\n\nHÜKÜM:\n{bol['hukum'][:2000]}")
    p = ("Aşağıdaki mahkeme kararını okuyup, bu karar için bir arama sisteminin (RAG) "
         "test edileceği 3 soru yaz. Sorular Türkçe ve gerçek bir kullanıcının yazacağı "
         "doğallıkta olsun.\n"
         "1) tip='olay': kullanıcı yaşadığı olayı kendi cümleleriyle anlatıp 'mahkemeler böyle bir "
         "olayda ne karar vermiş / hangi karar uygun?' diye sorar.\n"
         "2) tip='hukuki': kararın hukuki gerekçesine dair bir soru (örn. neden reddedildi/kabul "
         "edildi, hangi koşul arandı).\n"
         "3) tip='olgu': kararda geçen belirli bir bilgiyi (tutar, süre, tarih, hükmedilen şey) sorar.\n"
         "KURALLAR: Soruda dosya no, karar no, taraf/şirket adı, dava türünün resmî adı ve kararın "
         "başlığındaki ifadeler AYNEN geçmesin; olayı ayırt edici somut ayrıntılarla (ama farklı "
         "kelimelerle) tarif et ki yalnızca bu karar uygun düşsün. 'cevap' alanına kararın "
         "gerçek cevabını 1-2 cümleyle yaz. 'kaynak_bolum': cevabın bulunduğu bölüm "
         "(kunye|istinaf|gerekce|hukum).\n\nKARAR:\n" + metin)
    return llm(p)["sorular"]


def main():
    sys.path.insert(0, str(Path(__file__).parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location("dp", Path(__file__).parent / "05_dava_parse.py")
    dp = importlib.util.module_from_spec(spec); spec.loader.exec_module(dp)
    import json as _j
    ham = _j.loads((ROOT / "dava_hikayeleri.json").read_text("utf-8"))
    davalar = {d["id"]: d for d in _j.loads((DATA / "davalar.json").read_text("utf-8"))}

    def bolumle(t):
        mi, mg, mh = dp.IST.search(t), dp.GER.search(t), dp.HUK.search(t)
        return {"kunye": t[:mi.start()].strip(), "istinaf": t[mi.end():mg.start()].strip(),
                "gerekce": t[mg.end():mh.start()].strip(), "hukum": t[mh.end():].strip()}

    def is_(x):
        did = f"D{x['id']}"
        return did, doc_sorular(davalar[did], bolumle(x["dava_hikayesi"]))

    out = []
    with ThreadPoolExecutor(3) as ex:
        for did, qs in ex.map(is_, ham):
            for q in qs[:3]:
                out.append({"tip": q["tip"], "q": q["soru"], "gold_docs": [did],
                            "gold_bolum": q["kaynak_bolum"], "gold_cevap": q["cevap"]})
            print(did, len(qs), flush=True)

    # --- benzer-dava işareti: aynı dava türü veya ortak atıf maddesi olan başka belge var mı
    atif = defaultdict(set)
    for d in davalar.values():
        for m in d["maddeler"]:
            atif[re.sub(r"/.*$", "", m)].add(d["id"])
    tur = defaultdict(set)
    for d in davalar.values():
        tur[d["dava_turu"]].add(d["id"])
    for q in out:
        d = davalar[q["gold_docs"][0]]
        kardes = (tur[d["dava_turu"]] | set().union(*[atif[re.sub(r"/.*$", "", m)] for m in d["maddeler"]])) - {d["id"]}
        q["benzer_dava"] = sorted(kardes)

    # --- kategori soruları (graftan programatik)
    for madde, docs in sorted(atif.items()):
        if len(docs) >= 2:
            kanun, no = madde.split(" md. ")
            out.append({"tip": "kategori", "q": f"{kanun} {no}. maddesine dayanılarak karar verilen davalar hangileridir?",
                        "gold_docs": sorted(docs, key=lambda x: int(x[1:])), "gold_bolum": None, "gold_cevap": None,
                        "benzer_dava": []})
    ise_iade = sorted((d["id"] for d in davalar.values() if d["dava_turu"] == "İşe İade" and d["karar_yonu"] == "KABUL"),
                      key=lambda x: int(x[1:]))
    out.append({"tip": "kategori", "q": "İşe iade davalarının hangilerinde işçinin talebi kabul edilmiştir?",
                "gold_docs": ise_iade, "gold_bolum": None, "gold_cevap": None, "benzer_dava": []})
    ret = sorted((d["id"] for d in davalar.values() if d["karar_yonu"] == "RET" and d["dava_turu"].startswith("Tüketici")),
                 key=lambda x: int(x[1:]))
    if ret:
        out.append({"tip": "kategori", "q": "Tüketici davalarından hangileri reddedilmiştir?",
                    "gold_docs": ret, "gold_bolum": None, "gold_cevap": None, "benzer_dava": []})

    # --- distractor: korpusta geçmediği doğrulanır
    korpus = " ".join(x["dava_hikayesi"] for x in ham).lower()
    for q in DISTRACTOR:
        anahtar = re.findall(r"\w{6,}", q.lower())[0][:6]
        if anahtar not in korpus:
            out.append({"tip": "distractor", "q": q, "gold_docs": [], "gold_bolum": None,
                        "gold_cevap": None, "benzer_dava": []})
        else:
            print("distractor atıldı (korpusta geçiyor):", q)

    # --- bölme + numaralandırma
    for i, q in enumerate(out, 1):
        q["qid"] = f"DQ{i:03d}"
        ilk = int(q["gold_docs"][0][1:]) if q["gold_docs"] else i
        q["split"] = "dev" if ilk % 2 == 1 else "test"
    with open(DATA / "dava_testset.jsonl", "w", encoding="utf-8") as f:
        for q in out:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    from collections import Counter
    print("toplam:", len(out), dict(Counter((q["tip"], q["split"]) for q in out)))


main()
