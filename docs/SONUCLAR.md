# 4857 İş Kanunu ve Dava Kararları: RAG ve GraphRAG Sonuçları

## 1. Sistem özeti

| Bileşen | Kanun (4857) | Dava kararları |
|---|---|---|
| Kaynak | 4857 sayılı İş Kanunu (PDF, 2026 güncel) | 50 gerekçeli karar (sentetik) |
| Birim | 137 düğüm: 122 madde + 3 Ek + 12 Geçici | 381 parça (künye, istinaf, gerekçe, hüküm) |
| Embedding | Gemini `gemini-embedding-001` (3072 boyut) | BAAI `bge-m3` (1024 boyut, yerel GPU) |
| Graf | 9 bölüm, atıf (90) ve yaptırım (34) kenarı, 11 konu düğümü, değiştiren kanun düğümleri | Dava, dava türü, atıf yapılan madde düğümleri |
| Cevap | Gemini `3.5-flash-lite` | aynı |
| Hakem | DeepSeek (cevap modelinden bağımsız) | aynı |

**Birleşik graf:** kanun ve davalar aynı grafta, 713 düğüm ve 1098 kenar. Başka kanunların maddeleri (TBK, TMK…) ortak "dış madde" düğümleri; örneğin `TMK 166` üç davayı birbirine bağlıyor. 4857'ye köprü yalnızca 4 işe iade davası (D1–D4) üzerinden.

**GraphRAG yöntemi:** en benzer 3 madde tohum alınır. Sonra atıf komşuları (giden ve gelen), ortak konu üyeleri ve bölümün ilk/son maddesi eklenir.

## 2. Kanun test seti (100 sorgu, 8 tip)

baseline 20, crossref 15, multihop 20, entity 15, aggregation 10, structural 8, comparison 7, distractor 5.

### 2.1 Genel skor (RAG ve GraphRAG, AYNI k = 10)

| Ölçüm | RAG | GraphRAG | Fark | %95 güven aralığı |
|---|---|---|---|---|
| **Cevap doğruluğu** (n=100) | **0.81** | **0.82** | +0.01 | [−0.05, +0.07] |
| Retrieval recall (n=96) | 0.895 | 0.911 | +0.016 | [−0.029, +0.063] |
| Retrieval tam isabet | 0.812 | 0.792 | −0.021 | [−0.104, +0.062] |
| Retrieval precision | 0.189 | 0.222 | +0.034 | [+0.007, +0.060] |
| Atıf recall (cevapta) | 0.75 | 0.73 | | |
| Yanlış ret (cevaplanabilir soruda) | 0.08 | 0.08 | | |
| Doğru ret (distractor, n=4) | 1.00 | 1.00 | | |

**Sonuç:** Genel doğrulukta anlamlı fark yok. Tek istatistiksel olarak anlamlı bulgu precision'daki küçük artış. Eşleştirilmiş karşılaştırmada GraphRAG 6, RAG 4 soruda tek başına doğru, 90 soruda ikisi aynı.

### 2.2 Tip bazında

| Tip (n) | Retrieval recall RAG | Retrieval recall Graph | Cevap doğruluğu RAG | Cevap doğruluğu Graph |
|---|---|---|---|---|
| baseline (20) | 1.00 | 1.00 | 1.00 | 1.00 |
| crossref (15) | 0.89 | **0.97** | 1.00 | 1.00 |
| multihop (20) | 0.97 | 0.94 | 0.85 | 0.90 |
| entity (15) | 0.94 | 0.89 | 0.87 | 0.87 |
| aggregation (10) | 0.66 | 0.56 | 0.30 | 0.30 |
| structural (8) | 0.56 | **0.94** | 0.12 | 0.12 |
| comparison (7) | 1.00 | 0.95 | 1.00 | 1.00 |
| distractor (5) | n/a | n/a | 1.00 | 1.00 |

GraphRAG yalnızca **crossref** (atıflı sorular) ve **structural** (bölüm/yapı) sorularında retrieval'da önde. Aggregation ("tüm X maddeleri") ikisinde de zayıf.

### 2.3 Bağlam düzeltmesi: bölüm tablosunu LLM'e vermek (35 soru, 066–100)

Aynı cevap ve hakem modeliyle (DeepSeek), yalnızca bağlam farklı.
v2, bağlama bölüm tablosu, madde başına bölüm, mülga durumu ve değişiklik geçmişini ekler.

| Tip | Sistem | v1 | v2 | Fark |
|---|---|---|---|---|
| structural (8) | GraphRAG | 0.12 | **1.00** | +0.88 |
| structural (8) | RAG | 0.12 | 0.75 | +0.62 |
| aggregation (10) | ikisi | 0.30 / 0.40 | 0.30 / 0.40 | 0.00 |
| **Tümü (35)** | GraphRAG / RAG | 0.57 / 0.63 | 0.74 / 0.77 | +0.17 / +0.14 |

**Yorum:** Structural kazancının neredeyse tamamı bölüm tablosunu bağlama yazmaktan geliyor ve düz RAG de aynı tablodan yararlanıyor. Bu bir graf üstünlüğü değil, bağlam mühendisliği kazancı.

### 2.4 Embedding karşılaştırması (kanun maddeleri, k=10, recall)

