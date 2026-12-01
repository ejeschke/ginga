"""Tests for the minimum pane sizes of qt Splitters."""

import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("no usable qt binding", allow_module_level=True)

from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402
from qtpy.QtTest import QTest  # noqa: E402


@pytest.fixture(scope='module')
def app():
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


def _splitter(app, orientation='horizontal', min_px=None):
    # the middle pane holds contents much wider than its minimum
    sp = Widgets.Splitter(orientation=orientation)
    kids = []
    for i in range(3):
        box = Widgets.HBox() if orientation == 'horizontal' else \
            Widgets.VBox()
        for j in range(6 if i == 1 else 1):
            box.add_widget(Widgets.Button(f"Button number {j}"))
        sp.add_widget(box)
        kids.append(box)
    if min_px is not None:
        sp.set_minimum_size(kids[1], min_px)
    win = QtGui.QWidget()
    win.resize(800, 800)
    win.setLayout(QtGui.QVBoxLayout())
    win.layout().addWidget(sp.get_widget())
    win.show()
    _settle(win)
    return win, sp, kids


def _settle(win):
    # a window can be resized after it is shown -- grown to fit its
    # contents or shrunk to fit the screen -- and a splitter scales all
    # its panes when that happens; wait for the size to stop changing
    QTest.qWaitForWindowExposed(win)
    last, same = None, 0
    for i in range(100):
        QTest.qWait(20)
        size = (win.width(), win.height())
        same = same + 1 if size == last else 0
        if same >= 5:
            break
        last = size


def _set_sizes(win, sp, sizes):
    sp.set_sizes(sizes)
    _settle(win)
    return sp.get_sizes()


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_minimum_size_zero_lets_the_pane_close(app, orientation):
    win, sp, kids = _splitter(app, orientation, min_px=0)
    assert _set_sizes(win, sp, [400, 0, 400])[1] == 0
    # it is not the contents' minimum that holds the pane open
    assert sp.widget.isCollapsible(1)


def test_minimum_size_is_a_floor(app):
    win, sp, kids = _splitter(app, min_px=200)
    # exactly the minimum given, not the contents' (much wider) one
    assert _set_sizes(win, sp, [400, 0, 400])[1] == 200
    assert not sp.widget.isCollapsible(1)


def test_not_a_child(app):
    win, sp, kids = _splitter(app)
    with pytest.raises(KeyError):
        sp.set_minimum_size(Widgets.VBox(), 0)
