import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from django.conf import settings
from onnxruntime import InferenceSession, SessionOptions
from tokenizers import Tokenizer


@lru_cache(maxsize=1)
def encoder():
    root = Path(os.getenv("SEMANTIC_MODEL_DIR", settings.BASE_DIR / "artifacts" / "minilm"))
    tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
    tokenizer.no_truncation()
    options = SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = InferenceSession(str(root / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
    return tokenizer, session


def encode(text):
    tokenizer, session = encoder()
    tokens = tokenizer.encode(text, add_special_tokens=False).ids
    if not tokens:
        return None
    cls = tokenizer.token_to_id("[CLS]")
    sep = tokenizer.token_to_id("[SEP]")
    size = 254
    windows = [[cls, *tokens[i:i + size], sep] for i in range(0, len(tokens), size)]
    vectors = []
    for start in range(0, len(windows), 16):
        batch = windows[start:start + 16]
        width = max(map(len, batch))
        attention = np.array([[1] * len(tokens) + [0] * (width - len(tokens)) for tokens in batch], dtype=np.int64)
        ids = np.array([tokens + [0] * (width - len(tokens)) for tokens in batch], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": attention, "token_type_ids": np.zeros_like(ids)}
        output = session.run(None, {item.name: inputs[item.name] for item in session.get_inputs()})[0]
        pooled = (output * attention[..., None]).sum(axis=1) / attention.sum(axis=1, keepdims=True)
        vectors.extend(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12))
    return np.asarray(np.mean(vectors, axis=0), dtype=np.float32)
