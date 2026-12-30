"""Tests for various widgets of the qt backend."""

import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtCore, QtGui  # noqa: E402
from qtpy.QtTest import QTest  # noqa: E402

COLUMNS = [("Name", 'name'), ("Num", 'num', 'int'), ("Mag", 'mag', 'float'),
           ("Ok", 'ok', 'bool')]
ROWS = [dict(name='a', num=10, mag=1.5, ok=True),
        dict(name='b', num=9, mag=None, ok=False)]


@pytest.fixture(scope='module')
def app():
    # NOTE: reuse the QApplication if another test module made one
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


@pytest.fixture
def table(app):
    w = Widgets.TableView(columns=COLUMNS, selection_mode='multiple')
    w.set_data(ROWS)
    return w


def test_textsource_find(app):
    w = Widgets.TextSource()
    w.set_text("one two One")
    start, end = w.find("two")
    assert (start.get_offset(), end.get_offset()) == (4, 7)
    assert w.find("three") is None
    start, _ = w.find("one", start=end, case_insensitive=True)
    assert start.get_offset() == 8


def test_fixedlayout_remove(app):
    w = Widgets.FixedLayout()
    child = Widgets.Label("x")
    removed = []
    w.add_callback('widget-removed', lambda w, child: removed.append(child))
    w.add_widget(child, 10, 20)
    w.remove(child)
    assert w.num_children() == 0
    assert child.get_widget().parent() is None
    assert removed == [child]
    with pytest.raises(ValueError):
        w.remove(child)


def test_table_keeps_types(table):
    assert table.get_rows() == ROWS
    assert table.get_row(0) == ROWS[0]
    table.select_path([1])
    assert table.get_selected() == [ROWS[1]]
    table.set_cell(1, 2, 2.25)
    assert table.get_row(1)['mag'] == 2.25


def test_table_types_survive_changes(table):
    table.sort_by_column(1)
    assert [row['num'] for row in table.get_rows()] == [9, 10]
    table.append_column(("New", 'new'))
    assert table.get_row(1) == dict(ROWS[0], new='')
    table.delete_row(0)
    assert table.get_rows() == [dict(ROWS[0], new='')]


def test_table_edit(table):
    # what the user types is a string, whatever the type of the column
    edits = []
    table.add_callback('cell_edited', lambda w, *args: edits.append(args))
    table.set_editable(True)
    assert edits == []
    assert table.get_rows() == ROWS
    table.widget.item(0, 1).setText('11')
    assert edits == [([0], 'num', 10, '11')]
    assert table.get_row(0)['num'] == '11'


def test_table_selected_cells(app):
    w = Widgets.TableView(columns=COLUMNS, selection_mode='single-cell')
    w.set_data(ROWS)
    w.select_cell([0], 'mag')
    assert w.get_selected_cells() == [dict(path=[0], col_key='mag',
                                           value=1.5)]
    w.copy_selection()
    assert QtGui.QApplication.clipboard().text() == '1.5'


@pytest.mark.parametrize('name', ['Frame', 'ScrollArea', 'Expander',
                                  'TopLevel'])
def test_single_child_containers(app, name):
    w = getattr(Widgets, name)()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    for i in range(2):
        for child, other in ((one, two), (two, one)):
            w.set_widget(child)
            assert w.get_children() == [child]
            assert w.get_widget().isAncestorOf(child.get_widget())
            # taken out, but not deleted
            assert other.get_widget().parent() is None
    w.remove(two)
    assert w.num_children() == 0
    assert two.get_widget().parent() is None


def test_expander_stays_open(app):
    w = Widgets.Expander("title")
    w.set_widget(Widgets.Label("one"))
    w.get_widget().show()
    child = Widgets.Label("two")
    w.set_widget(child)
    assert not child.is_visible()
    w.expand(True)
    child = Widgets.Label("three")
    w.set_widget(child)
    assert child.is_visible()


def _check_grid(w, expected):
    """Check that a grid has labels with the texts in `expected`, a list of
    rows with `None` for an empty cell."""
    assert w.get_row_column_count() == (len(expected), len(expected[0]))
    layout = w.get_widget().layout()
    for i, row in enumerate(expected):
        for j, text in enumerate(row):
            item = layout.itemAtPosition(i, j)
            if text is None:
                assert item is None
                assert (i, j) not in w.tbl
                continue
            child = w.get_widget_at_cell(i, j)
            assert child.get_text() == text
            assert item.widget() is child.get_widget()


