"""Adım 1: 4857 sayılı Kanun PDF'ini madde madde ayrıştırır.

Çıktılar (graphrag/data/):
  maddeler.json : Madde / Ek Madde / Geçici Madde düğümleri + atıf listesi
  bolumler.json : Bölüm düğümleri (ad, madde aralığı)

Kullanım:  python -X utf8 graphrag/01_parse.py
"""
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "1.5.4857 (1).pdf"
OUT = Path(__file__).resolve().parent / "data"

# "Madde 12 -", "Ek Madde 3-", "Geçici Madde 10 –", "Madde 87 (Mülga: ...)"
HEAD = re.compile(r"^(Ek Madde|Geçici Madde|Madde)\s+(\d+)\s*(?:[-–—]|(?=\())")
BOLUM = re.compile(r"^(?:[A-ZÇĞİÖŞÜ]+\s+)?[A-ZÇĞİÖŞÜ]+\s+BÖLÜM\s*$")
ANNOT = re.compile(r"\(([^()]{0,60}?):\s*(\d{1,2}/\d{1,2}/\d{4})\s*-\s*(\d+)/(\d+)\s*md")
TABLO_BASLANGIC = "4857 SAYILI KANUNA EK VE DEĞİŞİKLİK GETİREN MEVZUATIN"

# "63 üncü madde", "42 nci ve 43 üncü maddeleri", "Ek 3 üncü madde"
REF = re.compile(
    r"((?:(?:Ek|Geçici)\s+)?\d+\s*(?:inci|ıncı|nci|ncı|uncu|üncü)?"
    r"(?:\s*(?:,|ve|ile|veya|ila)\s*(?:(?:Ek|Geçici)\s+)?\d+\s*(?:inci|ıncı|nci|ncı|uncu|üncü)?)*)"
    r"\s*(?:Maddesi|maddesi|Maddeleri|maddeleri|maddeler|madde|Madde)",
)
NUM = re.compile(r"(Ek|Geçici)?\s*(\d+)")


def node_id(tip: str, no: int) -> str:
    return {"Madde": f"M{no}", "Ek Madde": f"EK{no}", "Geçici Madde": f"GEC{no}"}[tip]


def is_title(line: str) -> bool:
    s = line.strip()
    return 0 < len(s) <= 70 and s[-1] not in ".;:," and not re.match(r"^(\d|[a-zçğıöşü]\))", s)


