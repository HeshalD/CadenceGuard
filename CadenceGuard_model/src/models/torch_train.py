"""
Shared training/inference utilities for every PyTorch model in the
comparison, so training loop bugs can't quietly favour one architecture
over another - every model goes through the exact same early-stopping,
batching, and timing code.
"""

from __future__ import annotations

import time

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from .. import config
from .torch_nets import count_parameters

torch.manual_seed(config.RANDOM_STATE)

# RUL targets are scaled to roughly [0, 1] by dividing by this constant,
# purely for training stability (large raw targets destabilise early
# training with a default learning rate) - predictions are multiplied back
# before any metric is computed, so reported RMSE/MAE are always in days.
RUL_SCALE = 90.0


def _device():
    return torch.device("cpu")


def train_autoencoder(model: nn.Module, X_train: np.ndarray, X_val: np.ndarray,
                       epochs: int = config.TORCH_EPOCHS, patience: int = config.TORCH_PATIENCE,
                       batch_size: int = config.TORCH_BATCH_SIZE, lr: float = config.TORCH_LR,
                       verbose: bool = True) -> dict:
    device = _device()
    model.to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    train_ds = TensorDataset(torch.from_numpy(X_train))
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    X_val_t = torch.from_numpy(X_val).to(device)

    best_val = float("inf")
    best_state = None
    patience_left = patience
    history = {"train_loss": [], "val_loss": []}
    t0 = time.time()

    for epoch in range(epochs):
        model.train()
        epoch_losses = []
        for (xb,) in train_dl:
            xb = xb.to(device)
            opt.zero_grad()
            recon = model(xb)
            loss = loss_fn(recon, xb)
            loss.backward()
            opt.step()
            epoch_losses.append(loss.item())

        model.eval()
        with torch.no_grad():
            val_recon = model(X_val_t)
            val_loss = loss_fn(val_recon, X_val_t).item()

        history["train_loss"].append(float(np.mean(epoch_losses)))
        history["val_loss"].append(val_loss)

        if val_loss < best_val - 1e-5:
            best_val = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience_left = patience
        else:
            patience_left -= 1
            if patience_left <= 0:
                if verbose:
                    print(f"    early stopping at epoch {epoch + 1} (best val_loss={best_val:.5f})")
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    training_time = time.time() - t0

    return {
        "model": model, "history": history, "training_time_seconds": training_time,
        "n_parameters": count_parameters(model), "epochs_run": len(history["train_loss"]),
        "best_val_loss": best_val,
    }


def train_regressor(model: nn.Module, X_train: np.ndarray, y_train: np.ndarray,
                     X_val: np.ndarray, y_val: np.ndarray,
                     epochs: int = config.TORCH_EPOCHS, patience: int = config.TORCH_PATIENCE,
                     batch_size: int = config.TORCH_BATCH_SIZE, lr: float = config.TORCH_LR,
                     verbose: bool = True) -> dict:
    device = _device()
    model.to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.MSELoss()

    y_train_scaled = (y_train / RUL_SCALE).astype(np.float32)
    y_val_scaled = (y_val / RUL_SCALE).astype(np.float32)

    train_ds = TensorDataset(torch.from_numpy(X_train), torch.from_numpy(y_train_scaled))
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    X_val_t = torch.from_numpy(X_val).to(device)
    y_val_t = torch.from_numpy(y_val_scaled).to(device)

    best_val = float("inf")
    best_state = None
    patience_left = patience
    history = {"train_loss": [], "val_loss": []}
    t0 = time.time()

    for epoch in range(epochs):
        model.train()
        epoch_losses = []
        for xb, yb in train_dl:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            epoch_losses.append(loss.item())

        model.eval()
        with torch.no_grad():
            val_pred = model(X_val_t)
            val_loss = loss_fn(val_pred, y_val_t).item()

        history["train_loss"].append(float(np.mean(epoch_losses)))
        history["val_loss"].append(val_loss)

        if val_loss < best_val - 1e-6:
            best_val = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience_left = patience
        else:
            patience_left -= 1
            if patience_left <= 0:
                if verbose:
                    print(f"    early stopping at epoch {epoch + 1} (best val_loss={best_val:.5f})")
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    training_time = time.time() - t0

    return {
        "model": model, "history": history, "training_time_seconds": training_time,
        "n_parameters": count_parameters(model), "epochs_run": len(history["train_loss"]),
        "best_val_loss": best_val,
    }


