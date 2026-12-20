"""CPU segmentation experiments with a common sampling and optimization budget."""

from time import perf_counter

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

METHODS = ["MNDWI", "U-Net", "Transformer", "Early fusion", "Masked fusion"]
PATCH = 64


def block(i, o):
    return nn.Sequential(
        nn.Conv2d(i, o, 3, padding=1),
        nn.GroupNorm(2, o),
        nn.SiLU(),
        nn.Conv2d(o, o, 3, padding=1),
        nn.SiLU(),
    )


class UNet(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.first = block(channels, 8)
        self.middle = block(8, 16)
        self.bottleneck = block(16, 24)
        self.up = block(40, 16)
        self.last = nn.Sequential(block(24, 8), nn.Conv2d(8, 1, 1))

    def forward(self, x):
        a = self.first(x)
        b = self.middle(F.avg_pool2d(a, 2))
        c = self.bottleneck(F.avg_pool2d(b, 2))
        d = self.up(torch.cat([b, F.interpolate(c, scale_factor=2)], 1))
        return self.last(torch.cat([a, F.interpolate(d, scale_factor=2)], 1))


class SpatialTransformer(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.Conv2d(7, 24, 8, stride=8)
        self.position = nn.Parameter(torch.randn(1, (PATCH // 8) ** 2, 24) * 0.01)
        self.encoder = nn.TransformerEncoderLayer(
            24, 4, 48, dropout=0.0, batch_first=True
        )
        self.head = nn.Sequential(block(31, 12), nn.Conv2d(12, 1, 1))

    def forward(self, x):
        z = self.embed(x)
        tokens = self.encoder(z.flatten(2).transpose(1, 2) + self.position)
        return self.head(
            torch.cat(
                [
                    x,
                    F.interpolate(
                        tokens.transpose(1, 2).reshape_as(z), size=x.shape[-2:]
                    ),
                ],
                1,
            )
        )


def network(method):
    return (
        SpatialTransformer()
        if method == "Transformer"
        else UNet({"Early fusion": 9, "Masked fusion": 14}.get(method, 7))
    )


def inputs(x, method, case="all", training=False):
    if method in ("U-Net", "Transformer"):
        return x[:, :7]
    masks = x.new_ones(len(x), 3, 1, 1)
    age = x[:, 9:10]
    if training:
        masks = (torch.rand_like(masks) > 0.25).float()
        # Guarantee one input while learning recovery from individual failures.
        masks[masks.sum(1)[:, 0, 0] == 0, 0] = 1
        age = age + torch.randint(0, 5, (len(x), 1, 1, 1)).float()
    for i, key in enumerate(["No satellite", "No terrain", "No rainfall"]):
        if case == key:
            masks[:, i] = 0
    if case == "Stale rainfall":
        age = age + 14
    imagery = x[:, :7]
    if case == "Conflicting spectra":
        imagery = imagery.clone()
        imagery[:, 6] *= -1
    if method == "Early fusion":
        return torch.cat([imagery * masks[:, :1], x[:, 7:9] * masks[:, 1:3]], 1)
    explicit = masks.expand(-1, -1, *x.shape[-2:])
    quality = x[:, 10:11] * masks[:, :1]
    rain_weight = torch.exp(-age / 3.0)
    if case == "No weighting":
        rain_weight = torch.ones_like(rain_weight)
        quality = masks[:, :1].expand_as(quality)
    # Seven optical channels, two physical covariates, three availability flags,
    # normalized source age and radiometric quality. Drop stale metadata on outage.
    return torch.cat(
        [
            imagery * quality,
            x[:, 7:8] * masks[:, 1:2],
            x[:, 8:9] * masks[:, 2:3] * rain_weight,
            explicit if case != "No mask channels" else 0.0 * explicit,
            age.clamp(max=7) / 7 * masks[:, 2:3],
            quality,
        ],
        1,
    )


def training_patches(scenes):
    candidates = []
    for s in scenes:
        if s.info["split"] != "train":
            continue
        h, w = s.mask.shape
        for j in range(0, h - PATCH + 1, PATCH // 2):
            for i in range(0, w - PATCH + 1, PATCH // 2):
                label = s.mask[j : j + PATCH, i : i + PATCH]
                if np.mean(label < 2) > 0.1:
                    candidates.append(
                        (s.features[:, j : j + PATCH, i : i + PATCH], label)
                    )
    if not candidates:
        raise ValueError("Training patches empty")
    return candidates


def train(method, scenes, cfg, file):
    torch.manual_seed(cfg["seed"])
    rng = np.random.default_rng(cfg["seed"])
    model = network(method)
    opt = torch.optim.AdamW(model.parameters(), lr=0.003)
    patches = training_patches(scenes)
    history = []
    for epoch in range(cfg["epochs"]):
        total = 0
        for _ in range(cfg["steps"]):
            examples = [patches[i] for i in rng.integers(0, len(patches), cfg["batch"])]
            x = torch.from_numpy(np.stack([p[0] for p in examples]))
            y = torch.from_numpy(np.stack([p[1] for p in examples]))
            if rng.random() < 0.5:
                x, y = x.flip(-1), y.flip(-1)
            opt.zero_grad()
            z = model(inputs(x, method, training=True))[:, 0]
            loss = F.binary_cross_entropy_with_logits(
                z[y < 2], y[y < 2].float(), pos_weight=torch.tensor(3.0)
            )
            loss.backward()
            opt.step()
            total += float(loss.detach())
        history.append(round(total / cfg["steps"], 6))
        temp = file.with_suffix(".tmp")
        torch.save(
            {"weights": model.state_dict(), "epoch": epoch + 1, "history": history},
            temp,
        )
        temp.replace(file)
    return model.eval(), history


@torch.inference_mode()
def predict(s, method, model=None, case="all"):
    tick = perf_counter()
    if method == "MNDWI":
        return s.features[6].copy(), 1000 * (perf_counter() - tick)
    x = torch.from_numpy(s.features)
    _, h, w = x.shape
    padded = F.pad(x, (0, -w % PATCH, 0, -h % PATCH), mode="replicate")
    tiles = padded.unfold(1, PATCH, PATCH).unfold(2, PATCH, PATCH)
    _, rows, cols, *_ = tiles.shape
    tiles = tiles.permute(1, 2, 0, 3, 4).reshape(rows * cols, x.shape[0], PATCH, PATCH)
    y = torch.cat([model(inputs(batch, method, case)) for batch in tiles.split(8)])
    logits = (
        y.reshape(rows, cols, PATCH, PATCH)
        .permute(0, 2, 1, 3)
        .reshape(rows * PATCH, cols * PATCH)
    )
    return logits[:h, :w].numpy(), 1000 * (perf_counter() - tick)
