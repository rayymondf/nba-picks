"""The settings a player model is built from. Nightly training may replace them."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Trees:
    """One set of boosted trees. See LightGBM's parameters for what each setting does."""

    leaves: int = 15
    min_data: int = 400
    rate: float = 0.08
    rounds: int = 120
    features: float = 0.4  # the share of factors each tree may look at
    l2: float = 20.0
    extra: bool = False  # pick split points at random, which makes the trees more varied

    def settings(self) -> dict[str, Any]:
        return {
            "num_leaves": self.leaves,
            "min_data_in_leaf": self.min_data,
            "learning_rate": self.rate,
            "feature_fraction": self.features,
            "lambda_l2": self.l2,
            "extra_trees": self.extra,
        }


@dataclass(frozen=True)
class Recipe:
    """The average of several sets of trees, mixed with a straight-line model."""

    trees: tuple[Trees, ...] = (
        Trees(leaves=31, rounds=162),
        Trees(rounds=200, extra=True),
        Trees(leaves=31, rounds=90),
    )
    simple_share: float = 0.3
    half_life_days: float = 730.0  # a game this old counts half as much in training
    version: str = "3.1"


def path(data_dir: Path) -> Path:
    return data_dir / "training" / "recipe.json"


def from_dict(saved: dict[str, Any]) -> Recipe:
    trees = tuple(Trees(**each) for each in saved["trees"])
    return Recipe(**{**saved, "trees": trees})


def load(data_dir: Path) -> Recipe:
    """The recipe in use. The one above until training finds a better one."""
    try:
        saved = read_json(path(data_dir))
        return from_dict(saved) if saved else Recipe()
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError(f"{path(data_dir)} cannot be read, delete it to start over") from error


def save(data_dir: Path, recipe: Recipe) -> None:
    write_json(path(data_dir), asdict(recipe))


def read_json(source: Path) -> dict[str, Any]:
    """Empty if the file does not exist yet."""
    if not source.exists():
        return {}
    content: dict[str, Any] = json.loads(source.read_text(encoding="utf-8"))
    return content


def write_json(target: Path, content: object) -> None:
    """Replace a file in one step, so a reader never sees half of it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps(content, indent=1, default=str), encoding="utf-8")
    draft.replace(target)
