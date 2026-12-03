from routing.heatmap import build_corridor_grid, encode_layer, lat_to_merc_y, merc_y_to_lat


def test_mercator_round_trip():
    for lat in (-60, -10, 0, 33.3, 47.9):
        assert abs(merc_y_to_lat(lat_to_merc_y(lat)) - lat) < 1e-9


def test_corridor_only_keeps_cells_near_the_route():
    route = [(35.0, -100.0 + i * 0.1) for i in range(51)]  # ~450 km east-west line
    grid = build_corridor_grid(route, buffer_km=30, max_corridor_cells=10_000)
    assert grid.cells
    assert len(grid.cells) < grid.rows * grid.cols  # not the whole box
    assert all(abs(lat - 35.0) <= 30 / 111.32 + 0.1 for lat, _ in grid.centers)


def test_corridor_cell_budget_is_respected():
    route = [(30 + i * 0.1, -105 + i * 0.1) for i in range(100)]
    grid = build_corridor_grid(route, buffer_km=60, max_corridor_cells=150)
    assert 0 < len(grid.cells) <= 150


def test_rows_are_evenly_spaced_in_mercator():
    route = [(30.0 + i * 0.1, -100.0) for i in range(151)]
    grid = build_corridor_grid(route, buffer_km=50, max_corridor_cells=10_000)
    ys = sorted({round(lat_to_merc_y(lat), 9) for lat, _ in grid.centers})
    gaps = {round(b - a, 6) for a, b in zip(ys, ys[1:])}
    assert len(gaps) == 1


def test_encode_layer():
    route = [(35.0, -100.0), (35.0, -99.0)]
    grid = build_corridor_grid(route, buffer_km=20, max_corridor_cells=10_000)
    levels = [i % 5 for i in range(len(grid.cells))]
    levels[0] = None
    s = encode_layer(grid, levels)
    assert len(s) == grid.rows * grid.cols
    assert s[grid.cells[0]] == "?"
    assert s.count(".") == grid.rows * grid.cols - len(grid.cells)
