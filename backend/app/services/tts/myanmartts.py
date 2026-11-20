"""freococo/MyanmarTTS engine: StableTTS (DiT + flow matching) + Vocos, 44.1 kHz.

Settings follow the model card: Euler solver, classifier-free guidance 3.0. The voice comes
from the model's own CC0 reference clip (samples/sample_0.wav); its mel-spectrogram is
computed once at startup.
"""

import threading
from pathlib import Path

import av
import numpy as np
import torch
from safetensors.torch import load_file

from app.services.tts.base import SpeechSynthesizer
from app.services.tts.myanmartts_model import MelConfig, build_models, text_to_ids

REQUIRED_FILES = ("model_fp16.safetensors", "vocos.pt", "samples/sample_0.wav")


class TTSModelNotFoundError(FileNotFoundError):
    pass


def _load_reference(path: Path, sample_rate: int) -> np.ndarray:
    with av.open(str(path)) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
        frames = [
            out.to_ndarray().reshape(-1)
            for frame in container.decode(audio=0)
            for out in resampler.resample(frame)
        ]
        frames += [out.to_ndarray().reshape(-1) for out in resampler.resample(None)]
    return np.concatenate(frames).astype(np.float32)


class MyanmarTTSEngine(SpeechSynthesizer):
    sample_rate = MelConfig().sample_rate

    def __init__(
        self,
        model_dir: Path,
        *,
        steps: int = 8,
        cfg: float = 3.0,
        length_scale: float = 1.0,
        num_threads: int | None = None,
        seed: int | None = 1234,
    ):
        missing = [f for f in REQUIRED_FILES if not (model_dir / f).is_file()]
        if missing:
            raise TTSModelNotFoundError(
                f"TTS model files missing in {model_dir}: {', '.join(missing)}. "
                "Run `python -m scripts.download_models` in backend/."
            )
        if num_threads:
            torch.set_num_threads(num_threads)

        self.name = f"freococo/{model_dir.name}"
        self.steps = steps
        self.cfg = cfg
        self.length_scale = length_scale
        self._seed = seed
        self._lock = threading.Lock()  # the RNG and model are shared; one synthesis at a time

        # Models are built without random weights and take the loaded tensors as they are
        # (assign=True): no second copy in memory (Phase 8 benchmark).
        tts, vocoder, mel = build_models(empty=True)
        # Published weights are fp16; CPU inference needs float32.
        state = {k: v.float() for k, v in load_file(model_dir / "model_fp16.safetensors").items()}
        tts.load_state_dict(state, strict=True, assign=True)
        del state
        vocoder.load_state_dict(
            torch.load(model_dir / "vocos.pt", map_location="cpu", weights_only=True, mmap=True),
            strict=True,
            assign=True,
        )
        self._tts = tts.eval()
        self._vocoder = vocoder.eval()

        reference = _load_reference(model_dir / "samples/sample_0.wav", self.sample_rate)
        with torch.inference_mode():
            self._ref_mel = mel(torch.from_numpy(reference).unsqueeze(0))

    @torch.inference_mode()
    def synthesize(self, text: str) -> np.ndarray:
        ids = text_to_ids(text)
        if len(ids) <= 1:  # only the blank token: nothing pronounceable
            return np.zeros(0, dtype=np.float32)
        x = torch.tensor([ids], dtype=torch.long)
        with self._lock:
            # A fixed seed makes the same sentence sound the same every time (repeatable).
            generator_state = torch.random.get_rng_state()
            if self._seed is not None:
                torch.manual_seed(self._seed)
            try:
                mel = self._tts.synthesise(
                    x,
                    torch.tensor([x.size(1)]),
                    self.steps,
                    1.0,
                    self._ref_mel,
                    self.length_scale,
                    self.cfg,
                )
                audio = self._vocoder(mel)
            finally:
                torch.random.set_rng_state(generator_state)
        return audio.squeeze(0).numpy().astype(np.float32, copy=False)
