"""The simulated human mouse path must start where the mouse is, end on the target, and stay on screen between them."""
from app.scraper.pacer import generate_bezier_points


def test_path_starts_at_the_start_and_ends_on_the_target():
    for _ in range(200):
        points = generate_bezier_points((120, 140), (900, 320), steps=25)
        (sx, sy), (ex, ey) = points[0], points[-1]
        assert abs(sx - 120) <= 6 and abs(sy - 140) <= 6, points[0]
        assert abs(ex - 900) <= 6 and abs(ey - 320) <= 6, f"ends at {points[-1]}, not near (900, 320)"


def test_path_stays_inside_the_region_spanned_by_its_control_points():
    for _ in range(200):
        points = generate_bezier_points((100, 600), (1000, 150), steps=25)
        ys = [p[1] for p in points]
        # control offsets are at most 150 px, so a sane curve never leaves this band (it used to run off to y == target x)
        assert min(ys) >= 150 - 160 and max(ys) <= 600 + 160, (min(ys), max(ys))


def test_requested_number_of_points():
    assert len(generate_bezier_points((0, 0), (50, 50), steps=10)) == 11
