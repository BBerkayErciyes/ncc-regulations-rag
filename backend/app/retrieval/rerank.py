"""bge-reranker-v2-m3 on the CPU, as an int8 ONNX model.

The original weights need about 2.3 GB of RAM and disk; the quantized export needs a quarter.
"""

import threading

REPOSITORY = "onnx-community/bge-reranker-v2-m3-ONNX"
REVISION = "6f5ff65298512715a1e669753bc754d2bc8f367b"
MODEL_FILE = "onnx/model_int8.onnx"
MAX_TOKENS = 640
BATCH_SIZE = 4


class RerankerUnavailable(Exception):
    pass


class Reranker:
    """Loads the model on first use, so that other variants do not pay for it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._tokenizer = None

    def _load(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            try:
                import onnxruntime
                from huggingface_hub import hf_hub_download
                from tokenizers import Padding, Tokenizer, Truncation
            except ImportError as exc:
                raise RerankerUnavailable('install the "rerank" extra') from exc
            try:
                tokenizer_path = hf_hub_download(REPOSITORY, "tokenizer.json", revision=REVISION)
                model_path = hf_hub_download(REPOSITORY, MODEL_FILE, revision=REVISION)
            except OSError as exc:
                raise RerankerUnavailable(f"cannot download the reranker: {exc}") from exc
            tokenizer = Tokenizer.from_file(tokenizer_path)
            tokenizer.truncation = Truncation(MAX_TOKENS, strategy="only_second")
            tokenizer.padding = Padding(pad_id=1, pad_token="<pad>")
            self._tokenizer = tokenizer.compile()
            self._session = onnxruntime.InferenceSession(
                model_path, providers=["CPUExecutionProvider"]
            )

    def scores(self, question: str, passages: list[str]) -> list[float]:
        """Relevance between 0 and 1 for each passage."""
        import numpy as np

        self._load()
        # Similar lengths together, so that short passages are not padded to the longest one.
        order = sorted(range(len(passages)), key=lambda index: len(passages[index]))
        scores = [0.0] * len(passages)
        for start in range(0, len(order), BATCH_SIZE):
            batch = order[start : start + BATCH_SIZE]
            encoded = self._tokenizer.encode_batch([(question, passages[i]) for i in batch])
            logits = self._session.run(
                None,
                {
                    "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                },
            )[0].reshape(-1)
            for index, logit in zip(batch, logits, strict=True):
                scores[index] = float(1 / (1 + np.exp(-logit)))
        return scores
