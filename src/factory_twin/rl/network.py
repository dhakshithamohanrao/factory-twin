"""The network of policy.py in PyTorch, for training."""

from __future__ import annotations

from typing import Any

import torch
from sb3_contrib.common.maskable.policies import MaskableActorCriticPolicy
from torch import nn

from factory_twin.rl.dispatcher import GLOBAL_FEATURES, OBSERVATION, ORDER_FEATURES, SLOTS
from factory_twin.rl.policy import Policy


class Scorer(nn.Module):
    def __init__(self, width: int, value_width: int) -> None:
        super().__init__()
        self.latent_dim_pi, self.latent_dim_vf = SLOTS + 1, value_width
        self.layer1 = nn.Linear(ORDER_FEATURES + GLOBAL_FEATURES, width)
        self.layer2 = nn.Linear(2 * width, width)
        self.layer3 = nn.Linear(width, 1)
        self.value = nn.Sequential(
            nn.Linear(OBSERVATION, value_width),
            nn.Tanh(),
            nn.Linear(value_width, value_width),
            nn.Tanh(),
        )
        # Small first scores, so that training starts close to a random choice.
        nn.init.orthogonal_(self.layer3.weight, 0.01)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        return self.forward_actor(x), self.forward_critic(x)

    def forward_critic(self, x: torch.Tensor) -> torch.Tensor:
        result: torch.Tensor = self.value(x)
        return result

    def forward_actor(self, x: torch.Tensor) -> torch.Tensor:
        split = SLOTS * ORDER_FEATURES
        orders = x[:, :split].reshape(-1, SLOTS, ORDER_FEATURES)
        orders = nn.functional.pad(orders, (0, 0, 0, 1))
        shop = x[:, None, split:].expand(-1, SLOTS + 1, -1)
        hidden = torch.tanh(self.layer1(torch.cat([orders, shop], dim=2)))
        shared = hidden.mean(dim=1, keepdim=True).expand_as(hidden)
        hidden = torch.tanh(self.layer2(torch.cat([hidden, shared], dim=2)))
        result: torch.Tensor = self.layer3(hidden).squeeze(2)
        return result

    def export(self) -> Policy:
        arrays = {}
        for i, layer in enumerate((self.layer1, self.layer2, self.layer3), 1):
            arrays[f"w{i}"] = layer.weight.detach().cpu().numpy().copy()
            arrays[f"b{i}"] = layer.bias.detach().cpu().numpy().copy()
        return Policy(arrays)


class ScorerPolicy(MaskableActorCriticPolicy):
    def __init__(self, *args: Any, width: int = 64, value_width: int = 128, **kwargs: Any) -> None:
        self._widths = width, value_width
        kwargs["ortho_init"] = False
        super().__init__(*args, **kwargs)

    def _build_mlp_extractor(self) -> None:
        self.mlp_extractor = Scorer(*self._widths)  # type: ignore[assignment]

    def _build(self, lr_schedule: Any) -> None:
        super()._build(lr_schedule)
        # The scores are the action values already.
        self.action_net = nn.Identity()
        self.optimizer = self.optimizer_class(  # type: ignore[call-arg]
            self.parameters(), lr=lr_schedule(1), **self.optimizer_kwargs
        )
