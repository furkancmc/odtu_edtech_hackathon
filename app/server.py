"""Hukuk asistanı arayüzü: FastAPI backend.

Mevzuat  -> graphrag/retrieve.py (Gemini embedding + graf genişletme)
Dava     -> graphrag/retrieve_u.py (bge-m3 dense, belge düzeyi max-toplama)
Chatbot  -> DeepSeek (OpenAI uyumlu API), iki kaynağı bağlam olarak alır

Çalıştırma:  python -X utf8 -m uvicorn app.server:app --reload --port 8000
"""
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
GR = ROOT / "graphrag"
DATA = GR / "data"
STATIC = Path(__file__).resolve().parent / "static"
sys.path.insert(0, str(GR))
load_dotenv(ROOT / ".env")

import retrieve as R  # noqa: E402  (4857 grafı + Gemini embedding)

ds = OpenAI(api_key=os.environ["DEEPSEEK_API_KEY"], base_url="https://api.deepseek.com")
DS_MODEL = "deepseek-chat"

# ---------------------------------------------------------------- veri
MADDE = {a["id"]: a for a in json.loads((DATA / "maddeler.json").read_text("utf-8"))}
BOLUMLER = json.loads((DATA / "bolumler.json").read_text("utf-8"))
DAVALAR = json.loads((DATA / "davalar.json").read_text("utf-8"))
DAVA = {d["id"]: d for d in DAVALAR}
_hik = json.loads((ROOT / "sentetik_dava" / "dava_hikayeleri.json").read_text("utf-8"))
HIKAYE = {f"D{h['id']}": h["dava_hikayesi"] for h in _hik}
CHUNKS = {c["chunk_id"]: c for c in json.loads((DATA / "dava_chunks.json").read_text("utf-8"))}
GRAPH = json.loads((DATA / "graph_unified.json").read_text("utf-8"))


def madde_baslik(mid):
    a = MADDE[mid]
    ad = {"madde": "Madde", "ek": "Ek Madde", "gecici": "Geçici Madde"}[a["tip"]]
    return f"{ad} {a['no']}" + (f" – {a['baslik']}" if a.get("baslik") else "")


# ---------------------------------------------------------------- mevzuat (GraphRAG)
_gem = None


