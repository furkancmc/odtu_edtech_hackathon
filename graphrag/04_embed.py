"""Adım 4: Her madde için Gemini embedding üretir -> data/emb.npy + data/emb_ids.json

Kullanım: python -X utf8 graphrag/04_embed.py
"""
import json
import os
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"
MODEL = "gemini-embedding-001"
BATCH = 8

load_dotenv(ROOT / ".env")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def madde_metni(a: dict) -> str:
    ad = {"madde": f"Madde {a['no']}", "ek": f"Ek Madde {a['no']}",
          "gecici": f"Geçici Madde {a['no']}"}[a["tip"]]
    return f"{ad} - {a['baslik'] or ''}\n{a['metin']}"[:8000]


def embed_batch(batch: list[str], task: str):
    """Ücretsiz kota (30k token/dk) dolunca 429 gelir: bekleyip yeniden dener."""
    for _ in range(8):
        try:
            return client.models.embed_content(
                model=MODEL, contents=batch,
                config=types.EmbedContentConfig(task_type=task)).embeddings
        except genai.errors.ClientError as e:
            if e.code != 429:
                raise
            print("  kota doldu, 45 sn bekleniyor...", flush=True)
            time.sleep(45)
    raise RuntimeError("embedding kotası aşıldı")


def embed(texts: list[str], task: str) -> np.ndarray:
    out = []
    for i in range(0, len(texts), BATCH):
        out += [e.values for e in embed_batch(texts[i:i + BATCH], task)]
        print(f"  {min(i + BATCH, len(texts))}/{len(texts)}", flush=True)
    v = np.array(out, dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


if __name__ == "__main__":
    maddeler = json.loads((DATA / "maddeler.json").read_text("utf-8"))
    v = embed([madde_metni(a) for a in maddeler], "RETRIEVAL_DOCUMENT")
    np.save(DATA / "emb.npy", v)
    (DATA / "emb_ids.json").write_text(json.dumps([a["id"] for a in maddeler]), "utf-8")
    print("embedding:", v.shape)
