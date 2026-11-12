"""Silero VAD (ONNX, ~2 Mo) : la voix est-elle présente dans ce bloc de 32 ms ?"""
from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parents[2] / "models" / "silero_vad.onnx"
SR, CHUNK, CONTEXT = 16000, 512, 64


class SileroVAD:
    def __init__(self) -> None:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(str(MODEL), opts, providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self) -> None:
        self.state = np.zeros((2, 1, 128), np.float32)
        self.ctx = np.zeros(CONTEXT, np.float32)

    def __call__(self, chunk: np.ndarray) -> float:
        """chunk : 512 échantillons float32 à 16 kHz. Retourne la probabilité de parole."""
        x = np.concatenate([self.ctx, chunk.astype(np.float32)])[None, :]
        out, self.state = self.sess.run(None, {"input": x, "state": self.state, "sr": np.array(SR, np.int64)})
        self.ctx = x[0, -CONTEXT:]
        return float(out[0, 0])