def gemini_query_vec(q: str) -> np.ndarray:
    global _gem
    from google import genai
    from google.genai import types
    if _gem is None:
        _gem = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    e = _gem.models.embed_content(model="gemini-embedding-001", contents=[q],
                                  config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"))
    v = np.array(e.embeddings[0].values, dtype=np.float32)
    return v / np.linalg.norm(v)


def mevzuat_ara(q: str, k: int = 8, mod: str = "graph"):
    v = gemini_query_vec(q)
    seeds = {m: s for m, s in R.vector_search(v, 40)}
    ids = R.graph_rag(v, q, k=k) if mod == "graph" else R.rag(v, k)
    sonuc = []
    for m in ids:
        a = MADDE[m]
        # tohum mu yoksa graf genişletmesiyle mi geldi? (arayüzde rozet olarak gösteriliyor)
        kaynak = "vektör" if m in list(seeds)[:3] else ("graf" if mod == "graph" else "vektör")
        komsu = [h for _, h, d in R._g.out_edges(m, data=True) if d["tur"] in ("ATIF", "YAPTIRIM")]
        sonuc.append({"id": m, "baslik": madde_baslik(m), "bolum": a.get("bolum"),
                      "mulga": a["mulga"], "metin": a["metin"], "skor": round(seeds.get(m, 0.0), 3),
                      "kaynak": kaynak, "atiflar": komsu})
    return sonuc


def alt_graf(ids: list[str]):
    """Getirilen maddeler + aralarındaki ve bir adım komşu kenarlar (sağ paneldeki mini graf)."""
    S = set(ids)
    kenar, dugum = [], set(ids)
    for m in ids:
        for _, h, d in R._g.out_edges(m, data=True):
            if d["tur"] in ("ATIF", "YAPTIRIM", "KONU", "BOLUMDE"):
                kenar.append({"from": m, "to": h, "tur": d["tur"]})
                dugum.add(h)
    nodes = []
    for n in dugum:
        nd = R._g.nodes[n]
        etiket = n if nd["tur"] in ("madde", "ek", "gecici") else nd.get("ad", n)
        nodes.append({"id": n, "label": etiket, "tur": nd["tur"], "secili": n in S})
    return {"nodes": nodes, "edges": kenar}


# ---------------------------------------------------------------- dava RAG
_U = None


def U():
    global _U
    if _U is None:
        import retrieve_u
        _U = retrieve_u
    return _U


def dava_filtre(d, f):
    if f.get("dava_turu") and d["dava_turu"] != f["dava_turu"]:
        return False
    if f.get("karar_yonu") and d["karar_yonu"] != f["karar_yonu"]:
        return False
    if f.get("sehir") and d["sehir"] != f["sehir"]:
        return False
    if f.get("yil") and not d["tarih"].startswith(str(f["yil"])):
        return False
    if f.get("madde") and not any(f["madde"].lower() in m.lower() for m in d["maddeler"]):
        return False
    return True


def dava_ara(q: str, filtre: dict, k: int = 10, haric: str | None = None):
    # haric: görüşmedeki aktif vaka; kendi kararı emsal olarak çıkarsa sonuç sızar
    adaylar = [d for d in DAVALAR if dava_filtre(d, filtre) and d["id"] != haric]
    if not q.strip():
        return [{**dava_ozet(d), "skor": None, "parca": None} for d in adaylar[:k]]
    u = U()
    qd, _ = u.encode_queries([q])
    s = u._dense @ qd[0]
    en_iyi = defaultdict(lambda: (-1e9, None))
    for i, it in enumerate(u.ITEMS):
        if it["tur"] == "dava_chunk" and s[i] > en_iyi[it["ref"]][0]:
            en_iyi[it["ref"]] = (float(s[i]), it["uid"])
    izinli = {d["id"] for d in adaylar}
    sira = sorted((x for x in en_iyi.items() if x[0] in izinli), key=lambda x: -x[1][0])[:k]
    return [{**dava_ozet(DAVA[did]), "skor": round(sk, 3),
             "parca": CHUNKS[uid]["metin"][:400] if uid in CHUNKS else None}
            for did, (sk, uid) in sira]


def dava_ozet(d):
    return {k: d[k] for k in ("id", "dava_turu", "karar_yonu", "maddeler", "ozet", "tarih",
                              "dava_konusu", "sehir")}


# ---------------------------------------------------------------- DeepSeek yardımcıları
def ds_json(prompt: str, temperature: float = 0.4) -> dict:
    r = ds.chat.completions.create(model=DS_MODEL, temperature=temperature,
                                   response_format={"type": "json_object"},
                                   messages=[{"role": "user", "content": prompt}])
    return json.loads(r.choices[0].message.content)


# ---------------------------------------------------------------- müvekkil (rol yapan chatbot)
PROFIL: dict[str, dict] = {}       # dava_id -> müvekkil dosyası (bellek içi önbellek)


def muvekkil_dosyasi(dava_id: str) -> dict:
    """Karar metninden, sonucu ve madde numaralarını İÇERMEYEN bir müvekkil dosyası çıkarır.
    Rol oyunu yalnızca bu dosyayla oynanır, böylece mahkeme sonucu sızmaz."""
    if dava_id in PROFIL:
        return PROFIL[dava_id]
    d = DAVA[dava_id]
    p = ("Aşağıdaki mahkeme kararını oku. Davanın DAVACI tarafını, avukat bürosuna dava açılmadan "
         "ÖNCE danışmaya gelen bir müvekkil olarak canlandırmak için bir müvekkil dosyası hazırla.\n"
         "KESİN KURALLAR:\n"
         "1) Zaman: müvekkil henüz HİÇBİR dava açmadı. İlk derece mahkemesi, istinaf, bilirkişi, "
         "duruşma, karar gibi yargılama süreci hiç yaşanmadı; bunları ve sonucunu ASLA yazma.\n"
         "2) Kanun madde numarası ve hukuki değerlendirme yazma; yalnızca yaşanmış olguları yaz.\n"
         "3) Sayısal olgular (işçi sayısı, kıdem süresi, tarih, tutar, süre) metindekiyle AYNI olsun; "
         "metin '30'dan fazla' diyorsa sen de öyle de, kesin sayı uydurma. Metinde olmayan olay, "
         "çatışma veya kişi EKLEME; bu olgular davanın sonucunu belirler.\n"
         "4) Yalnızca '...' ile gizlenmiş isim, şirket ve yer adları için gerçekçi Türkçe isimler uydur.\n\n"
         f"DAVA TÜRÜ: {d['dava_turu']}\nKARAR METNİ:\n{HIKAYE.get(dava_id, '')[:7000]}\n\n"
         'JSON döndür: {"ad": "...", "yas": 0, "meslek": "...", "karsi_taraf": "...", '
         '"ilk_mesaj": "büroya girince söylediği 2-4 cümle, gündelik dille", '
         '"olaylar": ["kronolojik olgular, müvekkilin bakışıyla"], '
         '"belgeler": ["elindeki/bildiği belgeler"], '
         '"sorulursa_soyler": ["kendiliğinden söylemediği ama doğru soru sorulursa söylediği önemli detaylar"], '
         '"bilmedikleri": ["müvekkilin bilmediği konular"], '
         '"duygu": "ruh hali", "istek": "avukattan ne istiyor"}')
    f = ds_json(p, temperature=0)
    # güvenlik ağı: yargılama sürecine sızan satırları at (sonuç müvekkilde olmamalı)
    sizinti = re.compile(r"mahkeme|istinaf|dava aç|davayı|duruşma|bilirkişi|avukatım|karar ver|hâkim|hakim", re.I)
    for alan in ("olaylar", "belgeler", "sorulursa_soyler", "bilmedikleri"):
        f[alan] = [x for x in f.get(alan, []) if not sizinti.search(str(x))]
    PROFIL[dava_id] = f
    return f


ANAHTAR: dict[str, dict] = {}      # dava_id -> eğitmen anahtarı (kritik olgular + doğru adımlar)


def vaka_anahtari(dava_id: str) -> dict:
    """Gerçek karar + müvekkil dosyasından eğitmen anahtarı. Kritik olgular müvekkil dosyasından
    seçilir (müvekkilin bilmediği bir olgu 'kritik' olamaz, yoksa avukat onu asla bulamaz)."""
    if dava_id in ANAHTAR:
        return ANAHTAR[dava_id]
    d, f = DAVA[dava_id], muvekkil_dosyasi(dava_id)
    p = ("Bir avukatlık eğitimi için eğitmen anahtarı hazırla.\n\n"
         f"GERÇEK KARAR: {d['karar_yonu']} – {d['dava_turu']}\nMADDELER: {', '.join(d['maddeler'])}\n"
         f"ÖZET: {d['ozet']}\n\nMÜVEKKİL DOSYASI:\n{json.dumps(f, ensure_ascii=False)}\n\n"
         "kritik_olgular: Müvekkil dosyasında YER ALAN olgular arasından davanın sonucunu belirleyen, "
         "avukatın görüşmede mutlaka ortaya çıkarması gereken 4-6 olgu.\n"
         "dogru_adimlar: Avukatın atması gereken 5-8 doğru adım. 'gorusme' türü: müvekkile sorması "
         "gereken şeyler (ör. 'Fesih bildiriminin tebliğ tarihini sordu'). 'arastirma' türü: en fazla "
         "3 adım ve YALNIZCA bu sistemde yapılabilenler: mevzuat araması/madde okuma veya emsal karar "
         "araması/karar okuma (ör. 'Hak düşürücü süreye ilişkin mevzuatı araştırdı', 'Benzer işe "
         "iade emsallerini araştırdı'). Kuruma yazı yazmak, belge istemek gibi adımlar YAZMA.\n\n"
         'JSON: {"kritik_olgular": [{"id": "K1", "olgu": "kısa olgu", "neden": "hukuki önemi"}], '
         '"dogru_adimlar": [{"id": "A1", "adim": "...", "tur": "gorusme" veya "arastirma"}]}')
    ANAHTAR[dava_id] = ds_json(p, temperature=0)
    return ANAHTAR[dava_id]


def tur_analizi(dava_id: str, avukat: str, muvekkil: str, bulunan: list[str], atilan: list[str]):
    """Son soru-cevapta hangi kritik olgular ortaya çıktı, hangi doğru adımlar atıldı?"""
    a = vaka_anahtari(dava_id)
    kalan_o = [k for k in a["kritik_olgular"] if k["id"] not in bulunan]
    kalan_a = [x for x in a["dogru_adimlar"] if x["id"] not in atilan and x["tur"] == "gorusme"]
    p = ("Avukat-müvekkil görüşmesinden bir soru-cevap çifti veriliyor.\n\n"
         f"AVUKAT: {avukat}\nMÜVEKKİL: {muvekkil}\n\n"
         f"HENÜZ ORTAYA ÇIKMAMIŞ KRİTİK OLGULAR: {json.dumps(kalan_o, ensure_ascii=False)}\n"
         f"HENÜZ ATILMAMIŞ GÖRÜŞME ADIMLARI: {json.dumps(kalan_a, ensure_ascii=False)}\n\n"
         "Müvekkilin bu cevabında AÇIKÇA ortaya çıkan kritik olguların ve avukatın bu sorusuyla "
         "karşıladığı adımların id'lerini ver. Olgu, ancak müvekkil onun özünü (tarih ise tarihi, "
         "rakam ise rakamı) söylediyse yakalanmış sayılır; 'hatırlamıyorum', 'galiba' gibi belirsiz "
         "ya da eksik ifadeler SAYILMAZ. Adım ise avukatın sorusuna göre değerlendirilir, cevaba "
         "bakılmaz. Emin değilsen ekleme.\n"
         'JSON: {"olgular": ["K1"], "adimlar": ["A2"], "etiket": "avukatın sorusunun 3-6 kelimelik özeti"}')
    r = ds_json(p, temperature=0)
    o_ids = {k["id"] for k in kalan_o}
    a_ids = {x["id"] for x in kalan_a}
    return {"olgular": [k for k in a["kritik_olgular"] if k["id"] in set(r.get("olgular", [])) & o_ids],
            "adimlar": [x for x in a["dogru_adimlar"] if x["id"] in set(r.get("adimlar", [])) & a_ids],
            "etiket": r.get("etiket", "")}


def kisilik(zorluk: str) -> str:
    """Zorluk seviyesine göre müvekkilin görüşmedeki tavrı (sistem promptuna eklenir)."""
    # Ortak sınır: hiçbir seviyede dosyaya AYKIRI olgu söylenmez; zorluk yalnızca ne kadar ve
    # nasıl anlatıldığını değiştirir. Olgu takibi ve değerlendirme dosyaya göre yapılıyor.
    tavir = {
        "kolay": ("- TAVIR (kolay): İşbirlikçi ve düzenlisin. Olayları kronolojik anlatırsın; avukat "
                  "genel bir soru sorsa bile ilgili 'sorulursa söyler' bilgisini kendiliğinden eklersin. "
                  "Belgelerin elinde, tarihleri net hatırlarsın."),
        "orta": ("- TAVIR (orta): Gerçekçi bir müvekkilsin. Sorulana cevap verirsin, fazlasını pek "
                 "anlatmazsın. 'Sorulursa söyler' bilgilerini ancak o konu doğrudan sorulunca söylersin. "
                 "Ara sıra duygusal ya da konudan biraz sapan cümleler kurarsın."),
        "zor": ("- TAVIR (zor): Gergin ve dağınıksın. Lafı dolandırır, önemsiz ayrıntılara takılırsın; "
                "'kazanır mıyım, ne kadar sürer?' diye sık sık sorarsın. Aleyhine olabilecek bilgileri "
                "kendiliğinden söylemezsin; avukat net ve ısrarlı sorarsa söylersin. Tarih ve rakamları "
                "ilk soruda 'şimdi tam aklıma gelmiyor' diye geçiştirirsin; ama YANLIŞ bir tahmin "
                "(başka ay, başka yıl, başka rakam) ASLA söylemezsin. Avukat üstelerse ya da belgeyi "
                "sorarsa dosyadaki doğru bilgiyi verirsin. Yalan söylemek ve dosyaya aykırı olgu "
                "uydurmak yasak; yalnızca geciktirebilir veya saklayabilirsin."),
    }
    return tavir.get(zorluk, tavir["orta"])          # bilinmeyen değer: gerçekçi varsayılan


def muvekkil_promptu(dava_id: str, zorluk: str) -> str:
    f = muvekkil_dosyasi(dava_id)
    return (f"Sen {f['ad']} adında, {f['yas']} yaşında bir {f['meslek']}sın. Bir avukatın bürosuna "
            "hukuki derdin için danışmaya geldin. Karşındaki kişi avukatın.\n\n"
            "KURALLAR:\n"
            "- Hukukçu değilsin: kanun maddesi, içtihat, hukuki terim bilmezsin; gündelik dille konuş.\n"
            "- YALNIZCA aşağıdaki DOSYA'daki olgulara sadık kal. Dosyada olmayan önemli bir olguyu "
            "(tarih, tutar, belge, tanık) UYDURMA; bilmiyorsan 'bilmiyorum' ya da 'hatırlamıyorum' de.\n"
            "- 'Sorulursa söyler' maddelerini kendiliğinden anlatma; avukat o konuyu sorarsa söyle.\n"
            "- Dava henüz açılmadı; sonucunu bilemezsin. 'Kazanır mıyım?' diye sen sorabilirsin.\n"
            "- Kısa ve doğal konuş (genelde 2-5 cümle). Rolden asla çıkma, yapay zekâ olduğunu söyleme.\n"
            f"{kisilik(zorluk)}\n\n"
            f"DOSYA:\n{json.dumps(f, ensure_ascii=False, indent=1)}")


# ---------------------------------------------------------------- API
app = FastAPI(title="MİZAN AI")


class VakaIn(BaseModel):
    dava_id: str
    zorluk: str = "orta"


@app.post("/api/vaka/baslat")
def vaka_baslat(inp: VakaIn):
    if inp.dava_id not in DAVA:
        raise HTTPException(404)
    f = muvekkil_dosyasi(inp.dava_id)
    a = vaka_anahtari(inp.dava_id)
    return {"ad": f["ad"], "ilk_mesaj": f["ilk_mesaj"], "kritik_sayisi": len(a["kritik_olgular"])}


@app.get("/api/vaka/{dava_id}/dosya")
def vaka_dosya(dava_id: str):
    """Eğitmen görünümü: müvekkil dosyası + anahtar + gerçek karar (avukat tarafında gösterilmez)."""
    if dava_id not in DAVA:
        raise HTTPException(404)
    return {"profil": muvekkil_dosyasi(dava_id), "anahtar": vaka_anahtari(dava_id),
            "karar": dava_ozet(DAVA[dava_id])}


class EylemIn(BaseModel):
    vaka: VakaIn
    eylem: str                    # ör. "Mevzuat araması: hak düşürücü süre"
    atilan: list[str] = []


@app.post("/api/vaka/eylem")
def vaka_eylem(inp: EylemIn):
    """Araştırma eylemlerini (arama) 'arastirma' türü doğru adımlarla eşleştirir."""
    a = vaka_anahtari(inp.vaka.dava_id)
    kalan = [x for x in a["dogru_adimlar"] if x["tur"] == "arastirma" and x["id"] not in inp.atilan]
    if not kalan:
        return {"adimlar": []}
    r = ds_json(f"Avukatın yaptığı araştırma: {inp.eylem}\n\nADIMLAR: {json.dumps(kalan, ensure_ascii=False)}\n\n"
                "Bu araştırma hangi adımı karşılıyor? Bir arama genelde EN FAZLA BİR adımı karşılar. "
                "Arama türü (mevzuat/emsal) ve konusu adımla doğrudan örtüşmüyorsa boş bırak.\n"
                'JSON: {"adimlar": ["A3"]}', temperature=0)
    ids = set(r.get("adimlar", [])[:1])               # bir eylem = en çok bir adım
    return {"adimlar": [x for x in kalan if x["id"] in ids]}


class ChatIn(BaseModel):
    vaka: VakaIn
    mesajlar: list[dict]          # [{"role": "user"(avukat)|"assistant"(müvekkil), "content": "..."}]
    bulunan: list[str] = []       # şimdiye kadar yakalanan kritik olgu id'leri
    atilan: list[str] = []        # şimdiye kadar atılan doğru adım id'leri


@app.post("/api/chat")
def chat(inp: ChatIn):
    if inp.vaka.dava_id not in DAVA:
        raise HTTPException(404, "vaka yok")
    msgs = [{"role": "system", "content": muvekkil_promptu(inp.vaka.dava_id, inp.vaka.zorluk)}]
    msgs += inp.mesajlar[-30:]

    def akis():
        cevap = ""
        try:
            for ch in ds.chat.completions.create(model=DS_MODEL, messages=msgs,
                                                 temperature=0.2, stream=True):
                t = ch.choices[0].delta.content if ch.choices else None
                if t:
                    cevap += t
                    yield json.dumps({"tip": "parca", "metin": t}, ensure_ascii=False) + "\n"
            # cevap bitti: bu turda yakalanan kritik olgular / atılan adımlar
            an = tur_analizi(inp.vaka.dava_id, inp.mesajlar[-1]["content"], cevap,
                             inp.bulunan, inp.atilan)
            yield json.dumps({"tip": "analiz", **an}, ensure_ascii=False) + "\n"
        except Exception as e:  # noqa: BLE001
            yield json.dumps({"tip": "hata", "metin": str(e)}, ensure_ascii=False) + "\n"

    return StreamingResponse(akis(), media_type="application/x-ndjson")


class MevzuatIn(BaseModel):
    q: str
    k: int = 8
    mod: str = "graph"


@app.post("/api/mevzuat")
def api_mevzuat(inp: MevzuatIn):
    m = mevzuat_ara(inp.q, inp.k, inp.mod)
    return {"maddeler": m, "graf": alt_graf([x["id"] for x in m])}


class DavaIn(BaseModel):
    q: str = ""
    filtre: dict = {}
    k: int = 10
    haric: str | None = None


@app.post("/api/dava")
def api_dava(inp: DavaIn):
    return {"davalar": dava_ara(inp.q, inp.filtre, inp.k, inp.haric)}


@app.on_event("startup")
def isit():
    """bge-m3'ü arka planda yükle; ilk dava araması 13 sn beklemesin."""
    import threading
    threading.Thread(target=lambda: U().encode_queries(["ısınma"]), daemon=True).start()


@app.get("/api/dava/facets")
def facets():
    say = lambda key: sorted({d[key] for d in DAVALAR})  # noqa: E731
    return {"dava_turu": say("dava_turu"), "karar_yonu": say("karar_yonu"), "sehir": say("sehir"),
            "yil": sorted({d["tarih"][:4] for d in DAVALAR}, reverse=True)}


@app.get("/api/dava/{did}")
def dava_detay(did: str):
    if did not in DAVA:
        raise HTTPException(404)
    return {**DAVA[did], "metin": HIKAYE.get(did, "")}


@app.get("/api/madde/{mid}")
def madde_detay(mid: str):
    if mid not in MADDE:
        raise HTTPException(404)
    return {**MADDE[mid], "baslik_tam": madde_baslik(mid)}


@app.get("/api/graf")
def graf():
    """Birleşik graf (dava parçaları hariç; 381 parça düğümü görseli boğuyor)."""
    nodes = [{"id": n["id"], "tur": n["tur"],
              "label": (n["id"] if n["tur"] in ("madde", "ek", "gecici", "dava") else n.get("ad", n["id"])),
              "ad": n.get("ad") or (madde_baslik(n["id"]) if n["id"] in MADDE else
                                    DAVA[n["id"]]["dava_turu"] if n["id"] in DAVA else n["id"])}
             for n in GRAPH["nodes"] if n["tur"] != "dava_chunk"]
    ok = {n["id"] for n in nodes}
    edges = [{"from": e["source"], "to": e["target"], "tur": e["tur"]}
             for e in GRAPH["edges"] if e["source"] in ok and e["target"] in ok]
    return {"nodes": nodes, "edges": edges}


# ---------------------------------------------------------------- avukatın çözümünü değerlendirme
class CozumIn(BaseModel):
    vaka: VakaIn
    mesajlar: list[dict]
    cozum: str
    dayanaklar: list[str] = []    # avukatın mevzuat panelinde işaretlediği madde id'leri


@app.post("/api/vaka/degerlendir")
def vaka_degerlendir(inp: CozumIn):
    did = inp.vaka.dava_id
    d, f = DAVA[did], muvekkil_dosyasi(did)
    secili = [MADDE[m] for m in dict.fromkeys(inp.dayanaklar) if m in MADDE]
    dayanak = "\n".join(f"- {m['baslik']}: {m['metin'][:600]}" for m in secili) or "(avukat hiçbir madde işaretlemedi)"

    # madde eşleşmesi LLM'e bırakılmaz: yalnızca SEÇİLEN maddeler, kararda uygulanan 4857 maddeleriyle kıyaslanır
    gereken, dis = {}, []
    for ref in d["maddeler"]:
        m = re.match(r"4857 md\. (\d+)", ref)
        if m and f"M{m[1]}" in MADDE: gereken.setdefault(f"M{m[1]}", []).append(ref)
        else: dis.append(ref)                         # başka kanun: sistemde aranamaz, cezalandırılmaz
    sec_ids = [m["id"] for m in secili]
    etiket = lambda mid: f"{MADDE[mid]['baslik']} ({', '.join(gereken[mid])})" if mid in gereken else MADDE[mid]["baslik"]
    dogru = [etiket(m) for m in sec_ids if m in gereken]
    eksik = [etiket(m) for m in gereken if m not in sec_ids]
    isabetsiz = [etiket(m) for m in sec_ids if m not in gereken]
    madde_puan = (max(0, round(100 * len(dogru) / len(gereken)) - 15 * len(isabetsiz)) if gereken else None)
    gorusme = "\n".join(f"{'AVUKAT' if m['role'] == 'user' else 'MÜVEKKİL'}: {m['content']}"
                        for m in inp.mesajlar)
    p = ("Bir avukat adayının müvekkil görüşmesini ve hukuki çözümünü, gerçek mahkeme kararına göre "
         "değerlendir.\n\n"
         f"GERÇEK KARAR: {d['karar_yonu']} – {d['dava_turu']}\nUYGULANAN MADDELER: {', '.join(d['maddeler'])}\n"
         f"KARAR ÖZETİ: {d['ozet']}\n\n"
         f"KRİTİK OLGULAR (eğitmen anahtarı): {json.dumps(vaka_anahtari(did)['kritik_olgular'], ensure_ascii=False)}\n"
         f"MÜVEKKİLİN ANCAK SORULURSA SÖYLEDİĞİ BİLGİLER: {f.get('sorulursa_soyler')}\n\n"
         f"GÖRÜŞME DÖKÜMÜ:\n{gorusme[-12000:]}\n\n"
         f"AVUKATIN DAYANAK OLARAK SEÇTİĞİ MADDELER:\n{dayanak}\n\nAVUKATIN ÇÖZÜMÜ:\n{inp.cozum}\n\n"
         "MADDE KURALI: Madde isabeti ayrıca kodla puanlanıyor. Sen madde puanlamazsın. Çözüm metninde "
         "anılan ama dayanak olarak SEÇİLMEMİŞ maddeleri avukatın lehine SAYMA; hukuki muhakemeyi yalnızca "
         "seçtiği dayanaklar üzerinden kurduğu ölçüde değerlendir. Geri bildirimde madde adı verme.\n\n"
         'JSON döndür: {"analiz_puani": 0-100 tam sayı (sonuç öngörüsü, muhakeme, ispat ve süreler; madde '
         'isabeti hariç), "sonuc_dogru": true/false (davanın kabul/ret yönünü doğru öngördü mü), '
         '"gorusme": {"puan": 0-100, "ortaya_cikan": ["sorularıyla ortaya çıkardığı kritik bilgiler"], '
         '"kacirilan": ["sormadığı için kaçırdığı kritik bilgiler"]}, '
         '"guclu": "...", "eksik": "...", "geri_bildirim": "avukata hitaben kısa geri bildirim"}')
    r = ds_json(p, temperature=0)
    analiz = int(r.get("analiz_puani") or 0)
    puan = round(0.6 * analiz + 0.4 * madde_puan) if madde_puan is not None else analiz
    return {**r, "puan": puan, "analiz_puani": analiz, "madde_puani": madde_puan,
            "dogru_maddeler": dogru, "eksik_maddeler": eksik, "isabetsiz_maddeler": isabetsiz,
            "dis_maddeler": dis, "gercek": dava_ozet(d)}


# ---------------------------------------------------------------- statik
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
