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


@pytest.fixture(scope='module')
def app():
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


def _splitter(app, orientation='horizontal'):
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
    win = QtGui.QWidget()
    win.resize(1500, 1500)
    win.setLayout(QtGui.QVBoxLayout())
    win.layout().addWidget(sp.get_widget())
    win.show()
    app.processEvents()
    return win, sp, kids


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_minimum_size_zero_lets_the_pane_close(app, orientation):
    win, sp, kids = _splitter(app, orientation)
    sp.set_minimum_size(kids[1], 0)
    sp.set_sizes([700, 0, 700])
    app.processEvents()
    assert sp.get_sizes()[1] == 0
    # it is not the contents' minimum that holds the pane open
    assert sp.widget.isCollapsible(1)


def test_minimum_size_is_a_floor(app):
    win, sp, kids = _splitter(app)
    sp.set_minimum_size(kids[1], 200)
    sp.set_sizes([700, 0, 700])
    app.processEvents()
    # exactly the minimum given, not the contents' (much wider) one
    assert sp.get_sizes()[1] == 200
    assert not sp.widget.isCollapsible(1)


def test_not_a_child(app):
    win, sp, kids = _splitter(app)
    with pytest.raises(KeyError):
        sp.set_minimum_size(Widgets.VBox(), 0)
