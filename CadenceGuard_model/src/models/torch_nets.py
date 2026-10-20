"""
PyTorch architectures for the deep-learning candidates in the comparison.

All models take the same input shape: (batch, window_size, n_features) - the
scaled 24-hour window of Component B's fused features. Keeping the input
identical across architectures is what makes the comparison a fair test of
the ARCHITECTURE choice, not of who got better-prepared data.

Models are intentionally small (CPU-friendly, per the Component C doc's own
hardware guidance: "CPU training is workable at this data scale").
"""

from __future__ import annotations

import math

import torch
import torch.nn as nn


# ===========================================================================
# Stage 1 - Anomaly Detection (autoencoders)
# ===========================================================================
class CNNLSTMAutoencoder(nn.Module):
    """Current pick. Conv1d reads patterns across sensor channels at each
    timestep; LSTM tracks how those patterns evolve across time. Encodes the
    window to a single bottleneck vector, then reconstructs the full window."""

    def __init__(self, n_features: int, conv_channels: int = 16, hidden: int = 16):
        super().__init__()
        self.conv = nn.Conv1d(n_features, conv_channels, kernel_size=3, padding=1)
        self.act = nn.ReLU()
        self.encoder_lstm = nn.LSTM(conv_channels, hidden, batch_first=True)
        self.decoder_lstm = nn.LSTM(hidden, hidden, batch_first=True)
        self.output_proj = nn.Linear(hidden, n_features)
        self.hidden = hidden

    def forward(self, x):  # x: (batch, seq, n_features)
        seq_len = x.shape[1]
        h = self.act(self.conv(x.transpose(1, 2))).transpose(1, 2)  # (batch, seq, conv_channels)
        _, (h_n, _) = self.encoder_lstm(h)
        bottleneck = h_n[-1]  # (batch, hidden)
        repeated = bottleneck.unsqueeze(1).repeat(1, seq_len, 1)
        decoded, _ = self.decoder_lstm(repeated)
        return self.output_proj(decoded)  # (batch, seq, n_features)


class LSTMAutoencoder(nn.Module):
    """Alternative 1: the same idea with the CNN front-end removed - an
    ablation testing whether cross-channel convolution is actually earning
    its keep, or whether a plain recurrent autoencoder reconstructs just as
    well (this is the architecture from the foundational Malhotra et al.
    paper cited in the literature review)."""

    def __init__(self, n_features: int, hidden: int = 16):
        super().__init__()
        self.encoder_lstm = nn.LSTM(n_features, hidden, batch_first=True)
        self.decoder_lstm = nn.LSTM(hidden, hidden, batch_first=True)
        self.output_proj = nn.Linear(hidden, n_features)

    def forward(self, x):
        seq_len = x.shape[1]
        _, (h_n, _) = self.encoder_lstm(x)
        bottleneck = h_n[-1]
        repeated = bottleneck.unsqueeze(1).repeat(1, seq_len, 1)
        decoded, _ = self.decoder_lstm(repeated)
        return self.output_proj(decoded)


# ===========================================================================
# Stage 2 - Remaining Useful Life (regressors)
# ===========================================================================
class CNNLSTMRegressor(nn.Module):
    """Current pick - same backbone reasoning as Stage 1."""

    def __init__(self, n_features: int, conv_channels: int = 16, hidden: int = 16):
        super().__init__()
        self.conv = nn.Conv1d(n_features, conv_channels, kernel_size=3, padding=1)
        self.act = nn.ReLU()
        self.lstm = nn.LSTM(conv_channels, hidden, batch_first=True)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        h = self.act(self.conv(x.transpose(1, 2))).transpose(1, 2)
        _, (h_n, _) = self.lstm(h)
        return self.head(h_n[-1]).squeeze(-1)


class GRURegressor(nn.Module):
    """Alternative 1: GRU has fewer parameters than LSTM (no separate cell
    state), so it trains faster and needs less data to fit - worth testing
    directly since the literature is split on whether that efficiency costs
    accuracy (one cited paper found GRU underperforms LSTM alone; another
    found a hybrid including GRU beats either alone)."""

    def __init__(self, n_features: int, hidden: int = 16):
        super().__init__()
        self.gru = nn.GRU(n_features, hidden, batch_first=True)
        self.head = nn.Linear(hidden, 1)

    def forward(self, x):
        _, h_n = self.gru(x)
        return self.head(h_n[-1]).squeeze(-1)


class SinusoidalPositionalEncoding(nn.Module):
    def __init__(self, d_model: int, max_len: int = 64):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float32).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model))
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term[: pe[:, 1::2].shape[1]])
        self.register_buffer("pe", pe.unsqueeze(0))

    def forward(self, x):
        return x + self.pe[:, : x.shape[1], :]


class TransformerRegressor(nn.Module):
    """Alternative 2: self-attention weighs distant timesteps directly
    instead of passing information through a chain of recurrent cells. The
    literature review flags that transformers need considerably more
    training data than recurrent networks to show an advantage - this small
    a model, on this small a dataset, is exactly the stress test of that
    claim rather than taking it on faith."""

    def __init__(self, n_features: int, d_model: int = 16, nhead: int = 2, num_layers: int = 1):
        super().__init__()
        self.input_proj = nn.Linear(n_features, d_model)
        self.pos_enc = SinusoidalPositionalEncoding(d_model)
        layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=d_model * 2,
            batch_first=True, dropout=0.1,
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=num_layers)
        self.head = nn.Linear(d_model, 1)

    def forward(self, x):
        h = self.pos_enc(self.input_proj(x))
        h = self.encoder(h)
        pooled = h.mean(dim=1)
        return self.head(pooled).squeeze(-1)


# ===========================================================================
# Stage 3 - Failure-Mode Classification
# ===========================================================================
class CNNLSTMClassifier(nn.Module):
    """Shared CNN-LSTM backbone with a classification head, and an OPTIONAL
    auxiliary RUL regression head. With the RUL head enabled and trained
    jointly, this is the "shared-encoder multi-task" current pick; with it
    disabled, this is the "separate single-task classifier" alternative -
    same backbone capacity either way, so the comparison isolates exactly
    one variable: does sharing the encoder with Stage 2 actually help?"""

    def __init__(self, n_features: int, n_classes: int, conv_channels: int = 16,
                 hidden: int = 16, multitask: bool = True):
        super().__init__()
        self.multitask = multitask
        self.conv = nn.Conv1d(n_features, conv_channels, kernel_size=3, padding=1)
        self.act = nn.ReLU()
        self.lstm = nn.LSTM(conv_channels, hidden, batch_first=True)
        self.classifier_head = nn.Linear(hidden, n_classes)
        self.rul_head = nn.Linear(hidden, 1) if multitask else None

    def forward(self, x):
        h = self.act(self.conv(x.transpose(1, 2))).transpose(1, 2)
        _, (h_n, _) = self.lstm(h)
        bottleneck = h_n[-1]
        class_logits = self.classifier_head(bottleneck)
        rul_pred = self.rul_head(bottleneck).squeeze(-1) if self.multitask else None
        return class_logits, rul_pred


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