def parse() -> tuple[list[dict], list[dict]]:
    doc = pymupdf.open(PDF)
    text = "\n".join(p.get_text() for p in doc)
    text = text.split(TABLO_BASLANGIC)[0]
    lines = text.split("\n")

    arts: list[dict] = []
    bolumler: list[dict] = []
    buf: list[str] = []          # son maddeden bu yana biriken satırlar
    cur: dict | None = None
    cur_bolum: dict | None = None

    def flush_into_cur(extra_lines):
        if cur is not None:
            cur["_lines"].extend(extra_lines)

    for ln in lines:
        m = HEAD.match(ln.strip())
        if not m:
            buf.append(ln)
            continue

        # --- yeni madde başlıyor: buf'ın sonundaki başlık / bölüm satırlarını ayır
        while buf and not buf[-1].strip():
            buf.pop()
        baslik = None
        # Kenar başlığı yoksa son iki satır doğrudan "XXX BÖLÜM" + bölüm adıdır
        if not (len(buf) >= 2 and BOLUM.match(buf[-2].strip())):
            if buf and is_title(buf[-1]):
                baslik = re.sub(r"(?<=\D)\d{1,3}$", "", buf.pop().strip())  # dipnot no
                while buf and not buf[-1].strip():
                    buf.pop()
        # PDF'te "ALTINCI BÖLÜM" satırı metne girmemiş, sadece adı var -> istisna
        if buf and buf[-1].strip() == "İş ve İşçi Bulma":
            buf.append("ALTINCI BÖLÜM")
            buf[-2], buf[-1] = buf[-1], buf[-2]   # [..., "ALTINCI BÖLÜM", "İş ve İşçi Bulma"]
        # bölüm başlığı: "XXX BÖLÜM" + bir sonraki satır (bölüm adı)
        if len(buf) >= 2 and BOLUM.match(buf[-2].strip()):
            bolum_ad = buf.pop().strip()
            bolum_no = buf.pop().strip()
            cur_bolum = {"bolum": bolum_no, "ad": bolum_ad, "maddeler": []}
            bolumler.append(cur_bolum)
        flush_into_cur(buf)
        buf = []

        tip, no = m.group(1), int(m.group(2))
        cur = {
            "id": node_id(tip, no),
            "tip": {"Madde": "madde", "Ek Madde": "ek", "Geçici Madde": "gecici"}[tip],
            "no": no,
            "baslik": baslik,
            "bolum": cur_bolum["bolum"] if cur_bolum and tip == "Madde" else None,
            "_lines": [ln[m.end():].strip()],
        }
        arts.append(cur)
        if cur_bolum and tip == "Madde":
            cur_bolum["maddeler"].append(no)
    flush_into_cur(buf)

    # --- madde gövdelerini sonlandır
    for a in arts:
        body = " ".join(s.strip() for s in a.pop("_lines") if s.strip())
        body = re.sub(r"\s+", " ", body).strip()
        a["metin"] = body
        a["mulga"] = bool(re.match(r"^\(?\s*Mülga\s*[:)]", body))
        a["degisiklikler"] = [
            {"tur": t.strip(), "tarih": d, "kanun": int(k), "md": int(md)}
            for t, d, k, md in ANNOT.findall(body)
        ]
        a["atiflar"] = extract_refs(a)
    return arts, bolumler


def extract_refs(a: dict) -> list[dict]:
    """Maddenin içinden BU kanundaki diğer maddelere atıfları çıkarır."""
    out, seen = [], set()
    body = a["metin"]
    for m in REF.finditer(body):
        ctx = body[max(0, m.start() - 70): m.start()]
        # "4734 sayılı Kamu İhale Kanununun 5 inci maddesi" -> başka kanun, atla
        if re.search(r"sayılı[^.;]{0,60}$", ctx) and not re.search(r"Bu Kanun", ctx):
            continue
        for kind, n in NUM.findall(m.group(1)):
            n = int(n)
            tip = {"Ek": "Ek Madde", "Geçici": "Geçici Madde"}.get(kind, "Madde")
            tid = node_id(tip, n)
            if tid == a["id"] or tid in seen:
                continue
            seen.add(tid)
            etiket = "YAPTIRIM" if (a["tip"] == "madde" and 98 <= a["no"] <= 108) else "ATIF"
            out.append({"hedef": tid, "tur": etiket})
    return out


def main():
    OUT.mkdir(exist_ok=True)
    arts, bolumler = parse()
    for b in bolumler:
        b["ilk"], b["son"] = min(b["maddeler"]), max(b["maddeler"])
    (OUT / "maddeler.json").write_text(json.dumps(arts, ensure_ascii=False, indent=1), "utf-8")
    (OUT / "bolumler.json").write_text(json.dumps(bolumler, ensure_ascii=False, indent=1), "utf-8")

    n_madde = sum(a["tip"] == "madde" for a in arts)
    print(f"toplam düğüm: {len(arts)}  (madde {n_madde}, ek {sum(a['tip']=='ek' for a in arts)}, "
          f"geçici {sum(a['tip']=='gecici' for a in arts)})")
    print("mülga:", [a["id"] for a in arts if a["mulga"]])
    print("başlıksız:", [a["id"] for a in arts if not a["baslik"]])
    print("toplam atıf kenarı:", sum(len(a["atiflar"]) for a in arts))
    for b in bolumler:
        print(f"  {b['bolum']:<20} {b['ad']:<40} {b['ilk']}-{b['son']}")


if __name__ == "__main__":
    main()
