"""Tests for the qt ComboBox's limit on the items shown in its drop-down
list (set_dropdown_limit).

Most qt styles show the list as a menu of all the items, as tall as the
screen if need be, whatever the combo box's maxVisibleItems.
"""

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
from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402


@pytest.fixture(scope='module')
def app():
    # NOTE: a second QApplication in one process comes up with no
    # screens attached, so reuse whatever another test module already
    # created rather than building a second ginga Application
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


def _popup_rows(app, limit, numitems=70):
    # the number of rows that the shown drop-down list has room for
    cb = Widgets.ComboBox()
    if limit is not None:
        cb.set_dropdown_limit(limit)
    for i in range(numitems):
        cb.append_text('item%02d' % i)
    w = cb.get_widget()
    w.show()
    app.processEvents()
    w.showPopup()
    app.processEvents()
    try:
        view = w.view()
        return view.viewport().height() / view.sizeHintForRow(0)
    finally:
        w.hidePopup()
        w.hide()


def test_dropdown_limit(app):
    assert _popup_rows(app, 15) == pytest.approx(15, abs=1)


def test_no_limit(app):
    # 0 is no limit, the default: as many rows as the style and the screen
    # allow, which is more than a small limit
    rows = _popup_rows(app, None)
    assert rows > 6
    assert _popup_rows(app, 0) == pytest.approx(rows, abs=1)
    assert _popup_rows(app, 5) == pytest.approx(5, abs=1)


def test_fewer_items_than_the_limit(app):
    assert _popup_rows(app, 15, numitems=5) == pytest.approx(5, abs=1)
