import torch
from torch import nn


class GRUModel(nn.Module):
    def __init__(self, num_features, num_timesteps=None, hidden=64):
        super().__init__()
        self.gru = nn.GRU(num_features, hidden, batch_first=True)
        self.out = nn.Linear(hidden, 1)

    def forward(self, x):
        output, _ = self.gru(x)
        return self.out(output[:, -1, :])


model_cls = GRUModel
