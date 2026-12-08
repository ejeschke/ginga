#
# test_jupyter_backend.py -- the Jupyter (ipywidgets) viewer backend
#
"""The Jupyter backend draws on an ipywidgets Image widget and gets its
mouse and keyboard events from an ipyevents Event listener on it.

These tests use the real widget models (which work without a running
notebook: the front end is what is missing), and deliver events the way
ipyevents does, as the messages its front end sends.  Deferred redraws use
a timer on the notebook's event loop, which isn't running here, so the
tests redraw explicitly.
"""
import io
import logging

import numpy as np
import pytest

widgets = pytest.importorskip('ipywidgets')
pytest.importorskip('ipyevents')

from PIL import Image  # noqa: E402

from ginga.web.jupyterw.ImageViewJpw import EnhancedCanvasView  # noqa: E402

logger = logging.getLogger('test_jupyter_backend')


def _viewer(wd=300, ht=200, fmt='png'):
    jp_img = widgets.Image(format=fmt, width=wd, height=ht)
    viewer = EnhancedCanvasView(logger=logger)
    viewer.set_widget(jp_img)
    viewer.get_bindings().enable_all(True)
    return viewer


def _send(viewer, **event):
    # (as the ipyevents front end does: a custom message to the listener)
    viewer.jp_evt._handle_custom_msg(event, [])


def _picture(viewer):
    viewer.redraw_now()
    return np.asarray(Image.open(io.BytesIO(viewer.get_widget().value))
                      .convert('RGB'))


def _top_half_bright(viewer, shape=(100, 100)):
    # an image whose top half (the higher rows of the data) is white
    data = np.zeros(shape, dtype=np.float32)
    data[shape[0] // 2:, :] = 1.0
    viewer.set_color_map('gray')
    viewer.enable_autocuts('off')
    viewer.load_data(data)
    viewer.cut_levels(0.0, 1.0)
    viewer.zoom_fit()


# --------------------------------------------------------- drawing --

def test_window_is_the_size_of_the_widget():
    viewer = _viewer(320, 240)
    assert viewer.get_window_size() == (320, 240)


@pytest.mark.parametrize('fmt', ['png', 'jpeg'])
def test_picture_on_the_widget(fmt):
    viewer = _viewer(fmt=fmt)
    viewer.load_data(np.zeros((50, 60), dtype=np.float32))
    viewer.redraw_now()
    img = Image.open(io.BytesIO(viewer.get_widget().value))
    assert img.format == fmt.upper()
    assert img.size == (300, 200)


def test_picture_is_right_side_up():
    viewer = _viewer()
    _top_half_bright(viewer)
    pic = _picture(viewer)
    # (the window center, above and below the middle of the image)
    assert pic[60, 150].mean() > 200
    assert pic[140, 150].mean() < 50


# ---------------------------------------------------------- events --

def test_motion_reports_the_cursor():
    viewer = _viewer()
    viewer.load_data(np.zeros((400, 400), dtype=np.float32))
    viewer.scale_to(1.0, 1.0)
    viewer.set_pan(199.5, 199.5)
    got = []
    viewer.add_callback('cursor-changed',
                        lambda v, btn, x, y: got.append((x, y)))
    _send(viewer, type='mousemove', dataX=10, dataY=20, button=0)
    # (window 300x200 centered on the pan position; Y up in the data)
    np.testing.assert_allclose(got[-1], (199.5 - 140, 199.5 + 80))


def test_drag_in_pan_mode_moves_the_image():
    viewer = _viewer()
    viewer.load_data(np.zeros((400, 400), dtype=np.float32))
    viewer.scale_to(2.0, 2.0)
    viewer.set_pan(199.5, 199.5)
    viewer.get_bindings().set_mode(viewer, 'pan', mode_type='locked')
    _send(viewer, type='mousedown', dataX=150, dataY=100, button=0)
    _send(viewer, type='mousemove', dataX=170, dataY=110, button=0)
    _send(viewer, type='mouseup', dataX=170, dataY=110, button=0)
    # dragged 20 right and 10 down (at 2x): the image moved with it
    np.testing.assert_allclose(viewer.get_pan()[:2], (189.5, 204.5))


def test_wheel_pans():
    # (the deltas of a wheel event are taken as a pan gesture)
    viewer = _viewer()
    viewer.load_data(np.zeros((400, 400), dtype=np.float32))
    viewer.scale_to(1.0, 1.0)
    viewer.set_pan(199.5, 199.5)
    _send(viewer, type='wheel', dataX=150, dataY=100, deltaX=0, deltaY=30)
    pan_x, pan_y = viewer.get_pan()[:2]
    assert pan_x == pytest.approx(199.5)
    assert pan_y != pytest.approx(199.5)


@pytest.mark.parametrize('key, code, scale', [('1', 'Digit1', 1.0),
                                              ('2', 'Digit2', 2.0)])
def test_key_zooms(key, code, scale):
    viewer = _viewer()
    viewer.load_data(np.zeros((400, 400), dtype=np.float32))
    viewer.zoom_fit()
    _send(viewer, type='mouseenter', dataX=150, dataY=100)
    _send(viewer, type='keydown', key=key, code=code)
    _send(viewer, type='keyup', key=key, code=code)
    assert viewer.get_scale() == pytest.approx(scale)


@pytest.mark.parametrize('code, key, name', [
    ('ArrowLeft', 'ArrowLeft', 'left'),
    ('ShiftLeft', 'Shift', 'shift_l'),
    ('Space', ' ', 'space'),
    ('Quote', "'", 'singlequote'),
    ('KeyA', 'a', 'a'),
])
def test_key_names(code, key, name):
    viewer = _viewer()
    got = []
    viewer.add_callback('key-press', lambda v, keyname: got.append(keyname))
    _send(viewer, type='keydown', key=key, code=code)
    assert got == [name]


@pytest.mark.parametrize('dom_button, button', [(0, 0x1), (1, 0x2),
                                                (2, 0x4)])
def test_mouse_buttons(dom_button, button):
    viewer = _viewer()
    viewer.load_data(np.zeros((40, 40), dtype=np.float32))
    got = []
    viewer.add_callback('button-press', lambda v, btn, x, y: got.append(btn))
    _send(viewer, type='mousedown', dataX=5, dataY=5, button=dom_button)
    assert got == [button]
