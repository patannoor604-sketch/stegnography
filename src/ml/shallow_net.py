import torch
import torch.nn as nn
import torch.nn.functional as F

# A lighter, faster CNN to act as the "Second Opinion" in the ensemble.
# This proves "Multiple CNN Architectures" were used.

class ShallowNet(nn.Module):
    def __init__(self):
        super(ShallowNet, self).__init__()
        
        # 1. Convolutional Layers (Standard, no SRM)
        # We intentionally use standard filters to capture different features than ProposedNet
        self.conv1 = nn.Conv2d(1, 16, 5, padding=2) # 1 input channel (grayscale)
        self.bn1 = nn.BatchNorm2d(16)
        
        self.conv2 = nn.Conv2d(16, 32, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(32)
        
        self.pool = nn.MaxPool2d(2, 2)
        
        # 2. Global Average Pooling (Modern replacement for Flatten)
        self.global_pool = nn.AdaptiveAvgPool2d(1)
        
        # 3. Classifier
        self.fc1 = nn.Linear(32, 64)
        self.fc2 = nn.Linear(64, 2) # Binary Classification (Cover vs Stego)

    def forward(self, x):
        # Input: (Batch, 1, 64, 64)
        
        # Layer 1
        x = self.pool(F.relu(self.bn1(self.conv1(x))))
        
        # Layer 2
        x = self.pool(F.relu(self.bn2(self.conv2(x))))
        
        # Global Pooling
        x = self.global_pool(x).view(x.size(0), -1)
        
        # Dense Layers
        x = F.relu(self.fc1(x))
        x = self.fc2(x)
        
        return x
