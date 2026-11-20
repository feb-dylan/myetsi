# ==============================================================================
# Minimal BERT encoder for intfloat/multilingual-e5-small
# (https://huggingface.co/intfloat/multilingual-e5-small, MIT License).
# Weights revision: 614241f622f53c4eeff9890bdc4f31cfecc418b3
#
# Written for this project (reviewed 2026-11-19) instead of depending on the large
# `transformers` library: the standard BERT architecture from config.json (12 layers,
# hidden 384, 12 heads, GELU, absolute positions, LayerNorm eps 1e-12). Parameter names
# match the published safetensors file, which loads with strict=True (pooler unused).
# Output checked against transformers' BertModel (max abs difference < 1e-4).
# No code is downloaded or executed from the network.
# ==============================================================================
"""BERT encoder + mean pooling, as the e5 model card prescribes."""

import math
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F
from safetensors.torch import load_file

HIDDEN = 384
LAYERS = 12
HEADS = 12
INTERMEDIATE = 1536
VOCAB = 250_037
MAX_POSITIONS = 512
EPS = 1e-12


class Embeddings(nn.Module):
    def __init__(self):
        super().__init__()
        self.word_embeddings = nn.Embedding(VOCAB, HIDDEN)
        self.position_embeddings = nn.Embedding(MAX_POSITIONS, HIDDEN)
        self.token_type_embeddings = nn.Embedding(2, HIDDEN)
        self.LayerNorm = nn.LayerNorm(HIDDEN, eps=EPS)
        self.register_buffer("position_ids", torch.arange(MAX_POSITIONS).unsqueeze(0))

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        positions = self.position_ids[:, : input_ids.size(1)]
        x = (
            self.word_embeddings(input_ids)
            + self.position_embeddings(positions)
            + self.token_type_embeddings(torch.zeros_like(input_ids))
        )
        return self.LayerNorm(x)


class SelfAttention(nn.Module):
    def __init__(self):
        super().__init__()
        self.query = nn.Linear(HIDDEN, HIDDEN)
        self.key = nn.Linear(HIDDEN, HIDDEN)
        self.value = nn.Linear(HIDDEN, HIDDEN)

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        b, t, _ = x.shape
        head = HIDDEN // HEADS

        def split(y: torch.Tensor) -> torch.Tensor:
            return y.view(b, t, HEADS, head).transpose(1, 2)

        q, k, v = split(self.query(x)), split(self.key(x)), split(self.value(x))
        scores = q @ k.transpose(-1, -2) / math.sqrt(head) + mask
        out = F.softmax(scores, dim=-1) @ v
        return out.transpose(1, 2).reshape(b, t, HIDDEN)


class DenseNorm(nn.Module):
    def __init__(self, in_features: int):
        super().__init__()
        self.dense = nn.Linear(in_features, HIDDEN)
        self.LayerNorm = nn.LayerNorm(HIDDEN, eps=EPS)

    def forward(self, x: torch.Tensor, residual: torch.Tensor) -> torch.Tensor:
        return self.LayerNorm(self.dense(x) + residual)


class Attention(nn.Module):
    def __init__(self):
        super().__init__()
        self.self = SelfAttention()
        self.output = DenseNorm(HIDDEN)

    def forward(self, x, mask):
        return self.output(self.self(x, mask), x)


class Intermediate(nn.Module):
    def __init__(self):
        super().__init__()
        self.dense = nn.Linear(HIDDEN, INTERMEDIATE)

    def forward(self, x):
        return F.gelu(self.dense(x))


class Layer(nn.Module):
    def __init__(self):
        super().__init__()
        self.attention = Attention()
        self.intermediate = Intermediate()
        self.output = DenseNorm(INTERMEDIATE)

    def forward(self, x, mask):
        x = self.attention(x, mask)
        return self.output(self.intermediate(x), x)


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.layer = nn.ModuleList([Layer() for _ in range(LAYERS)])

    def forward(self, x, mask):
        for layer in self.layer:
            x = layer(x, mask)
        return x


class Pooler(nn.Module):
    """Present in the checkpoint; e5 uses mean pooling instead, so it is never called."""

    def __init__(self):
        super().__init__()
        self.dense = nn.Linear(HIDDEN, HIDDEN)


class BertEncoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.embeddings = Embeddings()
        self.encoder = Encoder()
        self.pooler = Pooler()

    @torch.inference_mode()
    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        """Token ids (batch, tokens) -> last hidden states (batch, tokens, 384)."""
        additive = (1.0 - attention_mask[:, None, None, :].float()) * torch.finfo(torch.float32).min
        return self.encoder(self.embeddings(input_ids), additive)


def mean_pool(hidden: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    mask = attention_mask.unsqueeze(-1).float()
    return (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)


def load_encoder(weights: Path) -> BertEncoder:
    """Build the model without random weights (meta device) and use the loaded tensors
    directly (assign=True) instead of copying them. safetensors memory-maps the file, so the
    250k-token word table (384 MB) is read from disk only where used: about +80 MB resident
    instead of +455 MB (Phase 8 benchmark), with identical outputs."""
    state = load_file(weights)
    with torch.device("meta"):
        model = BertEncoder()
    model.load_state_dict(state, strict=True, assign=True)
    return model.eval()
