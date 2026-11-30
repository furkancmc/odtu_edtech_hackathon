"""Adım 6: BİRLEŞİK indeks -- kanun maddeleri + dava parçaları, aynı bge-m3 ile.

Çıktılar (data/):
  bge_dense.npy   (N x 1024, L2-normalize)
  bge_sparse.json (N adet {token_id: ağırlık})
  bge_items.json  (N adet {uid, tur: madde|dava_chunk, ref})
Kullanım: python -X utf8 graphrag/06_embed_bge.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from FlagEmbedding import BGEM3FlagModel

DATA = Path(__file__).resolve().parent / "data"
MODEL = "BAAI/bge-m3"


def yerel_yol() -> str:
    """İndirilmiş anlık görüntü klasörü; model adı verilirse FlagEmbedding tüm depoyu (ONNX dahil)
    yeniden indirmeye çalışır, o yüzden doğrudan yerel yolu veriyoruz."""
    from huggingface_hub import snapshot_download
    return snapshot_download(MODEL, local_files_only=True,
                             allow_patterns=["*.json", "*.model", "*.pt", "*.bin", "tokenizer*"])


def yukle():
    return BGEM3FlagModel(yerel_yol(), use_fp16=torch.cuda.is_available())


def encode(model, texts, max_len=2048, bs=8):
    out = model.encode(texts, batch_size=bs, max_length=max_len,
                       return_dense=True, return_sparse=True, return_colbert_vecs=False)
    dense = np.asarray(out["dense_vecs"], dtype=np.float32)
    dense /= np.linalg.norm(dense, axis=1, keepdims=True)
    sparse = [{str(k): float(v) for k, v in w.items()} for w in out["lexical_weights"]]
    return dense, sparse


def madde_metni(a: dict) -> str:
    ad = {"madde": f"Madde {a['no']}", "ek": f"Ek Madde {a['no']}",
          "gecici": f"Geçici Madde {a['no']}"}[a["tip"]]
    return f"{ad} - {a['baslik'] or ''}\n{a['metin']}"


if __name__ == "__main__":
    maddeler = json.loads((DATA / "maddeler.json").read_text("utf-8"))
    chunks = json.loads((DATA / "dava_chunks.json").read_text("utf-8"))
    items = ([{"uid": a["id"], "tur": "madde", "ref": a["id"]} for a in maddeler] +
             [{"uid": c["chunk_id"], "tur": "dava_chunk", "ref": c["doc_id"]} for c in chunks])
    texts = ([madde_metni(a) for a in maddeler] +
             [f"{c['onek']}\n{c['metin']}" for c in chunks])
    print(f"{len(texts)} metin (madde {len(maddeler)} + dava parçası {len(chunks)}), "
          f"cuda={torch.cuda.is_available()}", flush=True)
    m = yukle()
    dense, sparse = encode(m, texts, max_len=4096 if len(sys.argv) > 1 else 2048)
    np.save(DATA / "bge_dense.npy", dense)
    (DATA / "bge_sparse.json").write_text(json.dumps(sparse), "utf-8")
    (DATA / "bge_items.json").write_text(json.dumps(items, ensure_ascii=False), "utf-8")
    print("dense:", dense.shape, "| sparse ort. token:", sum(len(s) for s in sparse) // len(sparse))