def test_gridbox_rows(app):
    def labels(text):
        return [Widgets.Label(c) for c in text]

    w = Widgets.GridBox(rows=1, columns=2)
    for i, text in enumerate(("ab", "cd")):
        for j, child in enumerate(labels(text)):
            w.add_widget(child, i, j)
    _check_grid(w, ["ab", "cd"])
    w.insert_row(1, labels("ef"))
    w.insert_row(0)
    _check_grid(w, [[None, None], "ab", "ef", "cd"])
    # the number of rows gets smaller
    w.delete_row(0)
    w.delete_row(2)
    _check_grid(w, ["ab", "ef"])
    w.append_row(labels("gh"))
    w.insert_row(100, labels("ij"))
    _check_grid(w, ["ab", "ef", "gh", "ij"])
    with pytest.raises(ValueError):
        w.delete_row(4)


def test_box_insert_widget(app):
    w = Widgets.HBox()
    for text in "ab":
        w.add_widget(Widgets.Label(text))
    for idx, text, expected in [(1, "c", "acb"), (0, "d", "dacb"),
                                (-1, "e", "dacbe"), (100, "f", "dacbef")]:
        w.insert_widget(idx, Widgets.Label(text), stretch=1)
        assert ''.join(c.get_text() for c in w.get_children()) == expected
        layout = w.get_widget().layout()
        assert ([layout.itemAt(i).widget() for i in range(layout.count())] ==
                [c.get_widget() for c in w.get_children()])


def test_mdi_background(app):
    from ginga.gw.mdi import MDI_BACKGROUND
    w = Widgets.MDIWidget()
    assert w.get_widget().background().color().name() == MDI_BACKGROUND


def test_mdi_window_states(app):
    top = Widgets.TopLevel(title="test")
    mdi = Widgets.MDIWidget()
    top.set_widget(mdi)
    top.resize(700, 600)
    child = Widgets.Label("a")
    subwin = mdi.add_widget(child, title="a")
    top.show()
    try:
        subwin.resize(300, 250)
        subwin.move(50, 60)
        w = subwin.get_widget()

        def geometry():
            app.processEvents()
            return w.geometry().getRect()

        # goes back to the last geometry
        subwin.maximize()
        assert w.isMaximized() and geometry() != (50, 60, 300, 250)
        subwin.unmaximize()
        assert geometry() == (50, 60, 300, 250)
        subwin.iconify()
        assert w.isMinimized() and w.isVisible()
        assert geometry() != (50, 60, 300, 250)
        subwin.uniconify()
        assert geometry() == (50, 60, 300, 250)

        # resizing makes it a normal window
        subwin.maximize()
        subwin.resize(280, 270)
        assert not subwin.is_maximized()
        assert geometry() == (50, 60, 280, 270)
        subwin.iconify()
        subwin.resize(290, 260)
        assert not w.isMinimized()
        assert geometry() == (50, 60, 290, 260)
        # ... and so does moving a maximized one
        subwin.maximize()
        subwin.move(10, 20)
        assert not subwin.is_maximized()
        assert geometry() == (10, 20, 290, 260)
    finally:
        top.widget.deleteLater()


def test_scrollarea_scroll_to_pct(app):
    w = Widgets.ScrollArea()
    child = Widgets.Label("x")
    child.get_widget().setMinimumSize(900, 800)
    w.set_widget(child)
    w.resize(300, 200)
    w.show()
    app.processEvents()
    vbar = w.get_widget().verticalScrollBar()
    hbar = w.get_widget().horizontalScrollBar()
    assert vbar.maximum() > 500 and hbar.maximum() > 500

    # a fraction, in either direction and within limits
    for pct, expected in [(0.5, 0.5), (0.0, 0.0), (3, 1.0), (-1, 0.0)]:
        w.scroll_to_pct(pct)
        assert abs(vbar.value() - expected * vbar.maximum()) <= 1
        assert hbar.value() == 0
    w.scroll_to_pct(0.25, vertical=False, horizontal=True)
    assert vbar.value() == 0
    assert abs(hbar.value() - 0.25 * hbar.maximum()) <= 1
    w.hide()


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_scrollbar_range(app, orientation):
    calls = []
    w = Widgets.ScrollBar(orientation=orientation)
    w.add_callback('activated', lambda w, val: calls.append(val))
    for value in (0.0, 0.4, 1.0):
        w.set_value(value)
        assert w.get_value() == value
    assert calls == []          # only the user makes the callback
    w.get_widget().triggerAction(QtGui.QScrollBar.SliderToMinimum)
    assert calls == [0.0]


