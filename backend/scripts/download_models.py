"""Download pretrained model weights, pinned to reviewed commits.

Usage (from backend/):
    python -m scripts.download_models            # default ASR model only
    python -m scripts.download_models --all      # also evaluation-only variants

Weights go to backend/models/ (gitignored). Only data files are downloaded; the model
code is vendored and reviewed in app/services/asr/freococo_model.py, so no remote code runs.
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
