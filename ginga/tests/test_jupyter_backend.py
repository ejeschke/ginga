#
# test_jupyter_backend.py -- the Jupyter (ipywidgets) viewer backend
#
"""The Jupyter backend draws on an ipywidgets Image widget and gets its
mouse and keyboard events from an ipyevents Event listener on it.

These tests use the real widget models (which work without a running
notebook: the front end is what is missing), and deliver events the way
ipyevents does, as the messages its front end sends.  Deferred redraws and
other timers run on the kernel's asyncio event loop: most tests redraw
explicitly, and those of the timers run a loop of their own.
"""
import asyncio
import io
import logging
import threading
import time

import numpy as np
import pytest

widgets = pytest.importorskip('ipywidgets')
pytest.importorskip('ipyevents')

from PIL import Image  # noqa: E402

from ginga.web.jupyterw import JpHelp  # noqa: E402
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
    viewer.add_callback('key-press', lambda v, event: got.append(event.key))
    _send(viewer, type='keydown', key=key, code=code)
    assert got == [name]


@pytest.mark.parametrize('dom_button, button', [(0, 0x1), (1, 0x2),
                                                (2, 0x4)])
def test_mouse_buttons(dom_button, button):
    viewer = _viewer()
    viewer.load_data(np.zeros((40, 40), dtype=np.float32))
    got = []
    viewer.add_callback('button-press',
                        lambda v, event: got.append(event.button))
    _send(viewer, type='mousedown', dataX=5, dataY=5, button=dom_button)
    assert got == [button]


# ---------------------------------------------------------- timers --

def test_deferred_redraw_on_the_event_loop():
    # (as in a notebook: the viewer is used from code running on the
    # kernel's event loop, and its deferred redraws run there)
    async def main():
        viewer = _viewer()
        viewer.load_data(np.arange(2500, dtype=np.float32).reshape(50, 50))
        viewer.redraw_now()
        before = viewer.get_widget().value
        viewer.set_color_map('rainbow3')
        viewer.redraw(whence=0)
        # (deferred: not redrawn yet)
        deferred = viewer.get_widget().value == before
        await asyncio.sleep(viewer.defer_lagtime + 0.2)
        return deferred, before, viewer.get_widget().value

    deferred, before, after = asyncio.run(main())
    assert deferred
    assert after != before


def test_onscreen_message_is_cleared_on_the_event_loop():
    async def main():
        viewer = _viewer()
        viewer.load_data(np.zeros((50, 50), dtype=np.float32))
        viewer.onscreen_message("hello", delay=0.1)
        shown = viewer.msgtask.is_set()
        await asyncio.sleep(0.3)
        return shown, viewer.msgtask.is_set()

    shown, still_set = asyncio.run(main())
    assert shown and not still_set


def test_timer_set_and_stopped_from_another_thread():
    async def main():
        fired = []
        timer = JpHelp.Timer()
        timer.add_callback('expired', lambda t: fired.append(time.time()))
        # (the timer belongs to this loop once it is first used here)
        timer.stop()

        # set from another thread: it expires on the loop
        t0 = time.time()
        threading.Thread(target=timer.set, args=(0.05,)).start()
        await asyncio.sleep(0.3)
        n_fired = len(fired)
        delay = fired[0] - t0 if fired else None

        # set, then stopped from another thread before it expires
        timer.set(0.2)
        threading.Thread(target=timer.stop).start()
        await asyncio.sleep(0.4)
        return n_fired, delay, len(fired)

    n_fired, delay, n_after_stop = asyncio.run(main())
    assert n_fired == 1 and delay >= 0.04
    assert n_after_stop == 1