def train_classifier(model: nn.Module, X_train: np.ndarray, y_train_idx: np.ndarray,
                      X_val: np.ndarray, y_val_idx: np.ndarray,
                      y_train_rul: np.ndarray | None = None, y_val_rul: np.ndarray | None = None,
                      rul_loss_weight: float = 0.3,
                      epochs: int = config.TORCH_EPOCHS, patience: int = config.TORCH_PATIENCE,
                      batch_size: int = config.TORCH_BATCH_SIZE, lr: float = config.TORCH_LR,
                      verbose: bool = True) -> dict:
    """Trains CNNLSTMClassifier. If model.multitask is True, y_train_rul /
    y_val_rul must be provided and the RUL head is trained jointly with a
    weighted auxiliary loss."""
    device = _device()
    model.to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    ce_loss = nn.CrossEntropyLoss()
    mse_loss = nn.MSELoss()

    tensors = [torch.from_numpy(X_train), torch.from_numpy(y_train_idx)]
    if model.multitask:
        tensors.append(torch.from_numpy((y_train_rul / RUL_SCALE).astype(np.float32)))
    train_dl = DataLoader(TensorDataset(*tensors), batch_size=batch_size, shuffle=True)

    X_val_t = torch.from_numpy(X_val).to(device)
    y_val_t = torch.from_numpy(y_val_idx).to(device)
    if model.multitask:
        y_val_rul_t = torch.from_numpy((y_val_rul / RUL_SCALE).astype(np.float32)).to(device)

    best_val = float("inf")
    best_state = None
    patience_left = patience
    history = {"train_loss": [], "val_loss": []}
    t0 = time.time()

    for epoch in range(epochs):
        model.train()
        epoch_losses = []
        for batch in train_dl:
            if model.multitask:
                xb, yb, rb = batch
                rb = rb.to(device)
            else:
                xb, yb = batch
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            logits, rul_pred = model(xb)
            loss = ce_loss(logits, yb)
            if model.multitask:
                loss = loss + rul_loss_weight * mse_loss(rul_pred, rb)
            loss.backward()
            opt.step()
            epoch_losses.append(loss.item())

        model.eval()
        with torch.no_grad():
            val_logits, val_rul_pred = model(X_val_t)
            val_loss = ce_loss(val_logits, y_val_t).item()
            if model.multitask:
                val_loss += rul_loss_weight * mse_loss(val_rul_pred, y_val_rul_t).item()

        history["train_loss"].append(float(np.mean(epoch_losses)))
        history["val_loss"].append(val_loss)

        if val_loss < best_val - 1e-6:
            best_val = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience_left = patience
        else:
            patience_left -= 1
            if patience_left <= 0:
                if verbose:
                    print(f"    early stopping at epoch {epoch + 1} (best val_loss={best_val:.5f})")
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    training_time = time.time() - t0

    return {
        "model": model, "history": history, "training_time_seconds": training_time,
        "n_parameters": count_parameters(model), "epochs_run": len(history["train_loss"]),
        "best_val_loss": best_val,
    }


def measure_inference_latency(predict_fn, X: np.ndarray, n_repeats: int = 3) -> float:
    """Average milliseconds to score the WHOLE given array, repeated a few
    times for a stabler estimate. Returned per-window by dividing by len(X)
    at the call site."""
    times = []
    for _ in range(n_repeats):
        t0 = time.time()
        predict_fn(X)
        times.append(time.time() - t0)
    return float(np.mean(times)) * 1000.0  # ms
