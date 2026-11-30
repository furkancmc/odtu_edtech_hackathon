"""Birleşik indeks (madde + dava parçası) üzerinde bge-m3 hibrit arama."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
DATA = Path(__file__).resolve().parent / "data"

_dense = np.load(DATA / "bge_dense.npy")
_sparse = json.loads((DATA / "bge_sparse.json").read_text("utf-8"))
ITEMS = json.loads((DATA / "bge_items.json").read_text("utf-8"))
UIDS = [i["uid"] for i in ITEMS]
TUR = np.array([i["tur"] for i in ITEMS])
_model = None


def model():
    global _model
    if _model is None:
        import importlib
        emb = importlib.import_module("06_embed_bge") if False else None
        from FlagEmbedding import BGEM3FlagModel
        import torch
        from huggingface_hub import snapshot_download
        yol = snapshot_download("BAAI/bge-m3", local_files_only=True,
                                allow_patterns=["*.json", "*.model", "*.pt", "*.bin", "tokenizer*"])
        _model = BGEM3FlagModel(yol, use_fp16=torch.cuda.is_available())
    return _model


def encode_queries(qs: list[str]):
    out = model().encode(qs, batch_size=16, max_length=512, return_dense=True,
                         return_sparse=True, return_colbert_vecs=False)
    d = np.asarray(out["dense_vecs"], dtype=np.float32)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    s = [{str(k): float(v) for k, v in w.items()} for w in out["lexical_weights"]]
    return d, s


def skorlar(qd, qs):
    dense = _dense @ qd
    sparse = np.array([sum(w * ds.get(t, 0.0) for t, w in qs.items()) for ds in _sparse])
    return dense, sparse


def rrf(*skor_listeleri, k=60):
    sonuc = np.zeros(len(UIDS))
    for s in skor_listeleri:
        sira = np.argsort(-s)
        sonuc[sira] += 1.0 / (k + np.arange(1, len(s) + 1))
    return sonuc


def ara(qd, qs, mod="hibrit", k=10, tur=None):
    """mod: dense | sparse | hibrit. tur: 'madde' | 'dava_chunk' | None (karışık)."""
    dn, sp = skorlar(qd, qs)
    s = {"dense": dn, "sparse": sp, "hibrit": rrf(dn, sp)}[mod].copy()
    if tur:
        s[TUR != tur] = -1e9
    top = np.argsort(-s)[:k]
    return [UIDS[i] for i in top]
