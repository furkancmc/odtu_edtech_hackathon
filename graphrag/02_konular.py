"""Adım 2: Konu düğümleri (aggregation sorguları için).

Her konu, bir veya birkaç regex deseniyle tanımlanır. Bir madde; başlığında
ya da metninde desen geçiyorsa o konuya BAĞLANIR (madde -> konu kenarı).
Mülga maddeler konuya katılmaz (metinleri boş olduğundan zaten eşleşmez).

Çıktı: graphrag/data/konular.json   {konu_adi: [madde_id, ...]}
Kullanım: python -X utf8 graphrag/02_konular.py
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

KONULAR: dict[str, list[str]] = {
    # Örnek (hazır): Q071 "tüm idari para cezası maddeleri"
    "idari_para_cezasi": [r"idari para cezası"],

    # Desenler kanun metninden türetildi; test setinin altın listelerine bakılmadı.
    "yillik_izin": [r"yıllık ücretli izin"],
    "yonetmelik": [r"yönetmelik"],
    "fesih": [r"fesih", r"iş sözleşmesinin (?:sona|bildirim)", r"işe iade"],
    "ucret_kesintisi": [r"kesinti", r"ücret kesme", r"haczedil", r"mahsup"],
    "analik": [r"analık", r"doğum", r"emzirme|süt izni", r"gebe|hamile"],
    "fazla_calisma": [r"fazla çalışma", r"fazla sürelerle"],
    "is_kurumu": [r"Türkiye İş Kurumu"],
    "isveren_vekili": [r"işveren vekil"],
    "alt_isveren": [r"alt işveren"],
    "engelli_calistirma": [r"engelli"],
}


def assign(maddeler: list[dict]) -> dict[str, list[str]]:
    sonuc: dict[str, list[str]] = {k: [] for k in KONULAR}
    for a in maddeler:
        if a["mulga"]:
            continue
        hedef = f"{a['baslik'] or ''} {a['metin']}"
        for konu, desenler in KONULAR.items():
            if any(re.search(d, hedef, re.I) for d in desenler):
                sonuc[konu].append(a["id"])
    return sonuc


if __name__ == "__main__":
    maddeler = json.loads((DATA / "maddeler.json").read_text("utf-8"))
    sonuc = assign(maddeler)
    (DATA / "konular.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), "utf-8")
    for k, v in sonuc.items():
        print(f"{k:<22} {len(v):>3} madde: {', '.join(v)}")
