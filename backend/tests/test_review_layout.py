"""A landmark is placed inside its band (review 2026-12, F-20). Invented fixtures only."""

import random
import uuid

import pytest
from sqlalchemy.orm import Session

from atlas.domain.generated.vocabulary import LifeArea
from atlas.graph.geometry import Geometry
from atlas.graph.layout import BANDS, band_range, in_band, inside, into_band
from atlas.providers.base import Providers
from tests.test_map import (
    test_adding_a_second_source_moves_only_landmarks_whose_band_changed as second_source,
)

# Seeds with which a rim landmark used to be placed a few units inside the middle band.
SEEDS = [109525498, 319760306, 2104345732, 19921982, 1538711649]


@pytest.mark.parametrize("seed", SEEDS)
def test_a_point_brought_into_its_band_stays_in_it(seed: int) -> None:
    geometry = Geometry(seed)
    rng = random.Random(seed)
    for area in LifeArea:
        for band in range(len(BANDS)):
            low, high = band_range(area, band)
            for _ in range(300):
                # Anywhere on the map, most of it outside this region and this band.
                point = geometry.cartesian(rng.uniform(0.0, 520.0), rng.uniform(0.0, 360.0))
                placed = into_band(geometry, point, area, band)
                assert inside(geometry, placed, area), (area, band)
                assert in_band(placed, area, band), (area, band, low, high)


@pytest.mark.parametrize("seed", SEEDS[:3])
def test_a_second_source_moves_only_landmarks_whose_band_changed_whatever_the_seed(
    seed: int,
    db: Session,
    user_id: uuid.UUID,
    providers: Providers,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("atlas.pipeline.place.layout_seed", lambda user: seed)
    second_source(db, user_id, providers)
