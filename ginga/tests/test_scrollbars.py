#
# test_scrollbars.py -- the scrollbar geometry of a viewer
#
"""A scrollbar spans the image (and the visible area, if the view is panned
beyond it): its thumb fills it, with no travel, when all of the image is
visible, and at either end of its travel an edge of the image is at the
edge of the window.
"""
import logging

import numpy as np
import pytest

from ginga import AstroImage
from ginga.pilw.ImageViewPil import CanvasView
from ginga.plot.PlotView import PlotViewBase
from ginga.util.viewer import scroll_pct, scroll_center

logger = logging.getLogger('test_scrollbars')


def _viewer(wd=400, ht=300, img_shape=(600, 800)):
    viewer = CanvasView(logger=logger)
    viewer.configure(wd, ht)
    viewer.enable_autozoom('off')
    viewer.enable_autocuts('off')
    image = AstroImage.AstroImage(logger=logger)
    image.set_data(np.zeros(img_shape, dtype=np.float32))
    viewer.set_image(image)
    return viewer


def _visible(viewer):
    # the visible range of data X and Y (for an unrotated view)
    x, y = np.array(viewer.get_pan_bbox(), dtype=float).T
    return (x.min(), x.max()), (y.min(), y.max())


# ------------------------------------------------------- the helpers --

def test_scroll_pct_all_visible():
    # the visible range covers the limits: a full thumb, no travel
    assert scroll_pct(0, 100, -50, 150) == (1.0, 0.0)
    assert scroll_pct(0, 100, 0, 100) == (1.0, 0.0)


def test_scroll_pct_zoomed_in():
    thm, pos = scroll_pct(0, 100, 0, 25)
    assert thm == pytest.approx(0.25) and pos == pytest.approx(0.0)
    thm, pos = scroll_pct(0, 100, 75, 100)
    assert thm == pytest.approx(0.25) and pos == pytest.approx(1.0)
    thm, pos = scroll_pct(0, 100, 30, 55)
    assert thm == pytest.approx(0.25) and pos == pytest.approx(0.4)


def test_scroll_pct_beyond_the_limits():
    # panned past the left edge: the extent includes the visible range,
    # so the thumb is shorter and at the start of its travel
    thm, pos = scroll_pct(0, 100, -20, 30)
    assert thm == pytest.approx(50 / 120) and pos == pytest.approx(0.0)


def test_scroll_center_round_trip():
    for pct in (0.0, 0.3, 1.0):
        ctr = scroll_center(0, 100, 30, 55, pct)
        # (the visible range moved to the thumb position)
        lo, hi = ctr - 12.5, ctr + 12.5
        assert scroll_pct(0, 100, lo, hi)[1] == pytest.approx(pct)


def test_scroll_center_no_travel():
    # a scrollbar that can't move keeps the current position
    assert scroll_center(0, 100, -50, 150, 0.7) == pytest.approx(50)


# ------------------------------------------------------ an ImageView --

@pytest.mark.parametrize('scale', [0.5, 0.25])
def test_image_that_fits_has_no_scroll(scale):
    # the image at the size of the window or smaller: full thumbs, and
    # moving a scrollbar doesn't pan
    viewer = _viewer()
    viewer.scale_to(scale, scale)
    viewer.set_pan(400, 300)
    res = viewer.calc_pan_pct()
    assert res.thm_pct_x == pytest.approx(1.0)
    assert res.thm_pct_y == pytest.approx(1.0)
    assert res.scr_pct_x == 0.0 and res.scr_pct_y == 0.0
    pan = viewer.get_pan()
    viewer.pan_by_scroll_pct(1.0, 0.0)
    np.testing.assert_allclose(viewer.get_pan(), pan)


def test_zoom_fit_has_no_scroll():
    viewer = _viewer()
    viewer.zoom_fit()
    res = viewer.calc_pan_pct()
    assert res.thm_pct_x == pytest.approx(1.0)
    assert res.thm_pct_y == pytest.approx(1.0)


def test_zoomed_in_ends_of_travel():
    # at the ends of their travel, the scrollbars put the edges of the
    # image at the edges of the window
    viewer = _viewer()
    viewer.scale_to(2.0, 2.0)
    viewer.set_pan(400, 300)
    res = viewer.calc_pan_pct()
    # (the window shows 200x150 of the 800x600 data pixels)
    assert res.thm_pct_x == pytest.approx(0.25, abs=0.01)
    assert res.thm_pct_y == pytest.approx(0.25, abs=0.01)
    assert res.scr_pct_x == pytest.approx(0.5, abs=0.01)
    assert res.scr_pct_y == pytest.approx(0.5, abs=0.01)

    (x_min, y_min), (x_max, y_max) = [lim[:2] for lim in viewer.get_limits()]
    viewer.pan_by_scroll_pct(0.0, 0.0)
    (x_lo, x_hi), (y_lo, y_hi) = _visible(viewer)
    assert x_lo == pytest.approx(x_min, abs=0.5)
    assert y_lo == pytest.approx(y_min, abs=0.5)
    viewer.pan_by_scroll_pct(1.0, 1.0)
    (x_lo, x_hi), (y_lo, y_hi) = _visible(viewer)
    assert x_hi == pytest.approx(x_max, abs=0.5)
    assert y_hi == pytest.approx(y_max, abs=0.5)


