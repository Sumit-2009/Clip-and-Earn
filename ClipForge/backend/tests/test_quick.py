"""Regression cases for the Quick Clip boundary. No network or real project changes."""
import pytest

from app.pipeline import render
from app.quick import Options, video_id, youtube


@pytest.mark.parametrize("source", [
    "youtube.com/watch?v=GsYvgIVEROU&list=ignored", "https://www.youtube.com/shorts/GsYvgIVEROU?feature=share",
    "youtu.be/GsYvgIVEROU?t=90", "https://m.youtube.com/watch?x=y&v=GsYvgIVEROU#foo",
])
def test_canonical(source):
    assert youtube(source) == ("https://www.youtube.com/watch?v=GsYvgIVEROU", "GsYvgIVEROU")


@pytest.mark.parametrize("source", [
    "https://youtube.com@localhost/watch?v=GsYvgIVEROU", "https://youtube.com.test/watch?v=GsYvgIVEROU",
    "https://127.0.0.1/watch?v=GsYvgIVEROU", "https://youtube.com/watch?v=GsYvgIVEROU&v=GsYvgIVEROU",
    "ftp://youtu.be/GsYvgIVEROU", r"youtube.com\watch?v=GsYvgIVEROU", "https://youtu.be/GsYvgIVEROU/extra",
    "https://youtube.com:8000/shorts/GsYvgIVEROU", "https://www.youtube.com/playlist?list=GsYvgIVEROU",
    "youtu.be/GsYvgIVEROU\nX", "youtu.be/short", "https://user:pass@youtu.be/GsYvgIVEROU",
])
def test_reject_ambiguous_links(source):
    assert video_id(source) is None


@pytest.mark.parametrize("config", [
    {"min_duration": 30, "max_duration": 32}, {"count": 6}, {"output": "../test"},
    {"device": "foo"}, {"output": r"\\remote\share"}, {"smart_crop": "false"}, {"watermark": True},
])
def test_invalid_options(config):
    with pytest.raises(ValueError):
        Options.model_validate(config)


def test_no_cuts_through_words_or_below_minimum():
    cuts = render.pause_cuts([(1, 3), (6, 11), (13, 13.8)], [{"s": 1.5, "e": 2.1}], 0, 21, 20, 30)
    assert len(cuts) == 1 and cuts[0][0] > 6 and cuts[0][1] - cuts[0][0] <= 1
    assert not render.pause_cuts([(2, 8)], [], 0, 20, 20, 30)


def test_layout_and_user_override():
    project = {"settings": {"quick": Options().model_dump(), "gaming_mode": True}, "analysis": {}}
    assert render.merged_edit({}, project)["layout"] == "fit_blur"
    project["analysis"]["faces"] = {"facecam": {"x": 0, "y": 0, "w": .2, "h": .2}}
    assert render.merged_edit({}, project)["layout"] == "split"
    project["settings"]["quick"]["tracking"] = False
    assert render.merged_edit({}, project)["layout"] == "fit_blur"
    assert render.merged_edit({"edit": {"layout": "crop"}}, project)["layout"] == "crop"
