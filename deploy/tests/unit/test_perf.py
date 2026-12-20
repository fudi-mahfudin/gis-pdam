"""The `just perf` harness: percentiles, the tiles a view needs, and the result table."""

from pdam_perf.edits import split_points, strips
from pdam_perf.scenarios import keystrokes
from pdam_perf.stats import Result, p95, report
from pdam_perf.tiles import area_tiles, viewport_tiles


def test_p95_is_the_nearest_rank() -> None:
    assert p95([float(n) for n in range(20, 0, -1)]) == 19.0
    assert p95([7.0]) == 7.0


def test_a_tile_sized_view_at_z0_needs_the_one_world_tile() -> None:
    assert viewport_tiles(0.0, 0.0, 0, 512, 512) == [(0, 0, 0)]


def test_a_view_centred_where_four_tiles_meet_needs_all_four() -> None:
    tiles = viewport_tiles(0.0, 0.0, 1, 512, 512)

    assert sorted(tiles) == [(1, 0, 0), (1, 0, 1), (1, 1, 0), (1, 1, 1)]


def test_a_view_wider_than_the_world_is_clamped_to_it() -> None:
    assert viewport_tiles(0.0, 0.0, 0, 2048, 512) == [(0, 0, 0)]


def test_area_tiles_cover_the_bbox_at_each_zoom() -> None:
    # The western-northern quadrant of the world at z1, then its four z2 tiles.
    tiles = area_tiles((-170.0, 10.0, -10.0, 80.0), [1, 2])

    assert tiles == [(1, 0, 0), (2, 0, 0), (2, 0, 1), (2, 1, 0), (2, 1, 1)]


def test_report_marks_a_scenario_over_its_target_as_failed() -> None:
    results = [
        Result("tile", [0.05, 0.10, 0.20], target=0.3),
        Result("initial map load", [4.0], target=3.0),
    ]

    lines, ok = report(results)

    assert not ok
    assert lines[0].split() == ["scenario", "n", "p50", "p95", "target", "result"]
    assert lines[1].split() == ["tile", "3", "100", "200", "300", "ok"]
    assert lines[2].split()[-1] == "MISS"


def test_search_as_you_type_sends_each_prefix_from_three_characters() -> None:
    assert keystrokes("Cimone") == ["Cim", "Cimo", "Cimon", "Cimone"]
    assert keystrokes("ab") == []


def test_each_edit_client_gets_its_own_strip_of_the_dataset() -> None:
    assert strips((0.0, 0.0, 4.0, 1.0), 2) == [(0.0, 0.0, 2.0, 1.0), (2.0, 0.0, 4.0, 1.0)]


def test_a_split_point_is_the_middle_of_a_distribution_pipes_longest_segment() -> None:
    def pipe(pipe_id: int, pipe_class: str, line: list[list[float]]) -> dict[str, object]:
        properties = {"pipe_class": pipe_class, "version": 3}
        return {"id": pipe_id, "geometry": {"coordinates": line}, "properties": properties}

    collection = {
        "features": [
            pipe(1, "Distribution", [[0.0, 0.0], [0.001, 0.0], [0.001, 0.004]]),
            pipe(2, "Transmission", [[0.0, 0.0], [0.002, 0.0]]),
            pipe(3, "Distribution", [[0.0, 0.0], [0.000001, 0.0]]),
        ]
    }

    assert list(split_points(collection)) == [(1, 3, [0.001, 0.002])]