@pytest.mark.parametrize('rot_deg', [0.0, 30.0, 90.0])
@pytest.mark.parametrize('flip', [False, True])
def test_zoomed_in_round_trip(rot_deg, flip):
    # moving a scrollbar to a position shows it there afterwards
    viewer = _viewer()
    viewer.rotate(rot_deg)
    viewer.transform(flip, False, False)
    viewer.scale_to(2.0, 2.0)
    viewer.set_pan(400, 300)
    for pct_x, pct_y in ((0.2, 0.7), (0.0, 1.0), (0.9, 0.1)):
        viewer.pan_by_scroll_pct(pct_x, pct_y)
        res = viewer.calc_pan_pct()
        assert res.scr_pct_x == pytest.approx(pct_x, abs=1e-6)
        assert res.scr_pct_y == pytest.approx(pct_y, abs=1e-6)


def test_one_axis_fits():
    # a wide image: only the X scrollbar can move
    viewer = _viewer(img_shape=(100, 2000))
    viewer.scale_to(1.0, 1.0)
    viewer.set_pan(1000, 50)
    res = viewer.calc_pan_pct()
    assert res.thm_pct_x == pytest.approx(0.2, abs=0.01)
    assert res.thm_pct_y == pytest.approx(1.0)
    pan_y = viewer.get_pan()[1]
    viewer.pan_by_scroll_pct(0.0, 1.0)
    assert viewer.get_pan()[1] == pytest.approx(pan_y)
    assert _visible(viewer)[0][0] == pytest.approx(-0.5, abs=0.5)


def test_panned_beyond_the_image():
    # panned so far that the image is off the window: the extent includes
    # the visible range, and the scrollbar can bring the image back
    viewer = _viewer()
    viewer.scale_to(2.0, 2.0)
    viewer.set_pan(-300, 300)
    res = viewer.calc_pan_pct()
    assert res.thm_pct_x < 0.25
    assert res.scr_pct_x == pytest.approx(0.0)
    viewer.pan_by_scroll_pct(1.0, res.scr_pct_y)
    x_max = viewer.get_limits()[1][0]
    assert _visible(viewer)[0][1] == pytest.approx(x_max, abs=0.5)


def test_pan_pct_unchanged():
    # (the pan position as a ratio of the limits, used by the pan mode,
    # is as before)
    viewer = _viewer()
    viewer.scale_to(2.0, 2.0)
    viewer.pan_by_pct(0.0, 1.0)
    (x_min, y_min), (x_max, y_max) = [lim[:2] for lim in viewer.get_limits()]
    np.testing.assert_allclose(viewer.get_pan()[:2], (x_min, y_max))
    res = viewer.calc_pan_pct()
    assert res.pan_pct_x == pytest.approx(0.0)
    assert res.pan_pct_y == pytest.approx(1.0)


# -------------------------------------------------------- a PlotView --

def _plotview(limits, ranges):
    pv = PlotViewBase.__new__(PlotViewBase)
    pv.logger = logger
    state = dict(ranges=[list(r) for r in ranges])

    def panset_xy(x, y):
        for i, ctr in enumerate((x, y)):
            lo, hi = state['ranges'][i]
            half = (hi - lo) / 2.0
            state['ranges'][i] = [ctr - half, ctr + half]

    pv.get_limits = lambda: limits
    pv.get_ranges = lambda: [list(r) for r in state['ranges']]
    pv.get_pan = lambda: [sum(r) / 2.0 for r in state['ranges']]
    pv.panset_xy = panset_xy
    return pv


def test_plotview_all_visible():
    pv = _plotview([(0, 0), (100, 10)], [(-10, 110), (0, 10)])
    res = pv.calc_pan_pct()
    assert res.thm_pct_x == 1.0 and res.thm_pct_y == 1.0
    assert res.scr_pct_x == 0.0 and res.scr_pct_y == 0.0


def test_plotview_round_trip():
    pv = _plotview([(0, 0), (100, 10)], [(30, 55), (0, 10)])
    res = pv.calc_pan_pct()
    assert res.thm_pct_x == pytest.approx(0.25)
    assert res.scr_pct_x == pytest.approx(0.4)
    pv.pan_by_scroll_pct(1.0, 0.0)
    assert pv.get_ranges()[0] == pytest.approx([75, 100])
    assert pv.get_ranges()[1] == pytest.approx([0, 10])
