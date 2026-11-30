# MİZAN · Hukuk Kliniği

4857 sayılı İş Kanunu ve 50 dava kararı üzerine kurulu RAG / GraphRAG tabanlı hukuk asistanı
(ODTÜ Hackathon).

## Klasör yapısı

| Yol | İçerik |
|---|---|
| `app/` | FastAPI sunucusu (`server.py`) ve web arayüzü (`static/`) |
| `graphrag/` | Veri işleme (`01`–`08`), retrieval ve değerlendirme betikleri; `data/` altında üretilen veriler |
| `sentetik_dava/` | Sentetik dava hikâyeleri ve veritabanı |
| `docs/` | Sonuç raporları, tasarım notları, şemalar ve görseller |
| `1.5.4857 (1).pdf` | Kaynak kanun metni |
| `dava_hikayeleri.json`, `test_set_son.txt` | Değerlendirme girdileri (betikler bu konumdan okur) |

## Kurulum

```bash
pip install -r requirements.txt
cp .env.example .env   # API anahtarlarını doldurun
python -X utf8 -m uvicorn app.server:app --reload --port 8000
```

## Sonuçlar

Özet için [docs/SONUCLAR_OZET.md](docs/SONUCLAR_OZET.md), ayrıntı için [docs/SONUCLAR.md](docs/SONUCLAR.md).
