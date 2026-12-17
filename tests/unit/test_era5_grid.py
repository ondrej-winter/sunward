import pytest

from sunward.features.climate.grid import Era5Cell


@pytest.mark.parametrize(
    ("town", "coordinates", "cell_id", "centre", "distance"),
    [
        ("Sanremo", (43.81725, 7.77720), "copernicus_era5:535:751", (43.75, 7.75), 7.790),
        ("Ospedaletti", (43.80221, 7.71830), "copernicus_era5:535:751", (43.75, 7.75), 6.339),
        ("Genoa", (44.40478, 8.94439), "copernicus_era5:538:756", (44.5, 9.0), 11.471),
        ("Half-cell tie", (43.875, 7.875), "copernicus_era5:536:752", (44.0, 8.0), 17.124),
    ],
)
def test_era5_cell_identity_and_distance(town, coordinates, cell_id, centre, distance) -> None:
    cell = Era5Cell.nearest(*coordinates)
    assert cell.cell_id == cell_id, town
    assert cell.centre == centre, town
    assert cell.distance_km(*coordinates) == pytest.approx(distance, abs=0.005), town


def test_era5_cell_pinned_grid_limits() -> None:
    assert Era5Cell.nearest(-90, -180).centre == (-90, -180)
    assert Era5Cell.nearest(90, 180).centre == (90, 179.75)
    assert Era5Cell.nearest(0, 0).distance_km(0, 0) == 0
    for coordinates in ((91, 0), (0, 181)):
        with pytest.raises(ValueError, match="coordinate"):
            Era5Cell.nearest(*coordinates)
