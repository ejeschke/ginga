"""Tests that image and plot viewers follow the size of their widget, which
is reported by the 'map' and 'resize' callbacks with an event object.
"""

import logging
import os
import subprocess
import sys

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
    from ginga.qtw import Widgets
    from ginga.qtw.QtHelp import QtGui
    from ginga.qtw.ImageViewQt import CanvasView
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding
    pytest.skip("no usable qt binding", allow_module_level=True)

from ginga import events  # noqa: E402


@pytest.fixture
def viewer():
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return CanvasView(logging.getLogger('test_viewer_resize'))


def test_image_viewer(viewer):
    """The backing pixmap grows with the window."""
    # (a renderer that needs one)
    viewer.choose_renderer('pil')
    for name, klass, size in (('map', events.MapEvent, 200),
                              ('resize', events.ResizeEvent, 900)):
        viewer.make_callback(name, klass(width=size, height=size,
                                         viewer=viewer))
        assert viewer.get_window_size() == (size, size)
        assert viewer.pixmap.width() >= size
        assert viewer.pixmap.height() >= size


@pytest.mark.parametrize('name, klass', [('map', events.MapEvent),
                                         ('resize', events.ResizeEvent)])
def test_unknown_size(viewer, name, klass):
    """A size of 0 means that the widget isn't shown yet."""
    viewer.configure_window(300, 200)
    viewer.make_callback(name, klass(width=0, height=0, viewer=viewer))
    assert viewer.get_window_size() == (300, 200)


def test_plot_viewer():
    """A plot viewer makes 'map' and 'resize' callbacks, and 'configure'
    ones (which adjust the fonts and draw the plot again)."""
    pytest.importorskip('matplotlib')
    # NOTE: in a process of its own, because the plot viewer needs a
    # toolkit to be chosen, which is for the whole process
    code = """
import logging
from types import SimpleNamespace
import ginga.toolkit
ginga.toolkit.use('qt')
from ginga.gw import Plot, Widgets
from ginga.plot.PlotView import CanvasView

app = Widgets.Application()
viewer = CanvasView(logger=logging.getLogger('test'))
widget = Plot.PlotWidget(viewer)
viewer.defer_resize = False
seen = []
for name in ('map', 'resize'):
    viewer.add_callback(name, lambda viewer, event: seen.append(
        (type(event).__name__, event.width, event.height)))
viewer.add_callback('configure', lambda viewer, wd, ht: seen.append(
    ('configure', wd, ht)))
# what matplotlib calls
viewer.resize_event(SimpleNamespace(width=400, height=300))
assert ('MapEvent', 400, 300) in seen
assert ('ResizeEvent', 400, 300) in seen
assert ('configure', 400, 300) in seen
seen.clear()
viewer.resize_event(SimpleNamespace(width=500, height=200))
assert sorted(seen) == [('ResizeEvent', 500, 200), ('configure', 500, 200)]
assert viewer.get_window_size() == (500, 200)
"""
    res = subprocess.run([sys.executable, '-c', code], capture_output=True,
                         text=True, timeout=60)
    assert res.returncode == 0, res.stderr
