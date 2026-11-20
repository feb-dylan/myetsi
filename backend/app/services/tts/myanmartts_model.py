# ==============================================================================
# Vendored from the MyanmarTTS release (https://huggingface.co/freococo/MyanmarTTS,
# PyPI `myanmartts` 1.0.2). Weights revision: 462c8b95b7dc50fb4d1cbf18c49642e247c75ec8
#
# Licenses:
# - Model code: adapted from KdaiP/StableTTS (MIT), which builds on Matcha-TTS (MIT),
#   VITS (MIT), GPT-SoVITS (MIT) and Vocos (MIT). MIT notice: permission is granted, free of
#   charge, to deal in the Software without restriction, provided this notice is included.
# - TTS weights and generated audio: CC0 1.0. Vocoder weights (vocos.pt): MIT (KdaiP).
#
# Changes from the original (reviewed 2026-11-19):
# - Inference only: training code, losses, monotonic alignment (numba) and unused
#   alternatives (AttnMelStyleEncoder, FFGAN vocoder) removed.
# - torchdiffeq replaced by a fixed-step Euler loop, identical to torchdiffeq's "euler"
#   method on the same time grid (the model's default solver). No extra dependency.
# - Text frontend, symbol table, configs and both networks merged into this one file.
# - Architecture and parameter names are unchanged, so the published weights load
#   with strict=True.
# No code is downloaded or executed from the network; weights load with
# safetensors / torch.load(weights_only=True).
# ==============================================================================
"""StableTTS (DiT + flow matching) text-to-mel model and Vocos mel-to-wave vocoder."""

import math
import re
from dataclasses import asdict, dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F
import torchaudio

# --- Configuration ----------------------------------------------------------------------


@dataclass(frozen=True)
class MelConfig:
    sample_rate: int = 44100
    n_fft: int = 2048
    win_length: int = 2048
    hop_length: int = 512
    f_min: float = 0.0
    f_max: float | None = None
    pad: int = 768  # (n_fft - hop_length) // 2
    n_mels: int = 128
    center: bool = False
    pad_mode: str = "reflect"
    mel_scale: str = "slaney"


@dataclass(frozen=True)
class ModelConfig:
    hidden_channels: int = 256
    filter_channels: int = 1024
    n_heads: int = 4
    n_enc_layers: int = 3
    n_dec_layers: int = 6
    kernel_size: int = 3
    p_dropout: float = 0.1
    gin_channels: int = 256


@dataclass(frozen=True)
class VocosConfig:
    input_channels: int = 128
    dim: int = 512
    intermediate_dim: int = 1536
    num_layers: int = 8


# --- Text frontend (character level, no G2P) ---------------------------------------------

_PAD = "_"
SYMBOLS: list[str] = (
    [_PAD]
    + list("0123456789")
    + list(".,!?'\"-:;()")
    + [chr(c) for c in range(0x1000, 0x1022) if c != 0x100E]  # consonants (no U+100E)
    + list("ဣဤဥဦဧဩဪ")  # independent vowels
    + list("ါာိီုူေဲံ့း္်ျြွှဿ")  # dependent vowels and signs
    + [chr(c) for c in range(0x1040, 0x104A)]  # Myanmar digits
    + list("၊။၌၍၎၏")  # Myanmar punctuation
    + ["ၤ"]
    + [" "]
)
_SYMBOL_TO_ID = {s: i for i, s in enumerate(SYMBOLS)}

_MYANMAR_RANGES = ((0x1000, 0x109F), (0xAA60, 0xAA7F), (0xA9E0, 0xA9FF))
_ALLOWED_PUNCT = set(".,!?'\"-:;()") | set("၊။၌၍၎၏")


def _is_myanmar(ch: str) -> bool:
    o = ord(ch)
    return any(lo <= o <= hi for lo, hi in _MYANMAR_RANGES)


def clean_burmese(text: str) -> str:
    """Keep Burmese characters, spaces and whitelisted punctuation; drop everything else."""
    out = []
    for ch in text:
        if ch in " \t\n\r":
            out.append(" ")
        elif _is_myanmar(ch) or ch in _ALLOWED_PUNCT:
            out.append(ch)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def text_to_ids(text: str) -> list[int]:
    """Characters -> symbol ids, with a blank (0) between every token, as in training."""
    ids = [_SYMBOL_TO_ID[ch] for ch in clean_burmese(text) if ch in _SYMBOL_TO_ID]
    result = [0] * (len(ids) * 2 + 1)
    result[1::2] = ids
    return result


