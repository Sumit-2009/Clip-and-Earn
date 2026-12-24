import pytest

from app.pipeline import reframe


@pytest.mark.parametrize("aspect,res,expected", [
    ("9:16", "1080", (1080, 1920)),
    ("9:16", "720", (720, 1280)),
    ("9:16", "480", (480, 852)),
    ("1:1", "1080", (1080, 1080)),
    ("16:9", "1080", (1920, 1080)),
    ("16:9", "720", (1280, 720)),
])
def test_output_size(aspect, res, expected):
    w, h = reframe.output_size(aspect, res)
    assert (w, h) == expected
    assert w % 2 == 0 and h % 2 == 0  # yuv420p needs even dimensions


@pytest.mark.parametrize("src", [(1920, 1080), (1080, 1920), (1280, 720), (720, 720)])
@pytest.mark.parametrize("aspect", [9 / 16, 1.0, 16 / 9])
@pytest.mark.parametrize("zoom,cx,cy", [(1.0, 0.5, 0.5), (1.6, 0.0, 0.0), (2.5, 1.0, 1.0), (1.2, 0.7, 0.3)])
def test_crop_rect_inside_frame_and_right_aspect(src, aspect, zoom, cx, cy):
    sw, sh = src
    w, h, x, y = reframe.crop_rect(sw, sh, aspect, zoom, cx, cy)
    assert 0 <= x and 0 <= y and x + w <= sw and y + h <= sh
    assert w % 2 == 0 and h % 2 == 0
    assert abs(w / h - aspect) < 0.02 * aspect + 2 / h


def test_crop_rect_landscape_to_vertical_uses_full_height():
    w, h, x, y = reframe.crop_rect(1920, 1080, 9 / 16, 1.0, 0.5, 0.5)
    assert h == 1080 and abs(w - 607) <= 2 and abs(x - (1920 - w) / 2) <= 1


def test_region_crop_expands_facecam_to_panel_aspect():
    rect = {"x": 0.75, "y": 0.65, "w": 0.23, "h": 0.31}
    w, h, x, y = reframe.region_crop(1920, 1080, rect, 1080 / 672)
    assert x + w <= 1920 and y + h <= 1080
    assert abs(w / h - 1080 / 672) < 0.02
    # the panel still contains the facecam centre
    assert x <= (0.75 + 0.115) * 1920 <= x + w


@pytest.mark.parametrize("src,expected", [
    (None, 30.0), (0, 30.0), (23.976, 23.976), (24, 24.0), (25, 25.0), (29.97, 29.97), (29.83, 29.97),
    (30, 30.0), (50, 50.0), (59.94, 59.94), (60, 60.0), (120, 60.0), (144, 60.0), (12, 30.0), (37, 30.0),
])
def test_output_fps(src, expected):
    assert reframe.output_fps(src) == expected


def test_safe_areas_leave_room_for_content():
    for name, s in reframe.SAFE_AREAS.items():
        assert s["top"] + s["bottom"] < 0.5, name
        assert s["left"] + s["right"] < 0.3, name
