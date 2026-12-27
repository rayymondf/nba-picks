"""The settings the models are built from. Nightly training may replace them."""

import json
from dataclasses import asdict, dataclass, replace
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
class Blend:
    """The average of several sets of trees, mixed with a straight-line model and a network."""

    trees: tuple[Trees, ...]
    simple_share: float
    half_life_days: float = 730.0  # a game this old counts half as much in training
    network_share: float = 0.0  # how much the neural network counts. Main stats only


@dataclass(frozen=True)
class Straight:
    """A straight-line model of a game's margin or total points."""

    half_life_days: float = 730.0
    caution: float = 30.0  # how strongly each factor is held back
    without: tuple[str, ...] = ()  # factors left out


@dataclass(frozen=True)
class Recipe:
    """The trees won the training of 2026-12-27. Version 3.4 added the network."""

    main: Blend = Blend(
        trees=(
            Trees(leaves=31, rounds=162),
            Trees(leaves=23, rounds=200, l2=5.0, extra=True),
            Trees(leaves=31, rounds=122),
            Trees(leaves=23, rounds=270, l2=60.0, extra=True),
        ),
        simple_share=0.3,
        network_share=0.25,
    )
    # Steals, blocks and turnovers
    small: Blend = Blend(
        trees=(
            Trees(leaves=23, rounds=80, features=0.6),
            Trees(leaves=23, rounds=108, features=0.25),
            Trees(leaves=23, rounds=146, features=0.6),
            Trees(leaves=23, min_data=200, rounds=197, features=0.6, extra=True),
        ),
        simple_share=0.5,
        half_life_days=1100.0,
    )
    margin: Straight = Straight()
    total: Straight = Straight()
    version: str = "3.4"

    def next(self) -> str:
        major, minor = self.version.split(".")
        return f"{major}.{int(minor) + 1}"


def path(data_dir: Path) -> Path:
    return data_dir / "training" / "recipe.json"


def _blend(saved: dict[str, Any]) -> Blend:
    return Blend(**{**saved, "trees": tuple(Trees(**each) for each in saved["trees"])})


def _straight(saved: dict[str, Any]) -> Straight:
    return Straight(**{**saved, "without": tuple(saved["without"])})


def from_dict(saved: dict[str, Any]) -> Recipe:
    if "trees" in saved:  # saved before version 2.4, which had settings for the main stats only
        main = {name: value for name, value in saved.items() if name != "version"}
        return Recipe(main=_blend(main), version=saved["version"])
    recipe = Recipe(
        _blend(saved["main"]), _blend(saved["small"]),
        _straight(saved["margin"]), _straight(saved["total"]), saved["version"],
    )  # fmt: skip
    if "network_share" in saved["main"]:
        return recipe
    # Saved before version 2.7. What it learned about the trees still holds next to the network.
    mixed = replace(recipe.main, network_share=Recipe().main.network_share)
    return replace(recipe, main=mixed, version=recipe.next())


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
