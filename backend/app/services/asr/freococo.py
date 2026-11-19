"""freococo/myanmar_asr engine: log-mel + CMVN features, Conformer-CTC, greedy decoding.

Feature extraction follows the model's preprocessor_config.json and its reference
transcribe.py exactly (16 kHz, n_fft 400, hop 160, 80 mels, log(clamp 1e-5), CMVN).
"""

import json
from pathlib import Path

import numpy as np
import torch
import torchaudio

from app.services.asr.base import SpeechRecognizer
from app.services.asr.freococo_model import BLANK_ID, load_model

REQUIRED_FILES = ("model.safetensors", "vocab.json", "cmvn.json")


class ModelNotFoundError(FileNotFoundError):
    pass


class FreococoASR(SpeechRecognizer):
    sample_rate = 16_000

    def __init__(self, model_dir: Path, *, num_threads: int | None = None):
        missing = [f for f in REQUIRED_FILES if not (model_dir / f).is_file()]
        if missing:
            raise ModelNotFoundError(
                f"ASR model files missing in {model_dir}: {', '.join(missing)}. "
                "Run `python -m scripts.download_models` in backend/."
            )
        if num_threads:
            torch.set_num_threads(num_threads)

        self.name = f"freococo/{model_dir.name}"
        with open(model_dir / "vocab.json", encoding="utf-8") as f:
            token_to_id: dict[str, int] = json.load(f)
        # Drop special tokens such as <blank> and <unk>.
        self._id_to_token = {
            i: t for t, i in token_to_id.items() if not (t.startswith("<") and t.endswith(">"))
        }
        with open(model_dir / "cmvn.json", encoding="utf-8") as f:
            cmvn = json.load(f)
        self._cmvn_mean = torch.tensor(cmvn["mean"], dtype=torch.float32).unsqueeze(-1)
        self._cmvn_std = torch.tensor(cmvn["std"], dtype=torch.float32).unsqueeze(-1)

        self._model = load_model(model_dir / "model.safetensors", device="cpu")
        self._mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=16_000, n_fft=400, win_length=400, hop_length=160, n_mels=80
        )

    @torch.inference_mode()
    def recognize(self, samples: np.ndarray) -> list[str]:
        if samples.size < self.sample_rate // 2:  # < 0.5 s: model output is meaningless
            return []
        wav = torch.from_numpy(np.ascontiguousarray(samples, dtype=np.float32)).unsqueeze(0)
        mel = torch.log(self._mel(wav).clamp(min=1e-5))  # (1, 80, T)
        mel = (mel - self._cmvn_mean) / (self._cmvn_std + 1e-9)
        logits, enc_lens = self._model(mel.transpose(1, 2))  # (1, T', V)
        best = logits.argmax(dim=-1)[0, : int(enc_lens[0])].tolist()

        # CTC greedy decode: collapse repeats, drop blanks.
        tokens: list[str] = []
        prev = -1
        for idx in best:
            if idx != prev and idx != BLANK_ID and (token := self._id_to_token.get(idx)):
                tokens.append(token)
            prev = idx
        return tokens
