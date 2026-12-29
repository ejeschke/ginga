#
# test_zoom_fit_on_resize.py -- the zoom_fit_on_resize setting of a viewer
#
"""With the setting on, a viewer is zoomed to fit when its window is resized,
but not when scrollbars that appear or disappear change the window's size.
"""
import logging
import os

import numpy as np
import pytest

from ginga import AstroImage
from ginga.pilw.ImageViewPil import CanvasView

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

logger = logging.getLogger('test_zoom_fit_on_resize')

# thickness of the scrollbars of the simulated frame
THICK = 15


def _set_image(viewer, shape=(1000, 1000)):
    image = AstroImage.AstroImage(logger=logger)
    image.set_data(np.zeros(shape, dtype=np.float32))
    viewer.set_image(image)


def _viewer(fit=True):
    viewer = CanvasView(logger=logger)
    viewer.enable_autocuts('off')
    viewer.get_settings().set(zoom_fit_on_resize=fit)
    _set_image(viewer)
    return viewer


def _zoom(viewer, factor):
    viewer.scale_to(*[s * factor for s in viewer.get_scale_xy()])


def _framed(viewer, size, bars=False):
    # what a ScrolledView does: report its size, then resize the window
    viewer.set_frame_size(size, size)
    size -= THICK if bars else 0
    viewer.configure(size, size)


def test_off_by_default():
    viewer = CanvasView(logger=logger)
    assert viewer.get_settings()['zoom_fit_on_resize'] is False


def test_off_keeps_scale():
    viewer = _viewer(fit=False)
    viewer.configure(100, 100)
    scale = viewer.get_scale()
    viewer.configure(500, 500)
    assert viewer.get_scale() == scale


def test_no_frame():
    # a viewer without a ScrolledView: fits at every resize
    viewer = _viewer()
    viewer.configure(50, 50)
    assert viewer.get_scale() == pytest.approx(0.05)
    viewer.configure(500, 500)
    assert viewer.get_scale() == pytest.approx(0.5)
    _zoom(viewer, 2.0)
    viewer.configure(500, 500)
    assert viewer.get_scale() == pytest.approx(1.0)
    viewer.configure(505, 505)
    assert viewer.get_scale() == pytest.approx(0.505)


def test_scrollbars_keep_zoom():
    viewer = _viewer()
    _framed(viewer, 600)
    _zoom(viewer, 1.1)
    _framed(viewer, 600, bars=True)
    assert viewer.get_scale() == pytest.approx(0.66)
    _zoom(viewer, 0.5)
    _framed(viewer, 600)
    assert viewer.get_scale() == pytest.approx(0.33)


def test_scrollbars_keep_pan():
    viewer = _viewer()
    _framed(viewer, 600, bars=True)
    viewer.set_pan(100, 100)
    _framed(viewer, 600)
    np.testing.assert_allclose(viewer.get_pan()[:2], (100, 100))


def test_small_frame_resize_fits():
    # even one smaller than the scrollbars
    viewer = _viewer()
    _framed(viewer, 600)
    _zoom(viewer, 1.1)
    _framed(viewer, 603)
    assert viewer.get_scale() == pytest.approx(0.603)


def test_fit_uses_the_space_of_scrollbars():
    viewer = _viewer()
    _framed(viewer, 600, bars=True)
    _zoom(viewer, 2.0)
    viewer.zoom_fit()
    assert viewer.get_scale() == pytest.approx(0.585)
    _framed(viewer, 600)
    assert viewer.get_scale() == pytest.approx(0.6)
    # scrollbars that appear don't fit it again, or it could go on forever
    _framed(viewer, 600, bars=True)
    assert viewer.get_scale() == pytest.approx(0.6)


def test_frame_size_reported_late():
    # (pg can report it after the window is configured)
    viewer = _viewer()
    viewer.configure(600, 600)
    viewer.set_frame_size(600, 600)
    _zoom(viewer, 1.1)
    _framed(viewer, 600, bars=True)
    assert viewer.get_scale() == pytest.approx(0.66)


def test_autozoom_once_not_used_up():
    viewer = CanvasView(logger=logger)
    viewer.enable_autocuts('off')
    viewer.get_settings().set(zoom_fit_on_resize=True, autozoom='once')
    viewer.configure(500, 500)
    assert viewer.get_settings()['autozoom'] == 'once'
    _set_image(viewer)
    assert viewer.get_scale() == pytest.approx(0.5)
    assert viewer.get_settings()['autozoom'] == 'off'


