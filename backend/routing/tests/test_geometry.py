import pytest

from routing import geometry as geo

MILE = geo.METERS_PER_MILE


def straight_profile(miles: float, hours: float, n: int = 11) -> geo.RouteProfile:
    """A line along the equator, evenly split, with constant speed."""
    coords = [(0.0, i * 0.01) for i in range(n)]
    seg_d = [miles * MILE / (n - 1)] * (n - 1)
    seg_t = [hours * 3600 / (n - 1)] * (n - 1)
    return geo.build_profile(coords, seg_d, seg_t)


def test_checkpoints_every_interval_plus_both_ends():
    ds = geo.checkpoint_distances(100 * MILE, 25 * MILE)
    assert [round(d / MILE, 6) for d in ds] == [0, 25, 50, 75, 100]


def test_checkpoints_do_not_duplicate_a_near_destination_point():
    ds = geo.checkpoint_distances(100.1 * MILE, 25 * MILE)
    assert [round(d / MILE, 1) for d in ds] == [0, 25, 50, 75, 100.1]


def test_short_route_has_origin_and_destination_only():
    ds = geo.checkpoint_distances(7 * MILE, 10 * MILE)
    assert [round(d / MILE, 6) for d in ds] == [0, 7]


def test_represented_lengths_sum_to_route_length():
    total = 103 * MILE
    ds = geo.checkpoint_distances(total, 25 * MILE)
    lengths = geo.represented_lengths(ds)
    assert sum(lengths) == pytest.approx(total)
    # origin and destination cover half a gap each; middle points a full interval
    assert lengths[0] == pytest.approx(12.5 * MILE)
    assert lengths[1] == pytest.approx(25 * MILE)
    assert lengths[-1] == pytest.approx(1.5 * MILE)  # half of the final 3-mile gap


def test_eta_interpolates_drive_time():
    p = straight_profile(miles=100, hours=2)
    assert geo.time_at_distance(p, 0) == 0
    assert geo.time_at_distance(p, 25 * MILE) == pytest.approx(1800)
    assert geo.time_at_distance(p, 100 * MILE) == pytest.approx(7200)
    assert geo.time_at_distance(p, 500 * MILE) == pytest.approx(7200)  # clamped


def test_eta_uses_per_segment_speeds():
    coords = [(0.0, 0.0), (0.0, 0.1), (0.0, 0.2)]
    p = geo.build_profile(coords, [1000, 1000], [100, 300])  # slow second half
    assert geo.time_at_distance(p, 1500) == pytest.approx(250)


def test_truck_speed_cap_only_slows_down():
    coords = [(0.0, 0.0), (0.0, 0.1)]
    fast = geo.build_profile(coords, [80 * MILE], [3600], max_speed_mph=65)  # 80 mph -> capped
    slow = geo.build_profile(coords, [50 * MILE], [3600], max_speed_mph=65)  # 50 mph -> unchanged
    assert fast.total_s == pytest.approx(80 / 65 * 3600)
    assert slow.total_s == pytest.approx(3600)


def test_mismatched_annotations_fall_back_to_haversine():
    coords = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    p = geo.build_profile(coords, [1.0], None, fallback_total_s=1000)
    assert p.total_m == pytest.approx(2 * 111_195, rel=1e-3)
    assert p.total_s == pytest.approx(1000)


def test_point_and_time_lookups_agree():
    p = straight_profile(miles=100, hours=2)
    mid = geo.point_at_distance(p, 50 * MILE)
    assert mid == pytest.approx((0.0, 0.05))
    assert geo.point_at_time(p, 3600) == pytest.approx(mid)


def test_remove_spur_cuts_out_and_back():
    a, b, c, v = (0.0, 0.0), (0.0, 0.01), (0.0, 0.02), (0.01, 0.02)
    coords = [a, b, c, v, c, (0.0, 0.03)]  # drives c -> v -> c
    d = [1, 1, 1, 1, 1]
    t = [10, 10, 10, 10, 10]
    nc, nd, nt = geo.remove_spur(coords, d, t, via_index=3)
    assert nc == [a, b, c, (0.0, 0.03)]
    assert len(nd) == len(nc) - 1 == len(nt)
    assert sum(nt) == 30


def test_remove_spur_leaves_normal_routes_alone():
    coords = [(0.0, 0.0), (0.0, 0.01), (0.0, 0.02)]
    assert geo.remove_spur(coords, [1, 1], [1, 1], via_index=1) == (coords, [1, 1], [1, 1])


def test_overlap_fraction():
    line = [(0.0, i * 0.01) for i in range(100)]
    shifted_far = [(1.0, i * 0.01) for i in range(100)]
    assert geo.overlap_fraction(line, line) == 1.0
    assert geo.overlap_fraction(shifted_far, line) == 0.0


def test_slice_between_and_thin_keep_ends():
    p = straight_profile(miles=100, hours=2)
    part = geo.slice_between(p, 10 * MILE, 60 * MILE)
    assert part[0] == pytest.approx(geo.point_at_distance(p, 10 * MILE))
    assert part[-1] == pytest.approx(geo.point_at_distance(p, 60 * MILE))
    thinned = geo.thin(part, 50_000)
    assert thinned[0] == part[0] and thinned[-1] == part[-1]