# --- Audio features ------------------------------------------------------------------------


class LinearSpectrogram(nn.Module):
    def __init__(self, n_fft, win_length, hop_length, pad, center, pad_mode):
        super().__init__()
        self.n_fft = n_fft
        self.win_length = win_length
        self.hop_length = hop_length
        self.pad = pad
        self.center = center
        self.pad_mode = pad_mode
        self.register_buffer("window", torch.hann_window(win_length))

    def forward(self, waveform: torch.Tensor) -> torch.Tensor:
        if waveform.ndim == 3:
            waveform = waveform.squeeze(1)
        waveform = F.pad(waveform.unsqueeze(1), (self.pad, self.pad), self.pad_mode).squeeze(1)
        spec = torch.stft(
            waveform,
            self.n_fft,
            self.hop_length,
            self.win_length,
            self.window,
            self.center,
            self.pad_mode,
            False,
            True,
            True,
        )
        spec = torch.view_as_real(spec)
        return torch.sqrt(spec.pow(2).sum(-1) + 1e-6)


class LogMelSpectrogram(nn.Module):
    def __init__(
        self,
        sample_rate,
        n_fft,
        win_length,
        hop_length,
        f_min,
        f_max,
        pad,
        n_mels,
        center,
        pad_mode,
        mel_scale,
    ):
        super().__init__()
        self.spectrogram = LinearSpectrogram(n_fft, win_length, hop_length, pad, center, pad_mode)
        self.mel_scale = torchaudio.transforms.MelScale(
            n_mels, sample_rate, f_min, f_max, (n_fft // 2) + 1, mel_scale, mel_scale
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.log(torch.clamp(self.mel_scale(self.spectrogram(x)), min=1e-5))


# --- Shared layers -------------------------------------------------------------------------


def sequence_mask(length: torch.Tensor, max_length: int | None = None) -> torch.Tensor:
    if max_length is None:
        max_length = int(length.max())
    x = torch.arange(max_length, dtype=length.dtype, device=length.device)
    return x.unsqueeze(0) < length.unsqueeze(1)


class FFN(nn.Module):
    def __init__(self, in_channels, out_channels, filter_channels, kernel_size, p_dropout=0.0):
        super().__init__()
        self.conv_1 = nn.Conv1d(in_channels, filter_channels, kernel_size, padding=kernel_size // 2)
        self.conv_2 = nn.Conv1d(
            filter_channels, out_channels, kernel_size, padding=kernel_size // 2
        )
        self.drop = nn.Dropout(p_dropout)
        self.act1 = nn.SiLU(inplace=True)

    def forward(self, x, x_mask):
        x = self.conv_1(x * x_mask)
        x = self.act1(x)
        x = self.drop(x)
        x = self.conv_2(x * x_mask)
        return x * x_mask


class RotaryPositionalEmbeddings(nn.Module):
    def __init__(self, d: float, base: int = 10_000):
        super().__init__()
        self.base = base
        self.d = int(d)
        self.cos_cached: torch.Tensor | None = None
        self.sin_cached: torch.Tensor | None = None

    def _build_cache(self, x: torch.Tensor) -> None:
        if self.cos_cached is not None and x.shape[0] <= self.cos_cached.shape[0]:
            return
        seq_len = x.shape[0]
        theta = 1.0 / (self.base ** (torch.arange(0, self.d, 2).float() / self.d)).to(x.device)
        seq_idx = torch.arange(seq_len, device=x.device).float()
        idx_theta = torch.einsum("n,d->nd", seq_idx, theta)
        idx_theta2 = torch.cat([idx_theta, idx_theta], dim=1)
        self.cos_cached = idx_theta2.cos()[:, None, None, :]
        self.sin_cached = idx_theta2.sin()[:, None, None, :]

    def _neg_half(self, x: torch.Tensor) -> torch.Tensor:
        d_2 = self.d // 2
        return torch.cat([-x[:, :, :, d_2:], x[:, :, :, :d_2]], dim=-1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x.permute(2, 0, 1, 3)  # b h t d -> t b h d
        self._build_cache(x)
        assert self.cos_cached is not None and self.sin_cached is not None
        x_rope, x_pass = x[..., : self.d], x[..., self.d :]
        neg_half_x = self._neg_half(x_rope)
        x_rope = (x_rope * self.cos_cached[: x.shape[0]]) + (
            neg_half_x * self.sin_cached[: x.shape[0]]
        )
        return torch.cat((x_rope, x_pass), dim=-1).permute(1, 2, 0, 3)


class MultiHeadAttention(nn.Module):
    def __init__(self, channels, out_channels, n_heads, p_dropout=0.0):
        super().__init__()
        assert channels % n_heads == 0
        self.n_heads = n_heads
        self.p_dropout = p_dropout
        self.k_channels = channels // n_heads
        self.conv_q = nn.Conv1d(channels, channels, 1)
        self.conv_k = nn.Conv1d(channels, channels, 1)
        self.conv_v = nn.Conv1d(channels, channels, 1)
        self.query_rotary_pe = RotaryPositionalEmbeddings(self.k_channels * 0.5)
        self.key_rotary_pe = RotaryPositionalEmbeddings(self.k_channels * 0.5)
        self.conv_o = nn.Conv1d(channels, out_channels, 1)
        self.drop = nn.Dropout(p_dropout)

    def forward(self, x, attn_mask=None):
        q, k, v = self.conv_q(x), self.conv_k(x), self.conv_v(x)
        b, d, t_s, t_t = (*k.size(), q.size(2))
        q = q.view(b, self.n_heads, self.k_channels, t_t).transpose(2, 3)
        k = k.view(b, self.n_heads, self.k_channels, t_s).transpose(2, 3)
        v = v.view(b, self.n_heads, self.k_channels, t_s).transpose(2, 3)
        q = self.query_rotary_pe(q)
        k = self.key_rotary_pe(k)
        out = F.scaled_dot_product_attention(q, k, v, attn_mask=attn_mask, dropout_p=0.0)
        out = out.transpose(2, 3).contiguous().view(b, d, t_t)
        return self.conv_o(out)


class DiTConVBlock(nn.Module):
    """DiT block with adaptive layer norm zero (adaLN-Zero) conditioning."""

    def __init__(
        self, hidden_channels, filter_channels, num_heads, kernel_size=3, p_dropout=0.1, gin=0
    ):
        super().__init__()
        self.norm1 = nn.LayerNorm(hidden_channels, elementwise_affine=False)
        self.attn = MultiHeadAttention(hidden_channels, hidden_channels, num_heads, p_dropout)
        self.norm2 = nn.LayerNorm(hidden_channels, elementwise_affine=False)
        self.mlp = FFN(hidden_channels, hidden_channels, filter_channels, kernel_size, p_dropout)
        self.adaLN_modulation = nn.Sequential(
            nn.Linear(gin, hidden_channels) if gin != hidden_channels else nn.Identity(),
            nn.SiLU(),
            nn.Linear(hidden_channels, 6 * hidden_channels, bias=True),
        )

    @staticmethod
    def modulate(x, shift, scale):
        return x * (1 + scale) + shift

    def forward(self, x, c, x_mask):
        x = x * x_mask
        attn_mask = x_mask.unsqueeze(1) * x_mask.unsqueeze(-1)
        attn_mask = torch.zeros_like(attn_mask).masked_fill(
            attn_mask == 0, -torch.finfo(x.dtype).max
        )
        shift_msa, scale_msa, gate_msa, shift_mlp, scale_mlp, gate_mlp = (
            self.adaLN_modulation(c).unsqueeze(2).chunk(6, dim=1)
        )
        h = self.norm1(x.transpose(1, 2)).transpose(1, 2)
        x = x + gate_msa * self.attn(self.modulate(h, shift_msa, scale_msa), attn_mask) * x_mask
        h = self.norm2(x.transpose(1, 2)).transpose(1, 2)
        x = x + gate_mlp * self.mlp(self.modulate(h, shift_mlp, scale_mlp), x_mask)
        return x


# --- Text encoder, duration predictor, reference encoder ------------------------------------


class TextEncoder(nn.Module):
    def __init__(
        self,
        n_vocab,
        out_channels,
        hidden_channels,
        filter_channels,
        n_heads,
        n_layers,
        kernel_size,
        p_dropout,
        gin_channels,
    ):
        super().__init__()
        self.scale = hidden_channels**0.5
        self.emb = nn.Embedding(n_vocab, hidden_channels)
        self.encoder = nn.ModuleList(
            [
                DiTConVBlock(
                    hidden_channels, filter_channels, n_heads, kernel_size, p_dropout, gin_channels
                )
                for _ in range(n_layers)
            ]
        )
        self.proj = nn.Conv1d(hidden_channels, out_channels, 1)

    def forward(self, x, c, x_lengths):
        x = self.emb(x) * self.scale
        x = x.transpose(1, -1)
        x_mask = sequence_mask(x_lengths, x.size(2)).unsqueeze(1).to(x.dtype)
        for layer in self.encoder:
            x = layer(x, c, x_mask)
        return x, self.proj(x) * x_mask, x_mask


class DurationPredictor(nn.Module):
    def __init__(self, in_channels, filter_channels, kernel_size, p_dropout, gin_channels=0):
        super().__init__()
        self.drop = nn.Dropout(p_dropout)
        self.conv1 = nn.Conv1d(in_channels, filter_channels, kernel_size, padding=kernel_size // 2)
        self.norm1 = nn.LayerNorm(filter_channels)
        self.conv2 = nn.Conv1d(
            filter_channels, filter_channels, kernel_size, padding=kernel_size // 2
        )
        self.norm2 = nn.LayerNorm(filter_channels)
        self.proj = nn.Conv1d(filter_channels, 1, 1)
        self.cond = nn.Conv1d(gin_channels, in_channels, 1)

    def forward(self, x, x_mask, g):
        x = x + self.cond(g.unsqueeze(2))
        x = torch.relu(self.conv1(x * x_mask))
        x = self.drop(self.norm1(x.transpose(1, 2)).transpose(1, 2))
        x = torch.relu(self.conv2(x * x_mask))
        x = self.drop(self.norm2(x.transpose(1, 2)).transpose(1, 2))
        return self.proj(x * x_mask) * x_mask


class Conv1dGLU(nn.Module):
    def __init__(self, in_channels, out_channels, kernel_size, dropout):
        super().__init__()
        self.out_channels = out_channels
        self.conv1 = nn.Conv1d(
            in_channels, 2 * out_channels, kernel_size=kernel_size, padding=kernel_size // 2
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        residual = x
        x1, x2 = torch.split(self.conv1(x), self.out_channels, dim=1)
        return residual + self.dropout(x1 * torch.sigmoid(x2))


class MelStyleEncoder(nn.Module):
    """Speaker/style vector from a reference mel-spectrogram (voice of the reference clip)."""

    def __init__(
        self,
        n_mel_channels=80,
        style_hidden=128,
        style_vector_dim=256,
        style_kernel_size=5,
        style_head=2,
        dropout=0.1,
    ):
        super().__init__()
        self.spectral = nn.Sequential(
            nn.Linear(n_mel_channels, style_hidden),
            nn.Mish(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(style_hidden, style_hidden),
            nn.Mish(inplace=True),
            nn.Dropout(dropout),
        )
        self.temporal = nn.Sequential(
            Conv1dGLU(style_hidden, style_hidden, style_kernel_size, dropout),
            Conv1dGLU(style_hidden, style_hidden, style_kernel_size, dropout),
        )
        self.slf_attn = nn.MultiheadAttention(style_hidden, style_head, dropout, batch_first=True)
        self.fc = nn.Linear(style_hidden, style_vector_dim)

    def forward(self, x):
        x = self.spectral(x.transpose(1, 2))
        x = self.temporal(x.transpose(1, 2)).transpose(1, 2)
        x, _ = self.slf_attn(x, x, x, need_weights=False)
        return torch.mean(self.fc(x), dim=1)


# --- Flow-matching decoder ------------------------------------------------------------------


class FiLMLayer(nn.Module):
    def __init__(self, in_channels, cond_channels):
        super().__init__()
        self.film = nn.Conv1d(cond_channels, in_channels * 2, 1)

    def forward(self, x, c):
        gamma, beta = torch.chunk(self.film(c.unsqueeze(2)), chunks=2, dim=1)
        return gamma * x + beta


class DitWrapper(nn.Module):
    def __init__(
        self, hidden, filter_channels, num_heads, kernel_size, p_dropout, gin, time_channels
    ):
        super().__init__()
        self.time_fusion = FiLMLayer(hidden, time_channels)
        self.block = DiTConVBlock(hidden, filter_channels, num_heads, kernel_size, p_dropout, gin)

    def forward(self, x, c, t, x_mask):
        return self.block(self.time_fusion(x, t) * x_mask, c, x_mask)


class SinusoidalPosEmb(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.dim = dim

    def forward(self, x, scale=1000):
        if x.ndim < 1:
            x = x.unsqueeze(0)
        half_dim = self.dim // 2
        emb = math.log(10000) / (half_dim - 1)
        emb = torch.exp(torch.arange(half_dim, device=x.device).float() * -emb)
        emb = scale * x.unsqueeze(1) * emb.unsqueeze(0)
        return torch.cat((emb.sin(), emb.cos()), dim=-1)


class TimestepEmbedding(nn.Module):
    def __init__(self, in_channels, out_channels, filter_channels):
        super().__init__()
        self.layer = nn.Sequential(
            nn.Linear(in_channels, filter_channels),
            nn.SiLU(inplace=True),
            nn.Linear(filter_channels, out_channels),
        )

    def forward(self, x):
        return self.layer(x)


class Estimator(nn.Module):
    """DiT vector-field estimator (named `Decoder` upstream; parameter names unchanged)."""

    def __init__(
        self,
        noise_channels,
        cond_channels,
        hidden_channels,
        out_channels,
        filter_channels,
        dropout,
        n_layers,
        n_heads,
        kernel_size,
        gin_channels,
    ):
        super().__init__()
        self.time_embeddings = SinusoidalPosEmb(hidden_channels)
        self.time_mlp = TimestepEmbedding(hidden_channels, hidden_channels, filter_channels)
        self.in_proj = nn.Conv1d(hidden_channels + noise_channels, hidden_channels, 1)
        self.blocks = nn.ModuleList(
            [
                DitWrapper(
                    hidden_channels,
                    filter_channels,
                    n_heads,
                    kernel_size,
                    dropout,
                    gin_channels,
                    hidden_channels,
                )
                for _ in range(n_layers)
            ]
        )
        self.final_proj = nn.Conv1d(hidden_channels, out_channels, 1)
        self.cond_proj = nn.Sequential(
            nn.Conv1d(cond_channels, filter_channels, kernel_size, padding=kernel_size // 2),
            nn.SiLU(inplace=True),
            nn.Conv1d(filter_channels, filter_channels, kernel_size, padding=kernel_size // 2),
            nn.SiLU(inplace=True),
            nn.Conv1d(filter_channels, hidden_channels, kernel_size, padding=kernel_size // 2),
        )
        assert n_layers % 2 == 0
        self.n_lsc_layers = n_layers // 2
        self.lsc_layers = nn.ModuleList(
            [
                nn.Conv1d(
                    2 * hidden_channels, hidden_channels, kernel_size, padding=kernel_size // 2
                )
                for _ in range(self.n_lsc_layers)
            ]
        )

    def forward(self, t, x, mask, mu, c):
        t = self.time_mlp(self.time_embeddings(t))
        x = self.in_proj(torch.cat((x, self.cond_proj(mu)), dim=1))
        skips = []
        for idx, block in enumerate(self.blocks):
            if idx < self.n_lsc_layers:
                skips.append(x)
            else:
                x = self.lsc_layers[idx - self.n_lsc_layers](torch.cat((x, skips.pop()), dim=1))
            x = block(x, c, t, mask)
        return self.final_proj(x * mask) * mask


class CFMDecoder(nn.Module):
    def __init__(
        self,
        noise_channels,
        cond_channels,
        hidden_channels,
        out_channels,
        filter_channels,
        n_heads,
        n_layers,
        kernel_size,
        p_dropout,
        gin_channels,
    ):
        super().__init__()
        self.estimator = Estimator(
            noise_channels,
            cond_channels,
            hidden_channels,
            out_channels,
            filter_channels,
            p_dropout,
            n_layers,
            n_heads,
            kernel_size,
            gin_channels,
        )

    def forward(self, mu, mask, n_timesteps, temperature, c, fake_speaker, fake_content, cfg):
        """Fixed-step Euler ODE solve from noise (t=0) to mel (t=1), with classifier-free
        guidance. Same result as torchdiffeq.odeint(method="euler") on this grid."""
        x = torch.randn_like(mu) * temperature
        t_span = torch.linspace(0, 1, n_timesteps + 1, device=mu.device)
        uncond_speaker = fake_speaker.repeat(x.size(0), 1)
        uncond_content = fake_content.repeat(x.size(0), 1, x.size(-1))
        for t0, t1 in zip(t_span[:-1], t_span[1:], strict=True):
            cond = self.estimator(t0, x, mask, mu, c)
            if cfg == 1.0:
                velocity = cond
            else:
                uncond = self.estimator(t0, x, mask, uncond_content, uncond_speaker)
                velocity = uncond + cfg * (cond - uncond)
            x = x + (t1 - t0) * velocity
        return x


def generate_path(duration: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    b, t_x, t_y = mask.shape
    cum_duration = torch.cumsum(duration, 1)
    path = sequence_mask(cum_duration.view(b * t_x), t_y).to(mask.dtype).view(b, t_x, t_y)
    path = path - F.pad(path, [0, 0, 1, 0, 0, 0])[:, :-1]
    return path * mask


class StableTTS(nn.Module):
    def __init__(
        self,
        n_vocab,
        mel_channels,
        hidden_channels,
        filter_channels,
        n_heads,
        n_enc_layers,
        n_dec_layers,
        kernel_size,
        p_dropout,
        gin_channels,
    ):
        super().__init__()
        self.encoder = TextEncoder(
            n_vocab,
            mel_channels,
            hidden_channels,
            filter_channels,
            n_heads,
            n_enc_layers,
            kernel_size,
            p_dropout,
            gin_channels,
        )
        self.ref_encoder = MelStyleEncoder(
            mel_channels, style_vector_dim=gin_channels, style_kernel_size=5, dropout=0.25
        )
        self.dp = DurationPredictor(
            hidden_channels, filter_channels, kernel_size, 0.5, gin_channels
        )
        self.decoder = CFMDecoder(
            mel_channels,
            mel_channels,
            hidden_channels,
            mel_channels,
            filter_channels,
            n_heads,
            n_dec_layers,
            kernel_size,
            p_dropout,
            gin_channels,
        )
        self.fake_speaker = nn.Parameter(torch.zeros(1, gin_channels))
        self.fake_content = nn.Parameter(torch.zeros(1, mel_channels, 1))

    @torch.inference_mode()
    def synthesise(
        self, x, x_lengths, n_timesteps, temperature, ref_mel, length_scale, cfg
    ) -> torch.Tensor:
        """Token ids -> mel-spectrogram (batch, n_mels, frames)."""
        c = self.ref_encoder(ref_mel)
        x, mu_x, x_mask = self.encoder(x, c, x_lengths)
        logw = self.dp(x, x_mask, c)
        w_ceil = torch.ceil(torch.exp(logw) * x_mask) * length_scale
        y_lengths = torch.clamp_min(torch.sum(w_ceil, [1, 2]), 1).long()
        y_max_length = int(y_lengths.max())
        y_mask = sequence_mask(y_lengths, y_max_length).unsqueeze(1).to(x_mask.dtype)
        attn_mask = x_mask.unsqueeze(-1) * y_mask.unsqueeze(2)
        attn = generate_path(w_ceil.squeeze(1), attn_mask.squeeze(1)).unsqueeze(1)
        mu_y = torch.matmul(attn.squeeze(1).transpose(1, 2), mu_x.transpose(1, 2)).transpose(1, 2)
        mel = self.decoder(
            mu_y,
            y_mask,
            n_timesteps,
            temperature,
            c,
            self.fake_speaker,
            self.fake_content,
            cfg,
        )
        return mel[:, :, :y_max_length]


# --- Vocos vocoder --------------------------------------------------------------------------


class ConvNeXtBlock(nn.Module):
    def __init__(self, dim, intermediate_dim, layer_scale_init_value):
        super().__init__()
        self.dwconv = nn.Conv1d(dim, dim, kernel_size=7, padding=3, groups=dim)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.pwconv1 = nn.Linear(dim, intermediate_dim)
        self.act = nn.GELU()
        self.pwconv2 = nn.Linear(intermediate_dim, dim)
        self.gamma = nn.Parameter(layer_scale_init_value * torch.ones(dim))

    def forward(self, x):
        residual = x
        x = self.dwconv(x).transpose(1, 2)
        x = self.pwconv2(self.act(self.pwconv1(self.norm(x))))
        return residual + (self.gamma * x).transpose(1, 2)


class VocosBackbone(nn.Module):
    def __init__(self, input_channels, dim, intermediate_dim, num_layers):
        super().__init__()
        self.embed = nn.Conv1d(input_channels, dim, kernel_size=7, padding=3)
        self.norm = nn.LayerNorm(dim, eps=1e-6)
        self.convnext = nn.ModuleList(
            [ConvNeXtBlock(dim, intermediate_dim, 1 / num_layers) for _ in range(num_layers)]
        )
        self.final_layer_norm = nn.LayerNorm(dim, eps=1e-6)

    def forward(self, x):
        x = self.norm(self.embed(x).transpose(1, 2)).transpose(1, 2)
        for block in self.convnext:
            x = block(x)
        return self.final_layer_norm(x.transpose(1, 2))


class ISTFT(nn.Module):
    """ISTFT with "same" padding (torch.istft only supports center=True with windowing)."""

    def __init__(self, n_fft, hop_length, win_length):
        super().__init__()
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.win_length = win_length
        self.register_buffer("window", torch.hann_window(win_length))

    def forward(self, spec: torch.Tensor) -> torch.Tensor:
        pad = (self.win_length - self.hop_length) // 2
        _, _, frames = spec.shape
        ifft = torch.fft.irfft(spec, self.n_fft, dim=1, norm="backward")
        ifft = ifft * self.window[None, :, None]
        output_size = (frames - 1) * self.hop_length + self.win_length
        y = F.fold(
            ifft,
            output_size=(1, output_size),
            kernel_size=(1, self.win_length),
            stride=(1, self.hop_length),
        )[:, 0, 0, pad:-pad]
        window_sq = self.window.square().expand(1, frames, -1).transpose(1, 2)
        envelope = F.fold(
            window_sq,
            output_size=(1, output_size),
            kernel_size=(1, self.win_length),
            stride=(1, self.hop_length),
        ).squeeze()[pad:-pad]
        return y / envelope.clamp(min=1e-11)


class ISTFTHead(nn.Module):
    def __init__(self, dim, n_fft, hop_length):
        super().__init__()
        self.out = nn.Linear(dim, n_fft + 2)
        self.istft = ISTFT(n_fft=n_fft, hop_length=hop_length, win_length=n_fft)

    def forward(self, x):
        x = self.out(x).transpose(1, 2)
        mag, p = x.chunk(2, dim=1)
        mag = torch.clip(torch.exp(mag), max=1e2)
        return self.istft(mag * (torch.cos(p) + 1j * torch.sin(p)))


class Vocos(nn.Module):
    def __init__(self, vocos_config: VocosConfig, mel_config: MelConfig):
        super().__init__()
        self.backbone = VocosBackbone(**asdict(vocos_config))
        self.head = ISTFTHead(vocos_config.dim, mel_config.n_fft, mel_config.hop_length)

    def forward(self, mel):
        return self.head(self.backbone(mel))


# --- Loading ------------------------------------------------------------------------------


def build_models(*, empty: bool = False) -> tuple[StableTTS, Vocos, LogMelSpectrogram]:
    """`empty=True`: the TTS model and vocoder get no random weights (meta device); load
    real ones with `load_state_dict(..., assign=True)`. Saves memory (Phase 8). The mel
    front end has no weights and is always built normally."""
    mel_config = MelConfig()
    device = torch.device("meta") if empty else torch.device("cpu")
    with device:
        tts = StableTTS(len(SYMBOLS), mel_config.n_mels, **asdict(ModelConfig()))
        vocoder = Vocos(VocosConfig(), mel_config)
    mel = LogMelSpectrogram(**asdict(mel_config))
    return tts, vocoder, mel
