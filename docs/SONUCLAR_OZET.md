# RAG ve GraphRAG: 4857 İş Kanunu + Dava Kararları

**Veri:** 4857 sayılı Kanun (137 madde) ve 50 dava kararı, tek bilgi grafında (713 düğüm, 1098 kenar).
**Test:** 100 kanun sorusu ve 163 dava sorusu. RAG ve GraphRAG her sorguda aynı sayıda (10) madde getirdi.

## 1. RAG ve GraphRAG farkı (kanun, 100 soru)

| Ölçüm | RAG | GraphRAG | Fark |
|---|---|---|---|
| Cevap doğruluğu | 0.81 | 0.82 | +0.01 |
| Doğru maddeyi bulma | 0.90 | 0.91 | +0.02 |
| Precision | 0.19 | 0.22 | +0.03 |

**Sonuç: genel fark yok.** Güven aralıkları sıfırı içeriyor (doğruluk farkı [-0.05, +0.07]). Tek anlamlı fark precision'da.

## 2. GraphRAG nerede farklı?

| Soru tipi | RAG | GraphRAG |
|---|---|---|
| Tek madde sorusu | 1.00 | 1.00 |
| Atıflı sorular | 0.89 | **0.97** |
| Bölüm ve yapı sorusu | 0.56 | **0.94** |
| Liste ("tüm X maddeleri") | **0.66** | 0.56 |
| Diğer tipler | ≈ eşit | ≈ eşit |

*Değerler doğru maddeyi bulma oranı. GraphRAG yalnızca atıf ve yapı sorularında önde, liste sorularında geride.*

## 3. En büyük kazanç grafdan değil, bağlamdan geldi

Bölüm tablosunu LLM'e yazınca yapı sorularında doğruluk **0.12 → 1.00** oldu. Düz RAG de aynı tablodan yararlanıp 0.12 → 0.75'e çıktı. Yani kazancın büyük kısmı grafın kendisi değil, bağlam mühendisliği.

## 4. Dava RAG'i (50 karar, bge-m3)

| Soru tipi | Doğru davayı ilk 5'te bulma |
|---|---|
| Olay anlatımı | 1.00 |
| Hukuki soru | 0.94 |
| Belirli bilgi (tutar, tarih) | 0.54 |
| **Genel** | **0.84** |

Dev ve test ayrı ölçüldü, sonuçlar aynı (0.84 ve 0.83), yani ayara göre şişmedi.

## 5. Bilinmesi gerekenler

- Test kolay: tek madde sorularında iki sistem de tam skor alıyor.
- Tip başına 7–20 soru var, farklar küçük örnekle okunmalı.
- Kanun tasarımı test setine bakılarak yapıldı, GraphRAG'e hafif iyimser.
- Dava kararları sentetik, gerçek kararlarda skor düşebilir.

## Tek cümle

> Düz RAG kanun sorularında zaten güçlü. GraphRAG atıf ve yapı sorularında iyileştiriyor ama genel doğruluk değişmiyor. Dava kararlarında doğru karara ilk 5'te ulaşma oranı %84. Asıl değer, kanunu ve davaları tek grafta birleştirmek.
