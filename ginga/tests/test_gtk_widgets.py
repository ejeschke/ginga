"""Tests for various widgets of the gtk backends.

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable.  Set the environment variable
``GINGA_TEST_GTK`` to 'gtk3' or 'gtk4' to choose one.  Everything is
skipped when gi or a display is missing.
"""

import importlib
import itertools
import os
import time

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

Widgets = None
_choice = os.environ.get('GINGA_TEST_GTK')
for _name in ([_choice] if _choice else ['gtk3', 'gtk4']):
    try:
        Widgets = importlib.import_module(f'ginga.{_name}w.Widgets')
        break
    except Exception:                                  # pragma: no cover
        continue
if Widgets is None:                                    # pragma: no cover
    pytest.skip("no gtk backend importable", allow_module_level=True)

from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ginga.util.paths import icondir  # noqa: E402

is_gtk4 = 'gtk4' in Widgets.__name__
needs_gtk4 = pytest.mark.skipif(not is_gtk4, reason="gtk4 only")


# PyGObject uses something that is deprecated in Python 3.15, and files
# that were opened to load icons may be closed late
pytestmark = [
    pytest.mark.filterwarnings("ignore:.*asyncio:DeprecationWarning"),
    pytest.mark.filterwarnings("ignore::ResourceWarning"),
    pytest.mark.filterwarnings(
        "ignore::pytest.PytestUnraisableExceptionWarning")]


@pytest.fixture(scope='module')
def app():
    return Widgets.Application()


@pytest.fixture
def calls():
    return []


def _settle(secs=0.3):
    ctx = GLib.MainContext.default()
    end = time.time() + secs
    while time.time() < end:
        ctx.iteration(False)


def _show(app, w):
    top = app.make_window("test")
    top.set_widget(w)
    top.resize(200, 200)
    top.show()
    _settle()
    return top


def test_names_exported():
    ns = {}
    exec(f"from {Widgets.__name__} import *", ns)
    assert ns['ButtonBox'] is Widgets.ButtonBox


def test_label_set_color_order(app, monkeypatch):
    # the order is that of the other backends
    got = {}
    monkeypatch.setattr(Widgets.GtkHelp, 'modify_bg',
                        lambda w, color: got.update(bg=color))
    monkeypatch.setattr(Widgets.GtkHelp, 'modify_fg',
                        lambda w, color: got.update(fg=color))
    Widgets.Label("x").set_color('white', 'blue')
    assert got == dict(bg='white', fg='blue')


def test_separators(app):
    h, v = Widgets.HSeparator(), Widgets.VSeparator()
    assert isinstance(h.get_widget(), Gtk.Separator)
    assert h.get_widget().get_orientation() == Gtk.Orientation.HORIZONTAL
    assert v.get_widget().get_orientation() == Gtk.Orientation.VERTICAL


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_scrollbar(app, calls, orientation):
    w = Widgets.ScrollBar(orientation=orientation)
    w.add_callback('activated', lambda w, val: calls.append(val))
    w.set_value(0.4)
    assert w.get_value() == pytest.approx(0.4)
    assert calls == [pytest.approx(0.4)]
    w.set_value(1.0)
    assert w.get_value() == pytest.approx(1.0)


def test_dial(app, calls):
    w = Widgets.Dial(dtype=int)
    w.set_limits(0, 100, 5)
    w.set_value(30)
    top = _show(app, w)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    try:
        assert w.get_value() == 30
        w.set_value(35)
        w.set_value(30)
        assert calls == []          # only the user makes the callback
        dial = w.get_widget()
        dial.turn_ccw()
        assert w.get_value() == 35
        assert calls[-1] == w.get_value()
        with pytest.raises(ValueError):
            w.set_value(101)
    finally:
        top.delete()


def test_dial_is_drawn(app):
    w = Widgets.Dial()
    w.set_limits(0.0, 10.0, 0.5)
    w.set_value(3.0)
    top = _show(app, w)
    try:
        # as many colors as in the background, knob, pointer and so on
        for i in range(20):
            colors = {tuple(px) for row in w.get_rgb_array()[::4, ::4]
                      for px in row}
            if len(colors) > 3:
                break
            # (not painted yet)
            _settle(0.1)
        assert len(colors) > 3
    finally:
        top.delete()