| Model | Recall | Tam isabet |
|---|---|---|
| **Gemini embedding** | **0.89** | **0.81** |
| bge-m3 dense | 0.85 | 0.74 |
| bge-m3 sparse | 0.75 | 0.61 |
| bge-m3 hibrit (RRF) | 0.80 | 0.70 |

Kanun ve davaları aynı indekse koyunca kanun sorgularında yaklaşık %14–15 slota dava parçası giriyor ve recall ~0.03 düşüyor. Birleşik indekste sorgu yönlendirmesi (kanun/dava) önerilir.

## 3. Dava RAG'i

**Test seti:** 163 soru, belge bazlı bölünmüş (tek numaralı belgeler dev, çift numaralılar test, tasarım dev'e göre ayarlanmadı).
Soru tipleri: olay 50, hukuki 50, olgu 50, kategori 9, distractor 4. Sorular `ozet` alanı verilmeden karar metninden üretildi.

### 3.1 bge-m3 dense, belge düzeyi (parça skorlarının max-toplaması)

| Tip (n) | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|
| olay (50) | 0.94 | 0.98 | 1.00 | 0.96 |
| hukuki (50) | 0.88 | 0.92 | 0.94 | 0.91 |
| olgu (50) | 0.38 | 0.46 | 0.54 | 0.46 |
| kategori (9) | 0.54 | 0.96 | 1.00 | 1.00 |
| benzeri olmayan (108) | 0.75 | 0.78 | 0.81 | 0.78 |
| benzer davası olan (42) | 0.69 | 0.81 | 0.86 | 0.76 |
| **GENEL (159)** | **0.72** | **0.80** | **0.84** | **0.79** |

### 3.2 Dev ve test tutarlılığı

| Bölme | n | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|
| Dev | 82 | 0.71 | 0.80 | 0.84 | 0.79 |
| Test | 77 | 0.73 | 0.79 | 0.83 | 0.79 |

### 3.3 Yöntem karşılaştırması (genel)

| Yöntem | R@1 | R@5 | MRR |
|---|---|---|---|
| **dense** | **0.72** | **0.84** | **0.79** |
| sparse | 0.66 | 0.79 | 0.74 |
| hibrit (dense + sparse, RRF) | 0.68 | 0.82 | 0.76 |

Dava ve kanun aynı indekste de dava sorguları aynı sonucu veriyor (kanun maddeleri dava sıralamasını bozmuyor).

## 4. Sınırlılıklar (dürüst notlar)

1. **Hold-out yok (kanun):** Konu listesi, bölüm kuralı ve `cap` değerleri bu test setine bakılarak tasarlandı. Sayılar GraphRAG lehine hafif iyimser.
2. **Test kolay:** Hit rate neredeyse her tipte 1.00, baseline tavanda. Sorular büyük olasılıkla madde metinlerinden üretildi.
3. **Küçük örnek:** Tip başına 7–20 soru, tek bir soru 5–14 puan oynatıyor. Güven aralıkları sıfırı içeriyor.
4. **Dava olgu soruları:** Bir kısmı belgeyi tek başına tanımlamıyor ("hangi tarihte oy birliğiyle verildi?" gibi), bu yüzden düşük skor retrieval hatasından çok soru kalitesinden gelebilir (hipotez, doğrulanmadı).
5. **Sentetik davalar:** Şablon dilli ve ayırt edici, gerçek kararlarda skor daha düşük olabilir.
6. **Hakem:** DeepSeek ve Gemini hakemleri 200 cevabın %96'sında aynı kararı verdi. Ablasyonda (2.3) cevap ve hakem aynı model, mutlak doğruluk yerine v1/v2 farkı okunmalı.
7. **4857 ile dava köprüsü:** Yalnızca 4 işe iade davası kanun maddelerine bağlanıyor. Birleşik (kanun+dava) uçtan uca soru testi yapılmadı.

## 5. Sunum için tek cümlelik özet

> Doğrudan kanun sorularında düz RAG zaten güçlü (doğruluk 0.81). GraphRAG atıflı ve yapısal sorularda retrieval'ı iyileştiriyor, genel doğrulukta ise fark yok (0.82). Dava kararlarında bge-m3 ile belge düzeyinde R@5 = 0.84 (olay/hukuki sorularda ≈ 0.95+). Asıl katma değer, kanunu ve dava kararlarını tek bilgi grafında birleştirmek.

## 6. Yeniden üretme (dosyalar)

```
graphrag/01_parse.py          PDF -> madde ayrıştırma
graphrag/02_konular.py        konu düğümleri
graphrag/03_graph.py          4857 grafı
graphrag/04_embed.py          Gemini embedding (kanun)
graphrag/05_dava_parse.py     50 davayı parçalama
graphrag/06_embed_bge.py      birleşik bge-m3 indeksi
graphrag/07_graph_unified.py  kanun + dava birleşik graf
graphrag/08_dava_questions.py dava soru seti (dev/test)
graphrag/final_skor.py        RAG vs GraphRAG (k=10) retrieval
graphrag/answer_eval.py       cevap düzeyi değerlendirme
graphrag/rejudge.py           tek hakemle (DeepSeek) puanlama
graphrag/ablasyon_baglam.py   bağlam ablasyonu (v1/v2)
graphrag/eval_dava.py         dava retrieval değerlendirmesi
```
