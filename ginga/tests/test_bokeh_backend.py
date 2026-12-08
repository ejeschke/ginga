#
# test_bokeh_backend.py -- the Bokeh viewer backend
#
"""The Bokeh backend draws the viewer's picture as an RGBA image glyph on a
Bokeh figure (the size of the window, in plot coordinates 0..width and
0..height), and gets mouse events from the figure.

These tests use a real figure, in a fresh Bokeh document (no server is
needed: the browser is what is missing), and deliver events the way a
Bokeh server does, by triggering them on the figure.
"""
import logging
import time

import numpy as np
import pytest

pytest.importorskip('bokeh')

from bokeh import events  # noqa: E402
from bokeh.document import Document  # noqa: E402
from bokeh.io import curdoc  # noqa: E402
from bokeh.io.doc import set_curdoc  # noqa: E402
from bokeh.plotting import figure  # noqa: E402

from ginga import AstroImage  # noqa: E402
from ginga.web.bokehw.ImageViewBokeh import CanvasView  # noqa: E402

logger = logging.getLogger('test_bokeh_backend')


@pytest.fixture(autouse=True)
def fresh_document():
    # (set_figure adds a periodic callback to the current document)
    old = curdoc()
    set_curdoc(Document())
    yield
    set_curdoc(old)


def _viewer(wd=300, ht=200):
    fig = figure(x_range=[0, wd], y_range=[0, ht], width=wd, height=ht,
                 tools="")
    viewer = CanvasView(logger=logger)
    viewer.set_figure(fig)
    viewer.get_bindings().enable_all(True)
    return viewer


def _load(viewer, data):
    image = AstroImage.AstroImage(logger=logger)
    image.set_data(data)
    viewer.set_image(image)


def _send(viewer, event_class, sx, sy, **kwargs):
    # (as a Bokeh server does; the plot coordinates of a point are those of
    # the figure's ranges, 0..width and 0..height, with Y up)
    fig = viewer.get_figure()
    ht = fig.height
    event = event_class(fig, sx=sx, sy=sy, x=sx, y=ht - sy, **kwargs)
    fig._trigger_event(event)


def _picture(viewer):
    # the RGBA pixels of the image glyph, top row first
    viewer.redraw_now()
    data = viewer.d_src.data['image'][0]
    ht, wd = data.shape
    rgba = np.ascontiguousarray(data).view(np.uint8).reshape(ht, wd, 4)
    # (a Bokeh image glyph has its first row at the bottom)
    return np.flipud(rgba)


# --------------------------------------------------------- drawing --

def test_window_is_the_size_of_the_figure():
    viewer = _viewer(320, 240)
    assert viewer.get_window_size() == (320, 240)


def test_set_figure_adds_a_timer():
    _viewer()
    assert len(curdoc().session_callbacks) == 1


def test_picture_on_the_figure():
    viewer = _viewer()
    _load(viewer, np.zeros((50, 60), dtype=np.float32))
    viewer.redraw_now()
    glyph = viewer.bkimage.glyph
    assert (glyph.x, glyph.y, glyph.dw, glyph.dh) == (0, 0, 300, 200)
    data = viewer.d_src.data['image'][0]
    assert data.dtype == np.uint32 and data.shape == (200, 300)


def test_picture_is_right_side_up():
    viewer = _viewer()
    data = np.zeros((100, 100), dtype=np.float32)
    data[50:, :] = 1.0
    viewer.set_color_map('gray')
    viewer.enable_autocuts('off')
    _load(viewer, data)
    viewer.cut_levels(0.0, 1.0)
    viewer.zoom_fit()
    pic = _picture(viewer)
    # (the window center, above and below the middle of the image)
    assert pic[60, 150, :3].mean() > 200
    assert pic[140, 150, :3].mean() < 50
    assert np.all(pic[..., 3] == 255)


def test_deferred_redraw_by_the_timer():
    viewer = _viewer()
    _load(viewer, np.arange(2500, dtype=np.float32).reshape(50, 50))
    viewer.redraw_now()
    before = viewer.d_src.data['image'][0].copy()
    viewer.set_color_map('rainbow3')
    viewer.redraw(whence=0)
    time.sleep(viewer.defer_lagtime + 0.05)
    viewer.timer_cb()
    assert not np.array_equal(viewer.d_src.data['image'][0], before)


# ---------------------------------------------------------- events --

def _centered(viewer, scale=1.0):
    _load(viewer, np.zeros((400, 400), dtype=np.float32))
    viewer.scale_to(scale, scale)
    viewer.set_pan(199.5, 199.5)


def test_motion_reports_the_cursor():
    viewer = _viewer()
    _centered(viewer)
    got = []
    viewer.add_callback('cursor-changed',
                        lambda v, btn, x, y: got.append((x, y)))
    _send(viewer, events.MouseMove, 10, 20)
    # (window 300x200 centered on the pan position; Y up in the data)
    np.testing.assert_allclose(got[-1], (199.5 - 140, 199.5 + 80))


def test_tap_is_at_the_cursor():
    viewer = _viewer()
    _centered(viewer)
    got = []
    viewer.add_callback('button-press', lambda v, event:
                        got.append((event.data_x, event.data_y)))
    _send(viewer, events.Tap, 10, 20)
    np.testing.assert_allclose(got[-1], (199.5 - 140, 199.5 + 80))


def test_drag_in_pan_mode_moves_the_image():
    viewer = _viewer()
    _centered(viewer, scale=2.0)
    viewer.get_bindings().set_mode(viewer, 'pan', mode_type='locked')
    _send(viewer, events.PanStart, 150, 100)
    _send(viewer, events.Pan, 170, 110, delta_x=20, delta_y=10)
    _send(viewer, events.PanEnd, 170, 110)
    # dragged 20 right and 10 down (at 2x): the image moved with it
    np.testing.assert_allclose(viewer.get_pan()[:2], (189.5, 204.5))


def test_wheel_zooms():
    viewer = _viewer()
    _centered(viewer)
    _send(viewer, events.MouseWheel, 150, 100, delta=1)
    assert viewer.get_scale() > 1.0
    _send(viewer, events.MouseWheel, 150, 100, delta=-1)
    _send(viewer, events.MouseWheel, 150, 100, delta=-1)
    assert viewer.get_scale() < 1.0


def test_wheel_is_at_the_cursor():
    # the wheel reports the position of the cursor (e.g. for zooming at
    # the cursor)
    viewer = _viewer()
    _centered(viewer)
    got = []
    viewer.add_callback('scroll', lambda v, event:
                        got.append((event.data_x, event.data_y)))
    _send(viewer, events.MouseWheel, 10, 20, delta=1)
    np.testing.assert_allclose(got[-1], (199.5 - 140, 199.5 + 80))