@pytest.mark.parametrize('wrap', [False, True])
def test_dial_keys(app, calls, wrap):
    w = Widgets.Dial(dtype=int, wrap=wrap)
    w.set_limits(0, 100, 5)
    w.set_value(95)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    dial = w.get_widget()

    def press(key, state=0):
        state = Gdk.ModifierType(state)
        if is_gtk4:
            return dial.key_press_event(None, key, 0, state)
        event = Gdk.EventKey()
        event.keyval, event.state = key, state
        return dial.key_press_event(dial, event)

    assert press(Gdk.KEY_Up)
    assert press(Gdk.KEY_Up)
    assert calls == ([100, 0] if wrap else [100])
    assert not press(Gdk.KEY_Up, Gdk.ModifierType.CONTROL_MASK)
    assert not press(Gdk.KEY_a)


@needs_gtk4
def test_dial_mouse(app, calls):
    w = Widgets.Dial(track=False)
    w.set_limits(0.0, 10.0, 0.5)
    w.set_value(5.0)
    top = _show(app, w)
    w.add_callback('value-changed', lambda w, val: calls.append(val))

    class Gesture:
        def get_start_point(self):
            return True, 10.0, 100.0

    try:
        dial, gesture = w.get_widget(), Gesture()
        dial.drag_begin_event(gesture, 10.0, 100.0)
        dial.drag_update_event(gesture, 80.0, -90.0)
        # only when the knob is let go, unless tracking
        assert calls == []
        value = w.get_value()
        dial.drag_end_event(gesture, 80.0, -90.0)
        assert calls == [pytest.approx(value)]

        dial.scroll_event(None, 0.0, -1.0)
        assert w.get_value() == pytest.approx(value + 0.5)
        dial.scroll_event(None, 0.0, 1.0)
        assert w.get_value() == pytest.approx(value)
    finally:
        top.delete()


def _press(btn):
    if is_gtk4:
        btn.get_widget().emit('clicked')
    else:
        btn.get_widget().clicked()


def test_dialog_added_buttons(app, calls):
    dialog = Widgets.Dialog(title="test")
    for name, val in (("No", 0), ("Yes", 1)):
        dialog.add_button(Widgets.Button(name), val)
    dialog.add_callback('activated', lambda w, val: calls.append(val))
    for btn in dialog.buttons:
        _press(btn)
    assert calls == [0, 1]


@needs_gtk4
def test_dialog_constructor_buttons(app, calls):
    # the value, not the text, is what the callback gets
    dialog = Widgets.Dialog(title="test", buttons=[("No", 0), ("Yes", 1)])
    dialog.add_callback('activated', lambda w, val: calls.append(val))
    for btn in dialog.buttons:
        _press(btn)
    assert calls == [0, 1]


@pytest.fixture
def top(app):
    top = _show(app, Widgets.Label("parent"))
    yield top
    top.delete()


@pytest.mark.parametrize('with_parent', [False, True])
@pytest.mark.parametrize('modal', [False, True])
def test_dialog_is_a_window(top, modal, with_parent):
    dialog = Widgets.Dialog(title="test", modal=modal,
                            parent=top if with_parent else None)
    top.add_dialog(dialog)
    dialog.show()
    _settle()
    window = dialog.get_widget()
    assert isinstance(window, Gtk.Window)
    assert window.get_title() == "test"
    assert window.get_modal() == modal
    assert (window.get_transient_for() is top.get_widget()) == with_parent
    top.remove_dialog(dialog)
    dialog.delete()


def test_dialog_not_on_top(top):
    dialog = Widgets.Dialog(title="test", flags=0, parent=top)
    dialog.show()
    assert dialog.get_widget().get_transient_for() is None
    dialog.delete()


@pytest.mark.parametrize('autoclose', [False, True])
def test_dialog_close(top, calls, autoclose):
    dialog = Widgets.Dialog(title="test", parent=top, autoclose=autoclose)
    dialog.add_callback('close', lambda w: calls.append(w))
    dialog.show()
    _settle()
    # as with the close button in the title bar
    dialog.get_widget().close()
    _settle()
    assert calls == [dialog]
    assert dialog.is_visible() == (not autoclose)
    dialog.show()
    assert dialog.is_visible()
    dialog.delete()
    assert calls == [dialog]


def test_dialog_deleted_by_close(top, calls):
    dialog = Widgets.Dialog(title="test", parent=top)

    def closed(w):
        calls.append(w)
        w.delete()

    dialog.add_callback('close', closed)
    dialog.show()
    _settle()
    dialog.get_widget().close()
    _settle()
    assert calls == [dialog]
    assert dialog.get_widget() is None