@pytest.mark.parametrize('shape', [(1000, 1000), (600, 1000)])
def test_qt_auto_scrollbars(shape):
    try:
        from qtpy import QtCore, QtWidgets
        from ginga.qtw.ImageViewQt import CanvasView as QtCanvasView
        from ginga.qtw.ImageViewQt import ScrolledView
    except Exception:
        pytest.skip("no usable qt binding")

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def pump():
        timer = QtCore.QElapsedTimer()
        timer.start()
        while timer.elapsed() < 150:
            app.processEvents()
            QtCore.QThread.msleep(2)

    viewer = QtCanvasView(logger)
    viewer.get_settings().set(zoom_fit_on_resize=True)
    sizes = []
    viewer.add_callback('configure', lambda v, wd, ht: sizes.append((wd, ht)))
    sv = ScrolledView(viewer)
    sv.scroll_bars(horizontal='auto', vertical='auto')
    _set_image(viewer, shape=shape)
    try:
        # mapped very small, then grows
        sv.resize(60, 60)
        sv.show()
        pump()
        sv.resize(600, 600)
        pump()
        full = viewer.get_window_size()
        fit = min(full) / 1000
        assert viewer.get_scale() == pytest.approx(fit)

        # zoom in and out, one step at a time
        for i in range(1, 7):
            _zoom(viewer, 1.1)
            pump()
            assert viewer.get_scale() == pytest.approx(fit * 1.1 ** i)
        assert viewer.get_window_size() != full
        for i in range(5, -4, -1):
            _zoom(viewer, 1 / 1.1)
            pump()
            assert viewer.get_scale() == pytest.approx(fit * 1.1 ** i)
        assert viewer.get_window_size() == full

        # an explicit fit when zoomed in fills the window
        _zoom(viewer, 3.0)
        pump()
        viewer.zoom_fit()
        pump()
        assert viewer.get_window_size() == full
        assert viewer.get_scale() == pytest.approx(fit)

        # resized by the user when zoomed in
        _zoom(viewer, 3.0)
        pump()
        sv.resize(800, 800)
        pump()
        assert viewer.get_scale() == pytest.approx(
            min(viewer.get_window_size()) / 1000)

        # and it settles
        sizes.clear()
        pump()
        assert sizes == []
    finally:
        sv.close()
        sv.deleteLater()
        pump()


# -- zoom_fit() before the size of the window is known --

def test_fit_before_size():
    # fitted when the size is known, but only the first time
    viewer = _viewer(fit=False)
    viewer.configure(100, 100)
    assert viewer.get_scale() == pytest.approx(0.1)
    viewer.configure(500, 500)
    assert viewer.get_scale() == pytest.approx(0.1)


def test_fit_before_size_desired_size():
    # the desired size isn't the size of the window
    viewer = CanvasView(logger=logger)
    viewer.enable_autocuts('off')
    viewer.set_desired_size(50, 50)
    _set_image(viewer)
    assert viewer.get_scale() == pytest.approx(0.05)
    viewer.set_desired_size(60, 60)
    viewer.configure(500, 500)
    assert viewer.get_scale() == pytest.approx(0.5)


def test_fit_before_size_autozoom_once():
    viewer = CanvasView(logger=logger)
    viewer.enable_autocuts('off')
    viewer.enable_autozoom('once')
    _set_image(viewer)
    viewer.configure(100, 100)
    assert viewer.get_scale() == pytest.approx(0.1)
    # used up
    _set_image(viewer, shape=(200, 200))
    assert viewer.get_scale() == pytest.approx(0.1)


@pytest.mark.parametrize('scale', [2.0, 1.0, 0.3])
def test_fit_before_size_scale_set(scale):
    # (1.0 is the scale it has already)
    viewer = _viewer(fit=False)
    viewer.scale_to(scale, scale)
    assert viewer.get_scale() == scale
    viewer.configure(100, 100)
    assert viewer.get_scale() == scale


def test_fit_before_size_setting_changed():
    viewer = _viewer(fit=False)
    viewer.get_settings().set(scale=(3.0, 3.0))
    viewer.configure(100, 100)
    assert viewer.get_scale() == 3.0


def test_fit_before_size_pan_set():
    viewer = _viewer(fit=False)
    viewer.set_pan(10.0, 20.0)
    scale = viewer.get_scale()
    viewer.configure(100, 100)
    assert tuple(viewer.get_pan()[:2]) == (10.0, 20.0)
    assert viewer.get_scale() == scale


def test_fit_before_size_axis():
    viewer = CanvasView(logger=logger)
    viewer.enable_autocuts('off')
    viewer.enable_autozoom('off')
    _set_image(viewer, shape=(1000, 500))
    viewer.zoom_fit(axis='x')
    viewer.configure(100, 100)
    assert viewer.get_scale_xy()[0] == pytest.approx(0.2)
