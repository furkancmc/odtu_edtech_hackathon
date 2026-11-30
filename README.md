# MİZAN · Hukuk Kliniği

Hukuk öğrencileri için bir **müvekkil görüşmesi simülasyonu**. Yapay zekâ bir müvekkili canlandırır, öğrenci doğru soruları sorarak olguları ortaya çıkarır, 4857 sayılı İş Kanunu'nda ve emsal kararlarda araştırma yapar, hukuki çözümünü yazar. Çözüm, gerçek mahkeme kararıyla karşılaştırılarak değerlendirilir.

> ⏱️ **ODTÜ EdTech Hackathon projesi olarak 24 saatte geliştirildi.**

![Avukat Masası](docs/gorseller/01-avukat-masasi.png)

## Nasıl çalışır?

![Çözüm akış şeması](docs/gorseller/cozum-akis-semasi-v2.png)

1. **Müvekkil görüşmesi:** Yapay zekâ müvekkil, kritik olguları ancak doğru soru sorulunca açar.
2. **Araştırma:** Öğrenci mevzuatı **GraphRAG** ile (4857 sayılı Kanun), emsal kararları **düz RAG (bge-m3)** ile (50 karar) arar.
3. **Dayanak ve çözüm:** Öğrenci dayanak maddeleri işaretler ve hukuki çözümünü yazar.
4. **Değerlendirme:** Gerçek karar ile karşılaştırılır. Madde isabeti kodla (%40), hukuki analiz LLM ile (%60) puanlanır.

## Ekranlar

### Müvekkil görüşmesi
Öğrenci vaka dosyasını ve zorluk düzeyini seçer. Müvekkil sorulara kendi ağzından yanıt verir. Kritik olgu yakalandığında sayaç ilerler.

![Müvekkil görüşmesi](docs/gorseller/02-musteri-gorusmesi.png)

### Eğitmen paneli
Eğitmen, öğrencinin hangi kritik olguyu hangi soruyla yakaladığını, doğru adımları ve görüşme akışını izler. Gerçek karar yalnızca bu görünümde açılır.

![Eğitmen paneli](docs/gorseller/03-egitmen-paneli.png)

### Bilgi grafı
Kanun maddeleri, hukuki konular ve emsal kararlar arasındaki atıf ve bağlantıları keşfetmek için etkileşimli bir ağ.

![Bilgi grafı](docs/gorseller/04-bilgi-grafi.png)

## Sonuçlar

Ayrıntılar: [docs/SONUCLAR_OZET.md](docs/SONUCLAR_OZET.md) · [docs/SONUCLAR.md](docs/SONUCLAR.md)

| Ölçüm | Değer |
|---|---|
| Bilgi grafı | 713 düğüm, 1098 kenar (137 madde + 50 karar) |
| Bölüm ve yapı sorularında doğru madde (RAG → GraphRAG) | 0.56 → **0.94** |
| Atıflı sorularda doğru madde (RAG → GraphRAG) | 0.89 → **0.97** |
| Doğru emsal kararı ilk 5'te bulma | **%84** |

Genel doğruluk RAG ve GraphRAG'de benzer (0.81 / 0.82). GraphRAG atıf ve yapı sorularında öne geçiyor. Emsal kararlar sentetiktir, gerçek kararlarda skor değişebilir.

## Klasör yapısı

| Yol | İçerik |
|---|---|
| `app/` | FastAPI sunucusu (`server.py`) ve web arayüzü (`static/`) |
| `graphrag/` | Veri işleme (`01`–`08`), retrieval ve değerlendirme betikleri; `data/` altında üretilen veriler |
| `sentetik_dava/` | Sentetik dava hikâyeleri ve veritabanı |
| `docs/` | Sonuç raporları, tasarım notu, şemalar ve ekran görüntüleri |
| `1.5.4857 (1).pdf` | Kaynak kanun metni |
| `dava_hikayeleri.json`, `test_set_son.txt` | Değerlendirme girdileri (betikler bu konumdan okur) |

## Kurulum

```bash
pip install -r requirements.txt
cp .env.example .env        # GEMINI_API_KEY ve DEEPSEEK_API_KEY değerlerini doldurun
python -X utf8 -m uvicorn app.server:app --reload --port 8000
```

Ardından tarayıcıda <http://127.0.0.1:8000> adresini açın.

## Kullanılan teknolojiler

Python · FastAPI · NetworkX · bge-m3 (FlagEmbedding) · Gemini · DeepSeek · vanilla JS arayüz
