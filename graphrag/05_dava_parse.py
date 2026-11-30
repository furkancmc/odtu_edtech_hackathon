"""Adım 5: 50 dava kararını ayrıştırır ve bölüm bazlı parçalar.

Girdi : dava_hikayeleri.json
Çıktı : data/davalar.json      (belge düzeyi: künye alanları + metadata + atıf maddeleri)
        data/dava_chunks.json  (parçalar: kunye / istinaf / gerekce / hukum)
Kullanım: python -X utf8 graphrag/05_dava_parse.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"

IST = re.compile(r"İstinaf sebepleri\s*:")
GER = re.compile(r"DELİLLERİN DEĞERLENDİRİLMESİ VE GEREKÇE\s*:")
HUK = re.compile(r"H\s*Ü\s*K\s*Ü\s*M\s*:")
MAXC = 1200          # gerekçe parçası hedef uzunluğu (karakter, ~300-400 token)


def alan(metin: str, ad: str) -> str | None:
    m = re.search(rf"{ad}\s*:\s*(.+)", metin)
    return m.group(1).strip() if m else None


def kunye(metin: str, bas: str) -> dict:
    mah = re.search(r"((?:\d+\.\s*)?(?:HUKUK|CEZA|İDARİ DAVA|VERGİ DAVA)\s*DAİRESİ)", bas)
    sehir = re.search(r"\n(İSTANBUL|ANKARA|İZMİR|BURSA|ANTALYA|ADANA|KONYA|[A-ZÇĞİÖŞÜ]{4,})\nBÖLGE", bas)
    return {
        "dosya_no": alan(bas, "DOSYA NO"), "karar_no": alan(bas, "KARAR NO"),
        "dava_konusu": alan(bas, "DAVANIN KONUSU"),
        "ilk_derece": alan(bas, "MAHKEMESİ"), "karar_tarihi": alan(bas, "KARAR TARİHİ"),
        "daire": mah.group(1) if mah else None, "sehir": sehir.group(1) if sehir else None,
    }


def paragraf_parcala(metin: str, maxc: int = MAXC) -> list[str]:
    """Paragraf sınırlarını koruyarak ~maxc karakterlik parçalar; uzun paragraf cümle sınırından bölünür."""
    parag = [p.strip() for p in metin.split("\n") if p.strip()]
    birimler = []
    for p in parag:
        if len(p) <= maxc:
            birimler.append(p)
            continue
        cum = re.split(r"(?<=[.;])\s+", p)
        cur = ""
        for c in cum:
            if cur and len(cur) + len(c) > maxc:
                birimler.append(cur)
                cur = c
            else:
                cur = f"{cur} {c}".strip()
        if cur:
            birimler.append(cur)
    out, cur = [], ""
    for b in birimler:
        if cur and len(cur) + len(b) > maxc:
            out.append(cur)
            cur = b
        else:
            cur = f"{cur}\n{b}".strip()
    if cur:
        out.append(cur)
    return out


def parse():
    ham = json.loads((ROOT / "dava_hikayeleri.json").read_text("utf-8"))
    davalar, chunks = [], []
    for x in ham:
        did, t = f"D{x['id']}", x["dava_hikayesi"]
        mi, mg, mh = IST.search(t), GER.search(t), HUK.search(t)
        assert mi and mg and mh and mi.start() < mg.start() < mh.start(), did
        bolumler = {
            "kunye": t[:mi.start()].strip(),
            "istinaf": t[mi.end():mg.start()].strip(),
            "gerekce": t[mg.end():mh.start()].strip(),
            "hukum": t[mh.end():].strip(),
        }
        k = kunye(t, bolumler["kunye"])
        davalar.append({"id": did, "no": x["id"], "dava_turu": x["dava_turu"],
                        "karar_yonu": x["karar_yonu"], "maddeler": x["maddeler"],
                        "ozet": x["ozet"], "tarih": x["tarih"], **k,
                        "uzunluk": len(t)})
        # her parçanın başına bağlam öneki (parça tek başına anlam taşısın)
        onek = (f"[{did} | {x['dava_turu']} | Karar: {x['karar_yonu']} | "
                f"Maddeler: {', '.join(x['maddeler'])}]")
        sira = 0
        for bolum in ("kunye", "istinaf", "gerekce", "hukum"):
            for parca in paragraf_parcala(bolumler[bolum]):
                sira += 1
                chunks.append({"chunk_id": f"{did}#{sira:02d}", "doc_id": did, "bolum": bolum,
                               "onek": onek, "metin": parca})
    return davalar, chunks


if __name__ == "__main__":
    davalar, chunks = parse()
    (DATA / "davalar.json").write_text(json.dumps(davalar, ensure_ascii=False, indent=1), "utf-8")
    (DATA / "dava_chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, indent=1), "utf-8")
    from collections import Counter
    L = [len(c["onek"]) + len(c["metin"]) for c in chunks]
    print(f"{len(davalar)} dava, {len(chunks)} parça; parça uzunluğu min/ort/maks: "
          f"{min(L)}/{sum(L)//len(L)}/{max(L)}")
    print("bölüm dağılımı:", dict(Counter(c["bolum"] for c in chunks)))
    print("künye boş alan sayısı:", {k: sum(d[k] is None for d in davalar)
          for k in ("dosya_no", "karar_no", "dava_konusu", "karar_tarihi", "daire", "sehir")})
