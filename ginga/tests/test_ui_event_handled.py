"""Tests that a high-level callback handles its event by accepting it
(``event.accept()``), as well as by returning True: the event is not passed
on to the canvases below, nor to the viewer, nor made again for the
modeless binding, and the bindings report it to the viewer widget as
handled.
"""

import logging
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# Import the backend directly: ginga.gw.Widgets binds a toolkit at
# import time, so what it offers depends on whether an earlier import
# already fixed the family.
from ginga.events import DropEvent  # noqa: E402
from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402
from ginga.qtw.ImageViewQt import CanvasView  # noqa: E402
from ginga.canvas.types.layer import DrawingCanvas  # noqa: E402
from ginga import events  # noqa: E402

logger = logging.getLogger('test_ui_event_handled')
logger.addHandler(logging.NullHandler())


@pytest.fixture(scope='module')
def app():
    # NOTE: a second QApplication in one process comes up with no
    # screens attached, so reuse whatever another test module already
    # created rather than building a second ginga Application
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


@pytest.fixture
def viewer(app):
    """A viewer with two active canvases (layers) above its own."""
    viewer = CanvasView(logger)
    viewer.configure_surface(200, 200)
    viewer.calls = []
    viewer.layers = {}
    for name in ('bottom', 'top'):
        canvas = DrawingCanvas()
        viewer.get_canvas().add(canvas)
        canvas.ui_set_active(True, viewer=viewer)
        viewer.layers[name] = canvas
    return viewer


def handler(viewer, name, how):
    """A callback that records that it was called, as `name`, and handles
    the event `how`: by 'accept', 'return' (True) or not ('ignore')."""
    def callback(obj, event, *args):
        viewer.calls.append(name)
        if how == 'accept':
            event.accept()
        elif how == 'return':
            return True
    return callback


def click(viewer):
    """Click the left button in `viewer`, as its widget does (with the
    low-level event objects); returns what the bindings report to it."""
    bm = viewer.get_bindmap()
    res = bm.window_button_press(viewer, events.PointEvent(
        button=0x1, state='down', modifiers=frozenset(), data_x=10.,
        data_y=10., viewer=viewer))
    bm.window_button_release(viewer, events.PointEvent(
        button=0x1, state='up', modifiers=frozenset(), data_x=10.,
        data_y=10., viewer=viewer))
    return res


@pytest.mark.parametrize('how', ['accept', 'return'])
def test_handled_on_a_canvas_stops_there(viewer, how):
    viewer.layers['top'].add_callback(
        'cursor-down', handler(viewer, 'top', how))
    viewer.layers['bottom'].add_callback(
        'cursor-down', handler(viewer, 'bottom', 'ignore'))
    viewer.add_callback('cursor-down', handler(viewer, 'viewer', 'ignore'))
    res = click(viewer)
    assert viewer.calls == ['top'], \
        "an event handled (%s) on the top canvas is not passed on: %s" % (
            how, viewer.calls)
    assert res, "the bindings report the event as handled (%s)" % how


def test_not_handled_is_passed_down(viewer):
    viewer.layers['top'].add_callback(
        'cursor-down', handler(viewer, 'top', 'ignore'))
    viewer.layers['bottom'].add_callback(
        'cursor-down', handler(viewer, 'bottom', 'accept'))
    viewer.add_callback('cursor-down', handler(viewer, 'viewer', 'ignore'))
    res = click(viewer)
    assert viewer.calls == ['top', 'bottom'], \
        "an event not handled is passed to the canvas below, until one " \
        "accepts it: %s" % viewer.calls
    assert res, "the bindings report the event as handled"


def test_not_handled_reaches_the_viewer(viewer):
    viewer.layers['top'].add_callback(
        'cursor-down', handler(viewer, 'top', 'ignore'))
    viewer.add_callback('cursor-down', handler(viewer, 'viewer', 'ignore'))
    res = click(viewer)
    assert viewer.calls == ['top', 'viewer'], \
        "an event no canvas handles reaches the viewer: %s" % viewer.calls
    assert not res, "the bindings report the event as not handled"


@pytest.mark.parametrize('how', ['accept', 'return', 'ignore'])
def test_handled_stops_the_modeless_binding(viewer, how):
    # with no mode, a scroll is made as 'scroll-none', and then as the
    # callback of its modeless binding ('zoom-scroll' by default)
    bd = viewer.get_bindings()
    bd.enable_zoom(False)
    viewer.layers['top'].add_callback(
        'scroll-none', handler(viewer, 'scroll-none', how))
    viewer.add_callback('zoom-scroll', handler(viewer, 'zoom-scroll',
                                               'ignore'))
    bm = viewer.get_bindmap()
    res = bm.window_scroll(viewer, events.ScrollEvent(
        button=0, state='scroll', modifiers=frozenset(), direction=0.,
        amount=1., data_x=10., data_y=10., viewer=viewer))
    if how == 'ignore':
        assert viewer.calls == ['scroll-none', 'zoom-scroll'], \
            "a scroll not handled is made for the modeless binding: %s" % (
                viewer.calls)
    else:
        assert viewer.calls == ['scroll-none'], \
            "a scroll handled (%s) is not made for the modeless binding: " \
            "%s" % (how, viewer.calls)
        assert res, "the bindings report the scroll as handled (%s)" % how


@pytest.mark.parametrize('how', ['accept', 'return', 'ignore'])
def test_drop_event(viewer, how):
    # a drop that is not handled by the canvases reaches the viewer
    def cb(name):
        def _cb(obj, drop):
            assert drop.contents['body'] == ['file:///a.fits']
            viewer.calls.append(name)
            if how == 'accept':
                drop.accept()
            return how == 'return'
        return _cb

    viewer.layers['top'].add_callback('drag-drop', cb('top'))
    viewer.add_callback('drag-drop', cb('viewer'))
    drop = DropEvent()
    drop.set_uris(['file:///a.fits'])
    res = viewer.make_ui_callback_viewer(viewer, 'drag-drop', drop)
    assert viewer.calls == (['top', 'viewer'] if how == 'ignore' else ['top'])
    assert bool(res) == (how != 'ignore')
