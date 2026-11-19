# ==============================================================================
# Vendored from https://huggingface.co/freococo/myanmar_asr (model.py)
# Revision: e40d48e354f6ee1b8e15e4fc513cfba7d624e80a
# Copyright the freococo/myanmar_asr authors. Licensed under the Apache License 2.0
# (https://www.apache.org/licenses/LICENSE-2.0).
#
# Changes from the original (reviewed 2026-11-18):
# - Removed open-vocab resize support (not needed for inference).
# - load_model() always loads strictly with the checkpoint's own vocab size.
# - Added type hints and docstrings; architecture and parameter names are unchanged,
#   so the published safetensors weights load with strict=True.
# ==============================================================================
"""12-layer Conformer encoder + CTC head (+ attention decoder, loaded but unused)."""

import math
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

D_MODEL = 256
N_HEADS = 4
N_LAYERS = 12
FF_EXPANSION = 4
CONV_KERNEL = 31
DROPOUT = 0.1
DEC_LAYERS = 2
N_MELS = 80

BLANK_ID = 0
UNK_ID = 1


def calc_subsampled_lens(lens: torch.Tensor) -> torch.Tensor:
    """Two Conv2d(k=3, s=2, p=1) layers: floor((floor((L+1)/2)+1)/2)."""
    l1 = torch.div(lens + 1, 2, rounding_mode="floor")
    l2 = torch.div(l1 + 1, 2, rounding_mode="floor")
    return torch.clamp(l2, min=1)