@pytest.mark.parametrize('style', ['normal', 'clickable'])
def test_label_callbacks(app, style):
    calls = []
    w = Widgets.Label("x", style=style)
    for name in ('activated', 'released'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    lbl = w.get_widget()
    QTest.mousePress(lbl, QtCore.Qt.LeftButton)
    assert calls == ['activated']
    QTest.mouseRelease(lbl, QtCore.Qt.LeftButton)
    assert calls == ['activated', 'released']
    QTest.mouseClick(lbl, QtCore.Qt.RightButton)
    assert calls == ['activated', 'released']


def test_toolbar_menu_release(app):
    w = Widgets.Toolbar()
    menu = w.add_menu("Edit", mtype='menu')
    sub = menu.add_menu("More")
    for m in (menu, sub):
        m.add_name("One")
    label = [c for c in w.get_children()
             if isinstance(c, Widgets.Label)][0]
    lbl, menu_w, sub_w = [c.get_widget() for c in (label, menu, sub)]
    w.get_widget().show()

    def release_at(point):
        """Open the menu, release the button and see if it stays open."""
        res = []

        def release():
            # (the menu gets all of the events while it is open)
            sub_w.popup(menu_w.geometry().topRight())
            QTest.mouseRelease(menu_w, QtCore.Qt.LeftButton,
                               pos=menu_w.mapFromGlobal(point()))
            res.append(menu_w.isVisible())
            sub_w.close()
            menu_w.close()

        QtCore.QTimer.singleShot(0, release)
        label.make_callback('activated')
        return res

    def center(widget):
        return lambda: widget.mapToGlobal(widget.rect().center())

    try:
        assert release_at(center(lbl)) == [True]    # a click
        assert release_at(center(sub_w)) == [True]
        assert release_at(lambda: QtCore.QPoint(700, 500)) == [False]
    finally:
        w.get_widget().close()


@pytest.mark.parametrize('cls', ['SpinBox', 'Slider', 'Dial'])
def test_set_limits_keeps_value(app, cls):
    calls = []
    w = getattr(Widgets, cls)(dtype=int)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    w.set_limits(-10, 10, 1)
    assert w.get_value() == 0
    w.set_value(7)
    w.set_limits(0, 100, 1)
    assert w.get_value() == 7
    w.set_limits(0, 5, 1)
    assert w.get_value() == 5
    assert calls == []


def test_dial_step(app):
    w = Widgets.Dial(dtype=float)
    w.set_limits(-20, 20, 0.5)
    w.get_widget().triggerAction(QtGui.QDial.SliderSingleStepAdd)
    assert w.get_value() == pytest.approx(0.5)


def test_radiobutton_group(app):
    calls = []
    first = Widgets.RadioButton("0")
    buttons = [first] + [Widgets.RadioButton(str(i), group=first)
                         for i in (1, 2)]
    for i, w in enumerate(buttons):
        w.add_callback('activated', lambda w, tf, i: calls.append((i, tf)), i)
    for i in (0, 2, 1):
        buttons[i].set_state(True)
        assert [w.get_state() for w in buttons] == [j == i for j in range(3)]
    assert calls == []
    buttons[2].get_widget().click()
    assert sorted(calls) == [(1, False), (2, True)]


def test_viewer_scene_render_type_deprecated(app, caplog):
    """The 'scene' render type gives a 'widget' type viewer, and says so."""
    import logging
    from ginga.qtw.ImageViewQt import CanvasView
    logger = logging.getLogger('test_scene')
    viewer = CanvasView(logger=logger, render='scene')
    assert viewer.wtype == 'widget'
    assert [r.levelno for r in caplog.records
            if 'deprecated' in r.getMessage()] == [logging.WARNING]
    caplog.clear()
    viewer2 = CanvasView(logger=logger, render='widget')
    assert type(viewer.get_widget()) is type(viewer2.get_widget())
    assert not caplog.records