def test_messagedialog_set_message(top):
    dialog = Widgets.MessageDialog(title="test", parent=top)
    for text in ("one", "two"):
        dialog.set_message('info', text, title=text)
        assert dialog.get_widget().get_title() == text
        # the icon and the text
        assert dialog.get_content_area().num_children() == 2
    dialog.delete()


def test_radiobutton_set_state(app, calls):
    w1 = Widgets.RadioButton("a")
    w2 = Widgets.RadioButton("b", group=w1)
    w2.add_callback('activated', lambda w, tf: calls.append(tf))
    w2.set_state(True)
    assert w2.get_state() and not w1.get_state()
    assert calls == []
    w2.get_widget().emit('toggled')
    assert calls == [True]


@needs_gtk4
def test_menu_add_widget(app):
    menu = Widgets.Menu()
    item = Widgets.MenuAction(text="Item")
    menu.add_widget(item)
    assert menu.section.get_n_items() == 1
    assert menu.get_menu("Item") is item
    with pytest.raises(ValueError):
        menu.add_widget(Widgets.Label("x"))


def test_tree_expanded(app):
    w = Widgets.TreeView()
    w.setup_table([("Name", 'name')], 3, 'name')
    assert w.get_expanded() == w.get_collapsed() == []
    w.set_tree({'a': {'b': {'c': dict(name='c')}},
                'd': {'e': {'f': dict(name='f')}}})
    top = _show(app, w)
    try:
        nodes = [['a'], ['a', 'b'], ['d'], ['d', 'e']]
        assert w.get_collapsed() == nodes
        assert w.get_children(status='expanded') == {}
        w.expand_all(True)
        assert w.get_expanded() == nodes
        assert w.get_collapsed() == []
        assert w.get_children(status='expanded') == w.get_children()
        assert w.get_children(status='collapsed') == {}
        w.expand_all(False)
        assert w.get_expanded() == []
    finally:
        top.delete()


def _is_inside(child, container):
    return child.get_widget().is_ancestor(container.get_widget())


@pytest.mark.parametrize('name', ['Frame', 'ScrollArea', 'Expander',
                                  'TopLevel'])
def test_single_child_containers(app, name):
    if name == 'TopLevel':
        w = app.make_window("test")
    else:
        w = getattr(Widgets, name)()
    if name == 'Expander':
        w.expand(True)
    one, two = Widgets.Label("one"), Widgets.Label("two")
    for i in range(2):
        for child, other in ((one, two), (two, one)):
            w.set_widget(child)
            assert w.get_children() == [child]
            assert _is_inside(child, w)
            assert not _is_inside(other, w)
    w.remove(two)
    assert w.num_children() == 0
    assert not _is_inside(two, w)
    w.set_widget(one)
    w.remove_all()
    assert w.num_children() == 0
    assert not _is_inside(one, w)
    with pytest.raises(KeyError):
        w.remove(one)