class RoPE(nn.Module):
    def __init__(self, dim: int, base: float = 10000.0):
        super().__init__()
        inv = 1.0 / (base ** (torch.arange(0, dim, 2).float() / dim))
        self.register_buffer("inv_freq", inv)

    @staticmethod
    def _rotate_half(x: torch.Tensor) -> torch.Tensor:
        x1, x2 = x.chunk(2, dim=-1)
        return torch.cat([-x2, x1], dim=-1)

    def forward(self, q: torch.Tensor, k: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        t = torch.arange(q.shape[2], device=q.device, dtype=torch.float32)
        freqs = torch.outer(t, self.inv_freq.float())
        emb = torch.cat([freqs, freqs], dim=-1)
        cos = emb.cos()[None, None, :, :].to(q.dtype)
        sin = emb.sin()[None, None, :, :].to(q.dtype)
        return (
            q * cos + self._rotate_half(q) * sin,
            k * cos + self._rotate_half(k) * sin,
        )


class AttentionWithRoPE(nn.Module):
    def __init__(self, d_model: int, n_heads: int, dropout: float = 0.1):
        super().__init__()
        self.n_heads = n_heads
        self.head_dim = d_model // n_heads
        self.qkv = nn.Linear(d_model, 3 * d_model)
        self.out = nn.Linear(d_model, d_model)
        self.dropout_p = dropout
        self.rope = RoPE(self.head_dim)

    def forward(self, x: torch.Tensor, key_pad_mask: torch.Tensor | None = None) -> torch.Tensor:
        b, t, d = x.shape
        qkv = self.qkv(x).reshape(b, t, 3, self.n_heads, self.head_dim)
        q, k, v = (part.transpose(1, 2) for part in qkv.unbind(dim=2))
        q, k = self.rope(q, k)
        attn_mask = None
        if key_pad_mask is not None:
            attn_mask = (~key_pad_mask)[:, None, None, :].expand(b, 1, t, t)
        out = F.scaled_dot_product_attention(
            q, k, v, attn_mask=attn_mask, dropout_p=self.dropout_p if self.training else 0.0
        )
        return self.out(out.transpose(1, 2).reshape(b, t, d))


class FeedForward(nn.Module):
    def __init__(self, d_model: int, expansion: int = 4, dropout: float = 0.1):
        super().__init__()
        self.fc1 = nn.Linear(d_model, d_model * expansion)
        self.fc2 = nn.Linear(d_model * expansion, d_model)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.dropout(self.fc2(F.silu(self.fc1(x))))


class ConformerConvModule(nn.Module):
    def __init__(self, d_model: int, kernel: int = 31, dropout: float = 0.1):
        super().__init__()
        self.pw1 = nn.Conv1d(d_model, 2 * d_model, 1)
        self.dw = nn.Conv1d(d_model, d_model, kernel, padding=kernel // 2, groups=d_model)
        self.norm = nn.LayerNorm(d_model)
        self.pw2 = nn.Conv1d(d_model, d_model, 1)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x.transpose(1, 2)
        x = F.glu(self.pw1(x), dim=1)
        x = self.dw(x)
        x = self.norm(x.transpose(1, 2)).transpose(1, 2)
        x = self.dropout(self.pw2(F.silu(x)))
        return x.transpose(1, 2)


class ConformerBlock(nn.Module):
    def __init__(self, d_model: int, n_heads: int, ff_exp: int, conv_k: int, dropout: float):
        super().__init__()
        self.ff1 = FeedForward(d_model, ff_exp, dropout)
        self.ff2 = FeedForward(d_model, ff_exp, dropout)
        self.norm_ff1 = nn.LayerNorm(d_model)
        self.norm_ff2 = nn.LayerNorm(d_model)
        self.norm_attn = nn.LayerNorm(d_model)
        self.norm_conv = nn.LayerNorm(d_model)
        self.norm_out = nn.LayerNorm(d_model)
        self.attn = AttentionWithRoPE(d_model, n_heads, dropout)
        self.conv = ConformerConvModule(d_model, conv_k, dropout)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, key_pad_mask: torch.Tensor | None = None) -> torch.Tensor:
        x = x + 0.5 * self.ff1(self.norm_ff1(x))
        x = x + self.attn(self.norm_attn(x), key_pad_mask=key_pad_mask)
        x = x + self.conv(self.norm_conv(x))
        x = x + 0.5 * self.ff2(self.norm_ff2(x))
        return self.norm_out(x)


class ConvSubsampling(nn.Module):
    def __init__(self, n_mels: int, d_model: int):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 32, 3, stride=2, padding=1),
            nn.ReLU(),
            nn.Conv2d(32, 64, 3, stride=2, padding=1),
            nn.ReLU(),
        )
        self.proj = nn.Linear(64 * (n_mels // 4), d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.conv(x.unsqueeze(1))
        b, c, t, f = x.shape
        return self.proj(x.transpose(1, 2).reshape(b, t, c * f))


class AttnDecoder(nn.Module):
    """Present only so the checkpoint loads strictly; not used for CTC inference."""

    def __init__(self, d_model: int, n_heads: int, n_layers: int, vocab_size: int, dropout: float):
        super().__init__()
        self.embed = nn.Embedding(vocab_size, d_model)
        self.pos = nn.Embedding(4096, d_model)
        layer = nn.TransformerDecoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=d_model * 4,
            dropout=dropout,
            batch_first=True,
            norm_first=True,
        )
        self.body = nn.TransformerDecoder(layer, num_layers=n_layers)
        self.fc = nn.Linear(d_model, vocab_size)
        self.d_model = d_model

    def forward(self, tgt_ids: torch.Tensor, memory: torch.Tensor) -> torch.Tensor:
        _, t = tgt_ids.shape
        pos = torch.arange(t, device=tgt_ids.device).unsqueeze(0)
        x = self.embed(tgt_ids) * math.sqrt(self.d_model) + self.pos(pos)
        causal = torch.triu(torch.ones(t, t, device=tgt_ids.device, dtype=torch.bool), 1)
        return self.fc(self.body(x, memory, tgt_mask=causal))


class ConformerASR(nn.Module):
    def __init__(self, vocab_size: int = 2566):
        super().__init__()
        self.frontend = ConvSubsampling(N_MELS, D_MODEL)
        self.blocks = nn.ModuleList(
            [
                ConformerBlock(D_MODEL, N_HEADS, FF_EXPANSION, CONV_KERNEL, DROPOUT)
                for _ in range(N_LAYERS)
            ]
        )
        self.enc_norm = nn.LayerNorm(D_MODEL)
        self.ctc_fc = nn.Linear(D_MODEL, vocab_size)
        self.decoder = AttnDecoder(D_MODEL, N_HEADS, DEC_LAYERS, vocab_size, DROPOUT)

    def encode(
        self, xs: torch.Tensor, ilens: torch.Tensor | None = None
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """xs: (B, T, N_MELS) log-mel features."""
        b, t, _ = xs.shape
        if ilens is None:
            ilens = torch.full((b,), t, dtype=torch.long)
        x = self.frontend(xs)
        sub_t = x.shape[1]
        enc_lens = calc_subsampled_lens(ilens.cpu())
        pad_mask = torch.arange(sub_t, device=x.device).unsqueeze(0) >= enc_lens.unsqueeze(1).to(
            x.device
        )
        for block in self.blocks:
            x = block(x, key_pad_mask=pad_mask)
        return self.enc_norm(x), pad_mask, enc_lens

    def forward(
        self, xs: torch.Tensor, ilens: torch.Tensor | None = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Encoder + CTC head: returns (logits (B, T', V), encoded lengths)."""
        enc_out, _, enc_lens = self.encode(xs, ilens)
        return self.ctc_fc(enc_out), enc_lens


def load_model(weights_path: Path, device: str = "cpu") -> ConformerASR:
    """Load safetensors weights strictly (any architecture mismatch raises)."""
    from safetensors.torch import load_file

    state = load_file(str(weights_path))
    model = ConformerASR(vocab_size=state["ctc_fc.weight"].shape[0])
    model.load_state_dict(state, strict=True)
    model.to(device)
    model.eval()
    return model
