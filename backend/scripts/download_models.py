"""Download pretrained model weights, pinned to reviewed commits.

Usage (from backend/):
    python -m scripts.download_models            # default ASR, TTS and embedding models
    python -m scripts.download_models --all      # also evaluation-only variants

Weights go to backend/models/ (gitignored). Only data files are downloaded; the model code
is vendored and reviewed (app/services/asr/freococo_model.py,
app/services/tts/myanmartts_model.py, app/services/rag/e5_model.py), so no remote code
runs.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import snapshot_download

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"


@dataclass(frozen=True)
class ModelSpec:
    key: str
    repo_id: str
    revision: str  # full commit hash: a repo update can never silently change behaviour
    files: tuple[str, ...]
    default: bool


ASR_FILES = (
    "model.safetensors",
    "vocab.json",
    "cmvn.json",
    "config.json",
    "preprocessor_config.json",
    "example.mp3",
)

TTS_FILES = (
    "model_fp16.safetensors",  # 31M-parameter StableTTS weights (CC0), loaded as float32
    "vocos.pt",  # Vocos vocoder (MIT), plain state dict, loaded with weights_only=True
    "samples/sample_0.wav",  # reference voice clip (CC0) that sets the speaking voice
    "config.json",
    "LICENSE",
    "NOTICE",
)

EMBEDDING_FILES = ("model.safetensors", "tokenizer.json", "config.json", "LICENSE")

MODELS = (
    ModelSpec(
        key="freococo-myanmar_asr",
        repo_id="freococo/myanmar_asr",
        revision="e40d48e354f6ee1b8e15e4fc513cfba7d624e80a",
        files=ASR_FILES,
        default=True,
    ),
    ModelSpec(
        key="freococo-myanmar_asr_google_openslr80",
        repo_id="freococo/myanmar_asr_google_openslr80",
        revision="",  # filled in by --all on first use; see resolve_revision()
        files=ASR_FILES,
        default=False,
    ),
    ModelSpec(
        key="freococo-MyanmarTTS",
        repo_id="freococo/MyanmarTTS",
        revision="462c8b95b7dc50fb4d1cbf18c49642e247c75ec8",
        files=TTS_FILES,
        default=True,
    ),
    ModelSpec(
        key="intfloat-multilingual-e5-small",
        repo_id="intfloat/multilingual-e5-small",
        revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
        files=EMBEDDING_FILES,
        default=True,
    ),
)


def resolve_revision(spec: ModelSpec) -> str:
    if spec.revision:
        return spec.revision
    from huggingface_hub import HfApi

    sha = HfApi().model_info(spec.repo_id).sha
    print(f"  NOTE: {spec.repo_id} has no pinned revision; using current {sha}.")
    print("        Pin it in scripts/download_models.py after reviewing.")
    return sha


def download(spec: ModelSpec) -> Path:
    target = MODELS_DIR / spec.key
    revision = resolve_revision(spec)
    print(f"Downloading {spec.repo_id}@{revision[:10]} -> {target}")
    snapshot_download(
        repo_id=spec.repo_id,
        revision=revision,
        allow_patterns=list(spec.files),
        local_dir=target,
    )
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also download evaluation variants")
    args = parser.parse_args()
    for spec in MODELS:
        if spec.default or args.all:
            download(spec)


if __name__ == "__main__":
    main()