def test_expander_callbacks(top, calls):
    w = Widgets.Expander("title")
    for name in ('opened', 'closed'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    child = Widgets.Label("one")
    w.set_widget(child)
    top.set_widget(w)
    _settle()
    assert not _is_inside(child, w)
    # as the user does it
    toggle = w.get_widget() if is_gtk4 else w.toggle.get_widget()
    for expected in ('opened', 'closed'):
        toggle.activate()
        _settle(0.5)
        assert calls.pop() == expected
        assert calls == []
    # the contents may be replaced while collapsed or expanded
    child = Widgets.Label("two")
    w.set_widget(child)
    w.expand(True)
    assert calls == ['opened']
    assert _is_inside(child, w)
    child = Widgets.Label("three")
    w.set_widget(child)
    assert calls == ['opened']
    assert _is_inside(child, w)
    w.expand(False)
    assert calls == ['opened', 'closed']


def _pane_contents(splitter):
    """Get the native widgets in the panes, from first to last."""
    res = []
    pane = splitter.get_widget()
    while pane is not None:
        if is_gtk4:
            frame, pane = pane.get_start_child(), pane.get_end_child()
        else:
            frame, pane = pane.get_child1(), pane.get_child2()
        if frame is not None:
            w = frame.get_child()
            while isinstance(w, (Gtk.ScrolledWindow, Gtk.Viewport)):
                w = w.get_child()
            res.append(w)
    return res


@pytest.mark.parametrize('order', list(itertools.permutations(range(3))))
@pytest.mark.parametrize('min_size', [None, 30])
def test_splitter_remove(app, order, min_size):
    w = Widgets.Splitter()
    children = [Widgets.Label(str(i)) for i in range(3)]
    for child in children:
        w.add_widget(child)
        if min_size is not None:
            w.set_minimum_size(child, min_size)

    def check(expected):
        assert w.get_children() == expected
        assert _pane_contents(w) == [c.get_widget() for c in expected]
        assert len(w.get_sizes()) == max(1, len(expected))

    left = list(children)
    check(left)
    for i in order:
        w.remove(children[i])
        left.remove(children[i])
        check(left)
        # children that moved to another pane are still tracked
        for child in left:
            w.set_minimum_size(child, 20)
    for child in reversed(children):
        w.add_widget(child)
    check(children[::-1])


def test_toolbar_remove(app, calls):
    w = Widgets.Toolbar()
    w.add_callback('widget-removed', lambda w, child: calls.append(child))
    one = w.add_action("one")
    w.add_separator()
    two = Widgets.Label("two")
    w.add_widget(two)
    assert w.num_children() == 3
    w.remove(two)
    w.remove(one)
    assert calls == [two, one]
    assert w.num_children() == 1
    assert not _is_inside(one, w)
    with pytest.raises(KeyError):
        w.remove(one)
    w.remove_all()
    assert w.num_children() == 0
    w.add_widget(two)
    assert _is_inside(two, w)


@pytest.mark.parametrize('align', ['left', 'center', 'right'])
def test_label_halign(top, align):

    def text_pos(w):
        """Where the text is: 0 for the left, to 1 for the right."""
        label = w.label
        wd = (label.get_width() if is_gtk4 else label.get_allocated_width())
        x, _ = label.get_layout_offsets()
        if not is_gtk4:
            x -= label.get_allocation().x
        return x / (wd - label.get_layout().get_pixel_size()[0])

    expected = dict(left=0.0, center=0.5, right=1.0)[align]
    vbox = Widgets.VBox()
    w1, w2 = Widgets.Label("Hello", halign=align), Widgets.Label("Hello")
    w2.set_halign(align.capitalize())
    for w in (w1, w2):
        vbox.add_widget(w, stretch=1)
    top.set_widget(vbox)
    _settle()
    for w in (w1, w2):
        assert text_pos(w) == pytest.approx(expected, abs=0.05)
    with pytest.raises(ValueError):
        w1.set_halign('middle')


def _check_grid(w, expected):
    """Check that a grid has labels with the texts in `expected`, a list of
    rows with `None` for an empty cell."""
    assert w.get_row_column_count() == (len(expected), len(expected[0]))
    num = 0
    for i, row in enumerate(expected):
        for j, text in enumerate(row):
            native = w.get_widget().get_child_at(j, i)
            if text is None:
                assert native is None
                assert (i, j) not in w.tbl
                continue
            num += 1
            child = w.get_widget_at_cell(i, j)
            assert child.get_text() == text
            assert child.get_widget() is native
    assert w.num_children() == num


def test_gridbox_rows(app):
    def labels(text):
        return [Widgets.Label(c) for c in text]

    w = Widgets.GridBox(rows=2, columns=2)
    for i, text in enumerate(("ab", "cd")):
        for j, child in enumerate(labels(text)):
            w.add_widget(child, i, j)
    _check_grid(w, ["ab", "cd"])
    w.insert_row(1, labels("ef"))
    _check_grid(w, ["ab", "ef", "cd"])
    w.insert_row(0)
    _check_grid(w, [[None, None], "ab", "ef", "cd"])
    # filling the new row leaves the others alone
    w.add_widget(Widgets.Label("g"), 0, 1)
    _check_grid(w, [[None, "g"], "ab", "ef", "cd"])
    w.delete_row(1)
    _check_grid(w, [[None, "g"], "ef", "cd"])
    w.append_row(labels("hi"))
    w.insert_row(100, labels("jk"))
    _check_grid(w, [[None, "g"], "ef", "cd", "hi", "jk"])
    w.delete_row(4)
    w.delete_row(0)
    _check_grid(w, ["ef", "cd", "hi"])
    # replaces what is there
    w.add_widget(Widgets.Label("x"), 1, 1)
    _check_grid(w, ["ef", "cx", "hi"])
    with pytest.raises(ValueError):
        w.insert_row(0, labels("x"))
    with pytest.raises(ValueError):
        w.delete_row(3)


def test_gridbox_grows(app):
    w = Widgets.GridBox()
    w.add_widget(Widgets.Label("a"), 0, 0)
    w.add_widget(Widgets.Label("b"), 1, 1)
    _check_grid(w, [["a", None], [None, "b"]])
    w.append_row([Widgets.Label("c"), Widgets.Label("d")])
    _check_grid(w, [["a", None], [None, "b"], "cd"])


@pytest.mark.parametrize('name', ['HBox', 'VBox'])
def test_box_insert_widget(app, name):
    w = getattr(Widgets, name)()
    for text in "ab":
        w.add_widget(Widgets.Label(text))
    for idx, text, expected in [(1, "c", "acb"), (0, "d", "dacb"),
                                (4, "e", "dacbe"), (-1, "f", "dacbef"),
                                (100, "g", "dacbefg")]:
        child = Widgets.Label(text)
        w.insert_widget(idx, child, stretch=1)
        assert ''.join(c.get_text() for c in w.get_children()) == expected
        native = w.get_widget()
        native = list(native) if is_gtk4 else native.get_children()
        assert native == [c.get_widget() for c in w.get_children()]


def test_button_icon(app, calls):
    iconpath = os.path.join(icondir, 'pan.svg')
    w = Widgets.Button("text", iconpath=iconpath, iconsize=(20, 20))
    w.add_callback('activated', lambda w: calls.append(w))
    assert w.get_text() == "text"
    w.set_text("other")
    w.set_icon(iconpath)
    assert w.get_text() == "other"
    _press(w)
    assert calls == [w]
    # one or the other
    w = Widgets.Button(iconpath=iconpath)
    w.set_text("text")
    assert w.get_text() == "text"
    w = Widgets.Button("text")
    w.set_icon(iconpath)
    assert w.get_text() == "text"


def test_is_maximized(top):
    assert top.is_maximized() is False
    top.maximize()
    _settle(1.0)
    assert top.is_maximized() is True
    top.unmaximize()
    _settle(1.0)
    assert top.is_maximized() is False


def test_screen_size(app):
    monitor = Gdk.Display.get_default()
    monitor = (monitor.get_monitors().get_item(0) if is_gtk4
               else monitor.get_primary_monitor() or monitor.get_monitor(0))
    g = monitor.get_geometry()
    assert tuple(app.get_screen_size()) == (g.width, g.height)


@pytest.mark.parametrize('editable', [False, True])
def test_combobox_clear(app, editable):
    w = Widgets.ComboBox(editable=editable)
    w.append_text("one")
    w.set_index(0)
    w.clear()
    if editable:
        assert w.get_text() == ''


def test_border_width(app):
    # any widget has it
    for w in (Widgets.TextEntry(), Widgets.Label("x"), Widgets.HBox()):
        w.set_border_width(4)


@pytest.mark.filterwarnings("ignore:Gtk.Layout:DeprecationWarning")
def test_mdi_initial_positions(top):
    w = Widgets.MDIWidget()
    top.set_widget(w)
    saved = Widgets.Label("saved")
    saved.extdata.mdi_pos = (70, 20)
    children = [Widgets.Label("a"), Widgets.Label("b"), saved]
    subwins = [w.add_widget(child, title="x") for child in children]
    first, second, third = [subwin.get_pos() for subwin in subwins]
    assert first == (0, 0)
    assert second[0] > 0 and second[1] > 0
    assert third == (70, 20)
    # a place that is free again gets used
    w.remove(children[0])
    assert w.add_widget(Widgets.Label("c")).get_pos() == (0, 0)
    for i in range(20):
        w.add_widget(Widgets.Label("d"))


@pytest.mark.filterwarnings("ignore:Gtk.Layout:DeprecationWarning")
def test_mdi_position_kept(top):
    w = Widgets.MDIWidget()
    top.set_widget(w)
    children = [Widgets.Label("a"), Widgets.Label("b")]
    subwins = [w.add_widget(child, title="x") for child in children]
    _settle(0.5)
    subwins[1].move(60, 30)
    _settle(0.3)
    for i in range(3):
        for subwin in subwins:
            subwin.raise_()
            _settle(0.1)
    assert subwins[0].get_pos() == (0, 0)
    assert subwins[1].get_pos() == (60, 30)
    assert w.get_child_position(children[0]) == (0, 0)
    assert w.get_child_position(children[1]) == (60, 30)


@pytest.mark.filterwarnings("ignore:Gtk.Layout:DeprecationWarning")
def test_mdi_remove_soon(top):
    # there are timers that look at a window after it was added
    w = Widgets.MDIWidget()
    top.set_widget(w)
    child = Widgets.Label("a")
    subwin = w.add_widget(child, title="x")
    subwin.move(60, 30)
    w.remove(child)
    _settle(1.7)
    assert subwin.get_pos() == (60, 30)
    assert len(w.get_children()) == 0


def _resize_top(top, w, wd, ht):
    """Resize the window that MDI widget `w` fills, and wait for it."""
    for i in range(10):
        # NOTE: GTK 3 sometimes loses this, if the window has just opened,
        # and more often with top.resize()
        if is_gtk4:
            top.resize(wd, ht)
        else:
            top.get_widget().resize(wd, ht)
        for j in range(5):
            _settle(0.1)
            view_wd, view_ht = w.mdi_w.get_view_size()
            if abs(view_wd - wd) < 100 and abs(view_ht - ht) < 150:
                _settle(0.3)
                return
    pytest.fail("the window was not resized")


def _mdi(top, n=2):
    """Make an MDI widget with `n` subwindows, laid out."""
    w = Widgets.MDIWidget()
    top.set_widget(w)
    children = [Widgets.Label(f"contents {i}") for i in range(n)]
    subwins = [w.add_widget(child, title=f"w{i}")
               for i, child in enumerate(children)]
    top.show()
    _resize_top(top, w, 700, 600)
    return w, children, subwins


def _geometry(w, subwin):
    """Get the actual position and size of a subwindow."""
    native = subwin.get_widget()
    return (w.mdi_w.get_widget_position(native.frame) +
            tuple(w.mdi_w.get_widget_size(native.frame)))


_no_layout_warning = pytest.mark.filterwarnings(
    "ignore:Gtk.Layout:DeprecationWarning")


@_no_layout_warning
def test_mdi_maximize(top):
    w, children, (subwin, other) = _mdi(top)
    subwin.move(60, 30)
    subwin.resize(350, 320)
    _settle(0.3)
    geometry = _geometry(w, subwin)
    assert geometry == (60, 30, 350, 320)
    native = subwin.get_widget()
    assert not subwin.is_maximized()

    # as the button does
    native.make_callback('maximize')
    _settle(0.3)
    assert subwin.is_maximized()
    assert _geometry(w, subwin) == (0, 0) + w.mdi_w.get_view_size()
    assert _geometry(w, subwin)[2] > 600
    # follows the size of the area
    before = w.mdi_w.get_view_size()
    _resize_top(top, w, 850, 640)
    after = w.mdi_w.get_view_size()
    assert after != before
    assert _geometry(w, subwin) == (0, 0) + after
    # the geometry to remember is the normal one
    assert children[0].extdata.mdi_pos == (60, 30)
    assert children[0].extdata.mdi_size == (350, 320)

    native.make_callback('maximize')
    _settle(0.3)
    assert not subwin.is_maximized()
    assert _geometry(w, subwin) == geometry
    # nothing to undo
    subwin.unmaximize()
    subwin.uniconify()
    assert subwin.get_pos() == (60, 30)

    # moving or resizing restores it
    subwin.maximize()
    subwin.resize(330, 310)
    subwin.move(10, 20)
    _settle(0.3)
    assert not subwin.is_maximized()
    assert _geometry(w, subwin) == (10, 20, 330, 310)


@_no_layout_warning
def test_mdi_minimize(top):
    w, children, subwins = _mdi(top, n=3)
    before = [_geometry(w, subwin) for subwin in subwins]
    view_wd, view_ht = w.mdi_w.get_view_size()

    for subwin in subwins:
        subwin.get_widget().make_callback('minimize')
    _settle(0.3)
    places = [_geometry(w, subwin) for subwin in subwins]
    for i, (x, y, wd, ht) in enumerate(places):
        # just the title bar, inside the area
        assert ht < 100
        assert x >= 0 and x + wd <= view_wd and y + ht <= view_ht
        assert not children[i].get_widget().get_mapped()
        for x2, y2, wd2, ht2 in places[:i]:
            assert (x >= x2 + wd2 or x2 >= x + wd or
                    y >= y2 + ht2 or y2 >= y + ht)

    # moving it doesn't change where it will be restored
    subwins[0].move(5, 5)
    subwins[0].get_widget().make_callback('minimize')
    subwins[1].uniconify()
    # from minimized to maximized and back
    subwins[2].maximize()
    _settle(0.3)
    assert children[2].get_widget().get_mapped()
    subwins[2].unmaximize()
    _settle(0.3)
    assert [_geometry(w, subwin) for subwin in subwins] == before
    assert all(child.get_widget().get_mapped() for child in children)

    # contents that are taken out can be seen again
    subwins[0].iconify()
    w.remove(children[0])
    assert children[0].get_widget().get_visible()


@_no_layout_warning
def test_mdi_tile_restores(top):
    w, children, subwins = _mdi(top, n=2)
    for arrange in (w.tile_panes, w.cascade_panes):
        subwins[0].iconify()
        subwins[1].maximize()
        arrange()
        _settle(0.5)
        assert all(child.get_widget().get_mapped() for child in children)
        assert not subwins[1].is_maximized()


@_no_layout_warning
def test_mdi_close_button(top):
    w, children, subwins = _mdi(top)
    w.add_callback('page-close', lambda w, child: w.remove(child))
    subwins[0].get_widget().make_callback('close')
    _settle(0.3)
    assert list(w.get_children()) == [children[1]]


def _middle(w, native):
    """Get the middle of a native widget, in the coordinates of the area."""
    area = w.mdi_w.widget if is_gtk4 else w.mdi_w
    wd, ht = w.mdi_w.get_widget_size(native)
    if is_gtk4:
        from ginga.gtk4w.GtkHelp import translate_coords
        return translate_coords(native, area, wd / 2, ht / 2)
    return native.translate_coordinates(area, wd // 2, ht // 2)


def _find_buttons(native):
    children = (list(native) if is_gtk4 else
                native.get_children() if isinstance(native, Gtk.Container)
                else [])
    found = [child for child in children if isinstance(child, Gtk.Button)]
    for child in children:
        found.extend(_find_buttons(child))
    return found


@_no_layout_warning
def test_mdi_press(top, calls):
    w, children, subwins = _mdi(top, n=2)
    w.add_callback('page-switch', lambda w, child: calls.append(child))
    mdi_w = w.mdi_w
    subwins[0].move(0, 0)
    subwins[1].move(320, 100)
    _settle(0.3)
    natives = [subwin.get_widget() for subwin in subwins]

    # a press in the contents raises the window, but is for the contents
    for i in (0, 1, 0):
        assert not mdi_w.drag_begin(*_middle(w, children[i].get_widget()))
        _settle(0.2)
        assert mdi_w.get_stacking_order()[-1] is natives[i]
        assert calls.pop() is children[i]
        assert w.get_index() == i
    # ... and so it is with the buttons
    buttons = _find_buttons(natives[1].frame)
    assert len(buttons) == 3
    for button in buttons:
        assert not mdi_w.drag_begin(*_middle(w, button))
    # nothing there
    assert not mdi_w.drag_begin(310, 50)
    mdi_w.drag_update(5, 5)
    mdi_w.drag_end(5, 5)
    assert subwins[1].get_pos() == (320, 100)


@_no_layout_warning
def test_mdi_drag_title(top):
    w, children, (subwin, other) = _mdi(top, n=2)
    mdi_w, native = w.mdi_w, subwin.get_widget()
    other.move(330, 200)
    _settle(0.2)

    def drag(dx, dy):
        x, y = _middle(w, native.title if is_gtk4 else native.label)
        claimed = mdi_w.drag_begin(x, y)
        mdi_w.drag_update(dx / 2, dy / 2)
        mdi_w.drag_end(dx, dy)
        _settle(0.2)
        return claimed

    assert drag(40, 30)
    assert _geometry(w, subwin) == (40, 30, 300, 300)
    assert children[0].extdata.mdi_pos == (40, 30)
    # can't be lost
    assert drag(-2000, -2000)
    x, y, wd, ht = _geometry(w, subwin)
    assert x + wd > 0 and y == 0
    subwin.move(40, 30)
    # a maximized window doesn't move
    subwin.maximize()
    _settle(0.2)
    assert not drag(40, 30)
    assert subwin.is_maximized()
    assert subwin.get_pos() == (0, 0)


@_no_layout_warning
@pytest.mark.parametrize('edges, start, expected', [
    ('n', (150, 2), (100, 120, 300, 280)),
    ('s', (150, 298), (100, 100, 300, 320)),
    ('w', (2, 150), (110, 100, 290, 300)),
    ('e', (298, 150), (100, 100, 310, 300)),
    ('nw', (2, 10), (110, 120, 290, 280)),
    ('ne', (290, 2), (100, 120, 310, 280)),
    ('sw', (2, 298), (110, 100, 290, 320)),
    ('se', (298, 298), (100, 100, 310, 320))])
def test_mdi_drag_edges(top, edges, start, expected):
    w, (child,), (subwin,) = _mdi(top, n=1)
    mdi_w, native = w.mdi_w, subwin.get_widget()
    subwin.move(100, 100)
    _settle(0.2)
    cursors = []
    mdi_w.show_cursor = lambda subwin, name: cursors.append(name)

    x, y = 100 + start[0], 100 + start[1]
    mdi_w.pointer_moved(x, y)
    assert cursors == [edges + '-resize']
    mdi_w.pointer_moved(250, 250)
    assert cursors[-1] is None

    assert mdi_w.drag_begin(x, y)
    mdi_w.drag_update(3, 4)
    mdi_w.drag_end(10, 20)
    _settle(0.2)
    assert _geometry(w, subwin) == expected
    assert child.extdata.mdi_size == expected[2:]

    # not smaller than it can be, with the opposite edge in place
    x1, y1, wd, ht = expected
    dx = 2000 if 'w' in edges else -2000
    dy = 2000 if 'n' in edges else -2000
    x = x1 + (2 if 'w' in edges else wd - 2 if 'e' in edges else wd // 2)
    y = y1 + (2 if 'n' in edges else ht - 2 if 's' in edges else ht // 2)
    assert mdi_w.drag_begin(x, y)
    mdi_w.drag_end(dx, dy)
    _settle(0.2)
    x2, y2, wd2, ht2 = _geometry(w, subwin)
    assert 0 < wd2 <= wd and 0 < ht2 <= ht
    assert (x2 + wd2 == x1 + wd) if 'w' in edges else (x2 == x1)
    assert (y2 + ht2 == y1 + ht) if 'n' in edges else (y2 == y1)


@_no_layout_warning
@pytest.mark.parametrize('state', ['minimized', 'maximized'])
def test_mdi_resize_makes_normal(top, state):
    w, (child,), (subwin,) = _mdi(top, n=1)
    mdi_w, native = w.mdi_w, subwin.get_widget()
    change = subwin.iconify if state == 'minimized' else subwin.maximize
    change()
    _settle(0.3)
    x, y, wd, ht = _geometry(w, subwin)

    # just a press doesn't change anything
    corner = (x + wd - 2, y + 2)
    assert mdi_w.drag_begin(*corner)
    mdi_w.drag_update(0, 0)
    mdi_w.drag_end(0, 0)
    assert native.state == state

    corner = (x + wd - 2, y + (2 if state == 'minimized' else ht - 2))
    delta = (150, -200) if state == 'minimized' else (-150, -200)
    assert mdi_w.drag_begin(*corner)
    mdi_w.drag_update(*delta)
    mdi_w.drag_end(*delta)
    _settle(0.3)
    assert native.state == 'normal'
    assert child.get_widget().get_mapped()
    geometry = _geometry(w, subwin)
    assert geometry[2:] == (wd + delta[0],
                            ht + (200 if state == 'minimized' else -200))
    # ... which is the geometry to go back to
    change()
    _settle(0.3)
    assert _geometry(w, subwin) != geometry
    native.make_callback('minimize' if state == 'minimized' else 'maximize')
    _settle(0.3)
    assert _geometry(w, subwin) == geometry


@_no_layout_warning
def test_mdi_minimized_close_gaps(top):
    w, children, subwins = _mdi(top, n=5)
    for subwin in subwins:
        subwin.iconify()
    _settle(0.3)

    def places(*indexes):
        _settle(0.2)
        return [_geometry(w, subwins[i])[:2] for i in indexes]

    slots = places(0, 1, 2, 3, 4)
    assert len(set(slots)) == 5

    # however one leaves the row
    subwins[1].uniconify()
    assert places(0, 2, 3, 4) == slots[:4]
    subwins[0].maximize()
    assert places(2, 3, 4) == slots[:3]
    # (now the last one)
    subwins[1].iconify()
    assert places(2, 3, 4, 1) == slots[:4]
    w.remove(children[2])
    assert places(3, 4, 1) == slots[:3]

    # one that was moved stays where it is, until it is minimized again
    subwins[3].move(30, 20)
    assert places(3, 4, 1) == [(30, 20)] + slots[:2]
    subwins[4].uniconify()
    assert places(3, 1) == [(30, 20)] + slots[:1]
    subwins[3].uniconify()
    subwins[3].iconify()
    assert places(1, 3) == slots[:2]

    # they stay at the bottom
    view_ht = w.mdi_w.get_view_size()[1]
    _resize_top(top, w, 700, 780)
    change = w.mdi_w.get_view_size()[1] - view_ht
    assert change > 0
    assert places(1, 3) == [(x, y + change) for x, y in slots[:2]]
