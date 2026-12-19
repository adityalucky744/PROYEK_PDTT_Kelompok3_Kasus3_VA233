"""
Definisi Arsitektur Deep Learning CNN (MobileNetV2 Transfer Learning + Custom CNN 3-Blok)
yang digunakan bersama oleh modul pelatihan (train_from_notebook_pipeline.py) dan mesin inferensi REST API.
"""

import torch
import torch.nn as nn
from torchvision.models import MobileNet_V2_Weights, mobilenet_v2


class CustomCNN3Block(nn.Module):
    """Baseline Deep Learning CNN 3-Blok yang dilatih dari nol (From Scratch)."""

    def __init__(self, num_classes: int = 3):
        super().__init__()
        self.conv_blocks = nn.Sequential(
            nn.Conv2d(3, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(128, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
        )
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(0.40),
            nn.Linear(128, 128),
            nn.ReLU(inplace=True),
            nn.Linear(128, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        f = self.conv_blocks(x)
        pooled = self.gap(f)
        return self.head(pooled)


class MobileNetV2RoadDamage(nn.Module):
    """
    Arsitektur Utama Transfer Learning + 2-Stage Fine-Tuning MobileNetV2
    dengan akses langsung ke peta konvolusi terakhir (7x7x1280) untuk Grad-CAM
    dan vektor Deep Embedding (1280-D).
    """

    def __init__(self, num_classes: int = 3, pretrained: bool = True):
        super().__init__()
        weights = MobileNet_V2_Weights.IMAGENET1K_V1 if pretrained else None
        backbone = mobilenet_v2(weights=weights)
        self.features = backbone.features
        self.gap = nn.AdaptiveAvgPool2d((1, 1))
        self.classifier_head = nn.Sequential(
            nn.BatchNorm1d(1280),
            nn.Dropout(0.35),
            nn.Linear(1280, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(0.20),
            nn.Linear(128, num_classes),
        )

    def forward_features(self, x: torch.Tensor) -> torch.Tensor:
        return self.features(x)

    def forward_from_conv(self, conv_map: torch.Tensor) -> torch.Tensor:
        emb = self.gap(conv_map).flatten(1)
        return self.classifier_head(emb)

    def extract_embedding(self, x: torch.Tensor) -> torch.Tensor:
        conv_map = self.features(x)
        return self.gap(conv_map).flatten(1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        conv_map = self.features(x)
        return self.forward_from_conv(conv_map)
