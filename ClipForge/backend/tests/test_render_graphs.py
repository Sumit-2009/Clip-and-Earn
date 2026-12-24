"""Every layout's FFmpeg filter graph must actually run and produce the requested frame size."""
import json
import subprocess

import pytest

from app.pipeline import reframe, render

from .conftest import needs_ffmpeg

FACECAM = {"x": 0.75, "y": 0.65, "w": 0.23, "h": 0.31}
LAYOUTS = [
    ("full-screen crop", {"layout": "crop", "reframe": "center"}),
    ("manual crop + zoom", {"layout": "crop", "reframe": "manual", "offset_x": 0.8, "offset_y": 0.3, "zoom": 1.6}),
    ("blurred background", {"layout": "fit_blur"}),
    ("split, fill", {"layout": "split", "facecam": FACECAM, "gameplay_fit": "fill"}),
    ("split, whole gameplay", {"layout": "split", "facecam": FACECAM, "gameplay_fit": "fit", "split_ratio": 0.35}),
    ("split, cam bottom", {"layout": "split", "facecam": FACECAM, "gameplay_fit": "fit", "facecam_position": "bottom"}),
    ("overlay, fill", {"layout": "facecam_overlay", "facecam": FACECAM, "gameplay_fit": "fill"}),
    ("overlay, whole gameplay", {"layout": "facecam_overlay", "facecam": FACECAM, "gameplay_fit": "fit",
                                 "facecam_position": "bottom-right"}),
]


def edit_for(patch, aspect):
    return {**reframe.DEFAULT_EDIT, **patch, "aspect": aspect}


@pytest.mark.parametrize("name,patch", LAYOUTS, ids=[n for n, _ in LAYOUTS])
def test_graph_strings_reference_output_label(name, patch, tmp_path):
    g = render.build_graph({"width": 1920, "height": 1080}, edit_for(patch, "9:16"), 1080, 1920, 5.0, None, tmp_path, False)
    assert g.endswith("[vout]") and "[0:v]" in g


def test_delogo_only_when_enabled(tmp_path):
    base = edit_for(LAYOUTS[4][1], "9:16")
    assert "delogo" in render.build_graph({"width": 1920, "height": 1080}, base, 1080, 1920, 5, None, tmp_path, False)
    off = {**base, "hide_cam_in_gameplay": False}
    assert "delogo" not in render.build_graph({"width": 1920, "height": 1080}, off, 1080, 1920, 5, None, tmp_path, False)


@needs_ffmpeg
@pytest.mark.parametrize("aspect", ["9:16", "1:1", "16:9"])
@pytest.mark.parametrize("name,patch", LAYOUTS, ids=[n for n, _ in LAYOUTS])
def test_graph_runs_in_ffmpeg_with_exact_size(name, patch, aspect, tmp_path):
    W, H = reframe.output_size(aspect, 480)
    graph = render.build_graph({"width": 1920, "height": 1080}, edit_for(patch, aspect), W, H, 1.0, None, tmp_path, False)
    out = tmp_path / "o.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=1",
                        "-filter_complex", graph, "-map", "[vout]", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", str(out)], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0, r.stderr[-800:]
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(out)],
                                      capture_output=True, text=True).stdout)
    v = probe["streams"][0]
    assert (v["width"], v["height"]) == (W, H)


@needs_ffmpeg
def test_tracked_crop_writes_sendcmd_and_runs(tmp_path):
    track = {"path": [[t / 10, 0.3 + t / 100, 0.5] for t in range(11)]}
    edit = edit_for({"layout": "crop", "reframe": "auto"}, "9:16")
    graph = render.build_graph({"width": 1920, "height": 1080}, edit, 270, 480, 1.0, track, tmp_path, False)
    assert "sendcmd=f=crop.cmd" in graph and (tmp_path / "crop.cmd").read_text().count(";") >= 2
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=1",
                        "-filter_complex", graph, "-map", "[vout]", "-f", "null", "-"], capture_output=True, text=True,
                       cwd=tmp_path)
    assert r.returncode == 0, r.stderr[-800:]
