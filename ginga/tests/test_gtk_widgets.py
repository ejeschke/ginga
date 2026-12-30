"""Tests for various widgets of the gtk backends.

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable.  Set the environment variable
``GINGA_TEST_GTK`` to 'gtk3' or 'gtk4' to choose one.  Everything is
skipped when gi or a display is missing.
"""

import importlib
import itertools
import logging
import os
import subprocess
import sys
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

from gi.repository import Gdk, GLib, GObject, Gtk, Pango  # noqa: E402

from ginga.util.paths import icondir  # noqa: E402

GtkHelp = Widgets.GtkHelp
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
    w.set_value(1.0)
    assert w.get_value() == pytest.approx(1.0)
    assert calls == []          # only the user makes the callback
    w.get_widget().get_adjustment().set_value(30.0)
    assert calls == [pytest.approx(0.3)]


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_slider_dtype(app, calls, orientation):
    w = Widgets.Slider(orientation=orientation, dtype=int)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    w.set_limits(0, 10, 1)
    w.set_value(3)
    assert type(w.get_value()) is int and w.get_value() == 3
    assert calls == []

    def user_sets(val):
        w.get_widget().emit('change-value', Gtk.ScrollType.JUMP, val)

    user_sets(6.7)
    assert calls == [7] and type(calls[0]) is int
    assert w.get_value() == 7

    # the user can set every step of a slider for float
    calls.clear()
    w = Widgets.Slider(orientation=orientation, dtype=float)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    for incr, val in ((0.1, 0.3), (0.01, 0.24), (0.005, 0.245)):
        w.set_limits(0.0, 1.0, incr)
        user_sets(val)
        assert w.get_value() == pytest.approx(val)
        assert calls[-1] == pytest.approx(val)


@needs_gtk4
@pytest.mark.parametrize('style', ['normal', 'clickable'])
def test_label_callbacks(app, calls, style):
    menu = Widgets.Menu()
    w = Widgets.Label("x", style=style, menu=menu)
    for name in ('activated', 'released'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    menu.popup = lambda w: calls.append('menu')
    button = [1]
    clicks = [c for c in w.label.observe_controllers()
              if isinstance(c, Gtk.GestureClick)]
    assert len(clicks) == 1 and clicks[0].get_button() == 0
    for name in ('pressed', 'released'):
        signal_id = GObject.signal_lookup(name, Gtk.GestureClick)
        assert GObject.signal_has_handler_pending(clicks[0], signal_id, 0,
                                                  False)
    # NOTE: PyGObject can't make a press, so stand in for the gesture
    gesture = type('Gesture', (), dict(
        get_current_button=lambda self: button[0],
        set_state=lambda self, state: None))()
    w._cb_redirect(gesture, 1, 0, 0)
    assert calls == ['activated']
    w._cb_redirect2(gesture, 1, 0, 0)
    assert calls == ['activated', 'released']
    calls.clear()
    button[0] = 3
    w._cb_redirect(gesture, 1, 0, 0)
    w._cb_redirect2(gesture, 1, 0, 0)
    assert calls == ['menu']            # (it was opened twice)


@needs_gtk4
def test_toolbar_menu_release(app):
    w = Widgets.Toolbar()
    menu = w.add_menu("Edit", mtype='menu')
    menu.add_name("One")
    label = w.box.get_children()[-1]
    top = _show(app, w)
    main = top.get_widget().get_surface()
    off_x, off_y = top.get_widget().get_surface_transform()
    # NOTE: with Wayland the title bar is a part of the window
    title_ht = w.get_widget().compute_bounds(top.get_widget())[1].get_y()

    def release(x, y, surface=main):
        if surface is main:
            y += title_ht
        # NOTE: PyGObject can't make an event, so stand in for it
        event = type('Event', (), dict(
            get_event_type=lambda self: Gdk.EventType.BUTTON_RELEASE,
            get_position=lambda self: (True, x + off_x, y + off_y),
            get_surface=lambda self: surface))()
        controller = type('Controller', (), dict(
            get_current_event=lambda self: event))()
        menu._event_cb(controller, None)
        _settle(0.1)
        return menu.is_visible()

    try:
        for _ in range(2):              # (complained about the parent)
            label.make_callback('activated')
            _settle()
            assert menu.is_visible()
            assert release(5, 5)        # a click leaves it open
            assert release(150, 150)    # the drag has ended
            menu.get_widget().popdown()
        label.make_callback('activated')
        _settle()
        width = menu.get_widget().get_width()
        assert release(width / 2, 15, menu.get_widget().get_surface())
        menu.get_widget().popdown()
        label.make_callback('activated')
        _settle()
        assert not release(190, 190)
    finally:
        menu.get_widget().unparent()
        top.delete()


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


def test_dial_value_pos():
    assert Widgets.Dial().get_widget().value_pos == 'knob'
    w = Widgets.Dial(dial_value_pos='bottom')
    assert w.get_widget().value_pos == 'bottom'
    w.set_dial_value_pos('none')
    assert w.get_widget().value_pos == 'none'
    with pytest.raises(ValueError):
        w.set_dial_value_pos('left')


def test_dial_marks():
    w = Widgets.Dial(marks=[0, (50, 'half'), 200])
    dial = w.get_widget()
    assert dial.values == [('0', 0, 0.0), ('half', 50, 150.0)]
    # they follow the limits
    w.set_limits(0, 200, 1)
    assert [tup[-1] for tup in dial.values] == [0.0, 75.0, 300.0]
    w.set_marks(None)
    assert dial.values == []


def test_dial_marks_only(app):
    marks = [(0, 'U'), (1, 'B'), (5, 'I')]
    calls = []
    w = Widgets.Dial(dtype=int, marks=marks, marks_only=True)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    assert w.get_value() == 0
    w.set_value(1)
    with pytest.raises(ValueError):
        w.set_value(2)
    for up in (True, True, False):
        w.get_widget().scroll(up)
    assert calls == [5, 1]
    assert w.get_widget().value_text == 'B'
    # to the closest one
    w.set_marks([(0, 'U'), (3, 'V')])
    assert w.get_value() == 0
    w.set_limits(2, 10, 1)
    assert w.get_value() == 3
    assert calls == [5, 1]

    calls.clear()
    w = Widgets.Dial(dtype=int, marks=marks[:2] + [(2, 'V')], wrap=True,
                     marks_only=True)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    for up in (True, True, True, True, False, False):
        w.get_widget().scroll(up)
    assert calls == [1, 2, 0, 1, 0, 2]


def test_frame_title(app):
    top = app.make_window("test")
    w = Widgets.Frame("Title")
    frame = w.get_widget()
    w.set_widget(Widgets.Label("contents"))
    top.set_widget(w)
    top.resize(400, 100)
    top.show()

    def get_rect():
        """Returns the left and height of the title."""
        lbl = frame.get_label_widget()
        if hasattr(lbl, 'compute_bounds'):
            rect = lbl.compute_bounds(frame)[1]
            return rect.get_x(), rect.get_height()
        rect = lbl.get_allocation()
        return rect.x, rect.height

    try:
        _wait_for(lambda: get_rect()[0] > 20)
        for pos in (0.5, 1.0):
            left, height = get_rect()
            w.set_title_pos(pos)
            _wait_for(lambda: get_rect()[0] > left + 50)
            assert get_rect()[0] > left + 50
        with pytest.raises(ValueError):
            w.set_title_pos(1.1)
        w.set_font('sans', 30)
        w.set_text(None)
        assert frame.get_label_widget() is None
        # it gets the font, too
        w.set_text("Other")
        assert frame.get_label() == "Other"
        _wait_for(lambda: get_rect()[1] > 1.5 * height)
        assert get_rect()[1] > 1.5 * height
    finally:
        top.delete()


def test_dial_font(app):
    w = Widgets.Dial(marks=[0, 50, 100])
    dial = w.get_widget()
    w.set_font('sans', 18)
    assert dial.fontsize == pytest.approx(24)       # in pixels
    assert not dial.font_bold
    font = w.get_font('sans', 9)
    font.set_weight(700)
    w.set_font(font)
    assert dial.fontsize == pytest.approx(12)
    assert dial.font_bold


def test_dial_fills_its_space(app):
    w = Widgets.Dial()
    vbox = Widgets.VBox()
    vbox.add_widget(w, stretch=1)
    top = _show(app, vbox)
    try:
        top.resize(300, 250)
        _settle(0.3)
        wd, ht = w.get_size()
        assert wd > 250 and ht > 200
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
    w.set_value(2.0)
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


def _skip_if_covered():
    """Skip the test if a window can't draw, as others cover all of it.

    With Wayland the size of such a window doesn't change until some part
    of it is visible again.
    """
    if not is_gtk4:
        return
    for window in Gtk.Window.list_toplevels():
        surface = window.get_surface()
        if (window.get_mapped() and isinstance(surface, Gdk.Toplevel) and
                surface.get_state() & Gdk.ToplevelState.SUSPENDED):
            pytest.skip("the window is covered by others")


def _wait_for(condition):
    """Wait until something is so, but not forever."""
    for i in range(50):
        if condition():
            return
        _settle(0.1)
    _skip_if_covered()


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


def test_tree_expansion_callbacks(app, calls):
    w = Widgets.TreeView(selection='multiple')
    w.setup_table([('Name', 'name')], 2, 'name')
    tree = {name: {'x': dict(name='x')} for name in 'ab'}
    w.set_tree(tree)
    top = _show(app, w)
    for name in ('expanded', 'collapsed'):
        w.add_callback(name, lambda w, path, name=name:
                       calls.append((name, path)))
    try:
        # only the user makes the callbacks
        w.expand_all(True)
        w.expand_all(False)
        w.select_path(['a', 'x'])
        assert w.get_expanded() == [['a']]
        w.update_tree({**tree, 'c': tree['a']}, expand_new=True)
        w.delete_tree({'c': {}})
        w.set_tree(tree)
        w.expand_all(True)
        w.clear()
        w.set_tree(tree)
        _settle(0.1)
        assert calls == []

        def user_expands(tf):
            # (as a click on the arrow does)
            if is_gtk4:
                w._tree_row_for(w._row_at(['b'])).set_expanded(tf)
            else:
                path = w.tv.get_model().get_path(w._path_to_item(['b']))
                if tf:
                    w.tv.expand_row(path, False)
                else:
                    w.tv.collapse_row(path)

        user_expands(True)
        user_expands(False)
        assert calls == [('expanded', ['b']), ('collapsed', ['b'])]
    finally:
        top.delete()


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


def test_gridbox_stretch(app):
    top = app.make_window("test")
    w = Widgets.GridBox(rows=2, columns=3)
    w.set_spacing(0)
    for i in range(2):
        for j in range(3):
            w.add_widget(Widgets.Button("x"), i, j)
    top.set_widget(w)
    top.resize(600, 200)
    top.show()

    def get_size(row, col):
        child = w.get_widget_at_cell(row, col).get_widget()
        if hasattr(child, 'compute_bounds'):
            size = child.compute_bounds(child)[1]
            return size.get_width(), size.get_height()
        size = child.get_allocation()
        return size.width, size.height

    try:
        # this child expands, but not if others stretch
        child = w.get_widget_at_cell(0, 0)
        child.set_expanding(horizontal=True)
        _wait_for(lambda: get_size(0, 0)[0] > 300)
        assert get_size(0, 0)[0] > 300
        w.set_column_stretch(1, 1)
        w.set_row_stretch(0, 1)
        _wait_for(lambda: get_size(0, 1)[0] > 300)
        assert get_size(0, 1)[0] > 300 > 3 * get_size(0, 0)[0]
        assert get_size(0, 1)[1] > 2 * get_size(1, 1)[1]
        # it goes where the row goes
        w.insert_row(0)
        _wait_for(lambda: get_size(1, 1)[1] > 2 * get_size(2, 1)[1])
        assert get_size(1, 1)[1] > 2 * get_size(2, 1)[1]
        # as before
        w.set_column_stretch(1, 0)
        _wait_for(lambda: get_size(1, 0)[0] > 300)
        assert get_size(1, 0)[0] > 300
        assert child.get_widget().get_hexpand()
        assert w.num_children() == 6
    finally:
        top.delete()


def _gridbox_labels():
    return [Widgets.Label(c) for c in "abc"]


def test_gridbox_stretch_follows_rows(app):
    w = Widgets.GridBox(rows=2, columns=3)
    w.set_row_stretch(1, 1)
    # a row that doesn't exist yet
    w.set_row_stretch(2, 2)
    w.append_row(_gridbox_labels())
    assert w._stretch[0] == {1: 1, 2: 2}
    w.insert_row(1, _gridbox_labels())
    assert w._stretch[0] == {2: 1, 3: 2}
    w.delete_row(2)
    assert w._stretch[0] == {2: 2}
    w.set_row_stretch(2, 0)
    assert w._stretch[0] == {}
    for method in (w.set_row_stretch, w.set_column_stretch):
        for args in ((-1, 1), (0, -1)):
            with pytest.raises(ValueError):
                method(*args)
    with pytest.raises(TypeError):
        w.add_widget(Widgets.Label("x"), 0, 0, stretch=1)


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
        # NOTE: GTK 3 sometimes loses this, if the window has just opened
        top.resize(wd, ht)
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


def _translate(w, native, x, y):
    """Translate from a native widget to the area of an MDI widget."""
    if is_gtk4:
        from ginga.gtk4w.GtkHelp import translate_coords
        return translate_coords(native, w.mdi_w.widget, x, y)
    return native.translate_coordinates(w.mdi_w, int(x), int(y))


def _wait_layout(w):
    """Wait until the subwindows are on the screen as they should be.

    This may take a while if the computer is busy.
    """
    def is_laid_out(frame):
        req, _ = frame.get_preferred_size()
        x, y = w.mdi_w.get_widget_position(frame)
        x2, y2 = _translate(w, frame, 0, 0)
        # (GTK 4 doesn't count the border)
        return (abs(x2 - x) < 3 and abs(y2 - y) < 3 and
                tuple(w.mdi_w.get_widget_size(frame)) == (req.width,
                                                          req.height))

    _wait_for(lambda: all(is_laid_out(native.frame)
                          for native in w.mdi_w.children))


def _geometry(w, subwin):
    """Get the actual position and size of a subwindow."""
    _wait_layout(w)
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
    _wait_layout(w)
    wd, ht = w.mdi_w.get_widget_size(native)
    return _translate(w, native, wd / 2, ht / 2)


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
    natives = [subwin.get_widget() for subwin in subwins]

    # a press in the contents raises the window, but is for the contents
    for i in (0, 1, 0):
        assert not mdi_w.drag_begin(*_middle(w, children[i].get_widget()))
        _wait_for(lambda: mdi_w.get_stacking_order()[-1] is natives[i])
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


def _wait_size(top, size, expected=None):
    """Ask for a size of a window until it has it, and return the size."""
    expected = size if expected is None else expected
    for i in range(20):
        # NOTE: GTK 3 sometimes loses this, if the window has just opened
        top.resize(*size)
        _settle(0.3)
        if tuple(top.get_size()) == expected:
            break
    else:
        _skip_if_covered()
    return tuple(top.get_size())


def test_window_resize(top):
    # both ways
    for size in [(500, 400), (700, 600), (400, 300)]:
        assert _wait_size(top, size) == size
    # just one of them
    assert _wait_size(top, (450, -1), (450, 300)) == (450, 300)
    # there is no lower limit for the user
    assert tuple(top.get_widget().get_size_request()) == (-1, -1)


def test_window_resize_before_show(app):
    top = app.make_window("test")
    top.set_widget(Widgets.Label("x"))
    top.resize(420, 330)
    top.show()
    try:
        _settle(0.5)
        assert tuple(top.get_size()) == (420, 330)
    finally:
        top.delete()


def test_widget_resize_is_a_start(app):
    top = app.make_window("test")
    vbox = Widgets.VBox()
    label, limited = Widgets.Label("x"), Widgets.Label("y")
    vbox.add_widget(label, stretch=1)
    vbox.add_widget(limited)
    top.set_widget(vbox)
    label.resize(450, 350)
    limited.set_min_size(200, 40)
    # not before it is shown
    _settle(0.3)
    assert tuple(label.get_widget().get_size_request()) == (450, 350)
    top.show()
    try:
        _settle(0.6)
        wd, ht = top.get_size()
        assert wd >= 450 and ht >= 390
        assert tuple(label.get_widget().get_size_request()) == (-1, -1)
        assert tuple(limited.get_widget().get_size_request()) == (200, 40)
        assert _wait_size(top, (300, 200)) == (300, 200)
        # a limit set meanwhile is kept
        label.resize(250, 150)
        label.set_min_size(220, 120)
        _settle(0.3)
        assert tuple(label.get_widget().get_size_request()) == (220, 120)
    finally:
        top.delete()


@_no_layout_warning
def test_mdi_saved_size(top):
    w = Widgets.MDIWidget()
    top.set_widget(w)
    child = Widgets.Label("a")
    child.extdata.mdi_size = (350, 320)
    subwin = w.add_widget(child, title="x")
    top.show()
    _settle(0.5)
    assert _geometry(w, subwin) == (0, 0, 350, 320)


def _get_size(native):
    """Get the actual size of a native widget."""
    if is_gtk4:
        return native.get_width(), native.get_height()
    return native.get_allocated_width(), native.get_allocated_height()


def _pane_widths(w):
    """Get the actual widths of the panes of a splitter."""
    return [_get_size(w._child_pane[child][1])[0]
            for child in w.get_children()]


def test_splitter_keeps_proportions(top):
    w = Widgets.Splitter()
    for i in range(3):
        w.add_widget(Widgets.Label(str(i)))
    w.set_sizes([200, 400, 200])
    top.set_widget(w)
    assert _wait_size(top, (820, 300)) == (820, 300)
    w.set_sizes([200, 400, 200])

    def is_set():
        # (they are scaled to fill the splitter)
        wd1, wd2, wd3 = _pane_widths(w)
        return (abs(wd2 - 2 * wd1) < 4 and abs(wd3 - wd1) < 4 and
                wd1 + wd2 + wd3 > 790)

    _wait_for(is_set)
    assert is_set()
    before = _pane_widths(w)

    # all of them get smaller, and then larger again
    assert _wait_size(top, (420, 300)) == (420, 300)
    _wait_for(lambda: _pane_widths(w)[0] < 120)
    for wd, old in zip(_pane_widths(w), before):
        assert abs(wd - old / 2) < 15
    assert _wait_size(top, (820, 300)) == (820, 300)
    _wait_for(lambda: _pane_widths(w)[0] > 180)
    for wd, old in zip(_pane_widths(w), before):
        assert abs(wd - old) < 5


def _make_splitter(top, sizes, width):
    w = Widgets.Splitter()
    for i in range(len(sizes)):
        w.add_widget(Widgets.Label(str(i)))
    w.set_sizes(sizes)
    top.set_widget(w)
    assert _wait_size(top, (width, 300)) == (width, 300)
    return w


def _wait_proportions(w, sizes):
    def is_set():
        widths = _pane_widths(w)
        scale = sum(widths) / sum(sizes)
        return all(abs(wd - size * scale) < 4
                   for wd, size in zip(widths, sizes))
    _wait_for(is_set)
    assert is_set(), _pane_widths(w)


def test_splitter_scales_the_sizes(top):
    # set before the window is open
    sizes = [100, 200, 300, 400]
    w = _make_splitter(top, sizes, 800)
    _wait_proportions(w, sizes)
    for width in (500, 1200, 800):
        assert _wait_size(top, (width, 300)) == (width, 300)
        _wait_proportions(w, sizes)
    # much more, or less, than there is
    for sizes in ([10, 10, 10, 10], [4000, 2000, 2000, 2000]):
        w.set_sizes(sizes)
        _wait_proportions(w, sizes)
    # the actual sizes don't change anything
    sizes = w.get_sizes()
    widths = _pane_widths(w)
    w.set_sizes(sizes)
    _settle(0.2)
    assert _pane_widths(w) == widths
    assert w.get_sizes() == sizes
    # nothing to divide the space by
    w.set_sizes([0, 0, 0, 0])
    assert w.get_sizes() == sizes


def test_splitter_keeps_a_moved_handle(top):
    w = _make_splitter(top, [100, 100, 100], 600)
    _wait_proportions(w, [100, 100, 100])
    # as when the user drags it
    w.panes[0].set_position(300)
    _wait_for(lambda: abs(_pane_widths(w)[0] - 300) < 3)
    sizes = _pane_widths(w)
    assert abs(sizes[0] - 300) < 3
    for width in (900, 600):
        assert _wait_size(top, (width, 300)) == (width, 300)
        _wait_proportions(w, sizes)


def test_get_font_family(app):
    def family(name):
        return GtkHelp.get_font(name, 12).get_family()

    # (Pango would take quotes as a part of the name)
    for name in ('fixed', 'sans', 'Courier', 'No Such Family'):
        assert '"' not in family(name)
    font = GtkHelp.get_font('sans;italic;bold', 12)
    assert font.get_style() == Pango.Style.ITALIC
    assert font.get_weight() == Pango.Weight.BOLD


def test_get_font_equivalent_family(app, monkeypatch):
    # a font that isn't in Pango's list, but has an equivalent
    monkeypatch.setattr(GtkHelp, '_get_actual_family',
                        lambda name: 'Equivalent')
    monkeypatch.setattr(GtkHelp, '_gtk_has_family',
                        lambda name: name == 'Equivalent')
    font = GtkHelp.get_font('Some Family', 12)
    assert font.get_family() == 'Equivalent'


@pytest.mark.filterwarnings("ignore:Gtk.:DeprecationWarning")
@pytest.mark.parametrize('renderer', ['cairo', 'pil', 'agg', 'opencv',
                                      'vulkan'])
def test_redraw_before_the_viewer_has_a_size(app, renderer):
    import logging
    ImageViewGtk = importlib.import_module(
        Widgets.__name__.replace('Widgets', 'ImageViewGtk'))
    logger = logging.getLogger('test_early_redraw')
    records = []
    handler = logging.Handler()
    handler.emit = records.append
    logger.addHandler(handler)
    viewer = ImageViewGtk.ImageViewGtk(logger=logger)
    try:
        viewer.choose_renderer(renderer)
    except Exception:
        pytest.skip(f"{renderer} is not available")
    viewer.redraw_now()
    assert [rec.getMessage() for rec in records
            if rec.levelno >= logging.ERROR] == []


@pytest.mark.filterwarnings("ignore:Gtk.:DeprecationWarning")
@pytest.mark.skipif(is_gtk4, reason="gtk3 only")
def test_mdi_background(top):
    import cairo
    from ginga.gw.mdi import MDI_BACKGROUND
    w = Widgets.MDIWidget()
    top.set_widget(w)
    _wait_size(top, (300, 200))
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 300, 200)
    w.mdi_w.draw(cairo.Context(surface))
    offset = 100 * surface.get_stride() + 150 * 4
    pixel = bytes(surface.get_data()[offset:offset + 3])
    assert pixel == bytes.fromhex(MDI_BACKGROUND[1:])


def test_treeview_select_in_collapsed(app, calls):
    w = Widgets.TreeView(selection='multiple')
    w.setup_table([('Name', 'name')], 3, 'name')
    leaf = dict(x=dict(name='x'), y=dict(name='y'))
    w.set_tree(dict(a=dict(b=leaf), c=dict(d=leaf)))
    w.add_callback('selected', lambda w, sel: calls.append(sel))
    w.select_path(['a', 'b', 'y'])
    assert w.get_selected_paths() == [['a', 'b', 'y']]
    # only what is needed is expanded
    assert sorted(w.get_expanded()) == [['a'], ['a', 'b']]
    w.select_path(['a', 'b', 'y'], state=False)
    w.select_path(['c', 'd', 'x'], state=False)
    assert w.get_selected_paths() == []
    assert sorted(w.get_expanded()) == [['a'], ['a', 'b']]
    assert calls == []


@pytest.mark.parametrize('dragable', [False, True])
def test_treeview_focus_selects_nothing(top, dragable):
    w = Widgets.TreeView(dragable=dragable)
    w.setup_table([('Name', 'name')], 1, 'name')
    w.set_tree({name: dict(name=name) for name in 'abc'})
    top.set_widget(w)
    _wait_size(top, (300, 200))
    if not is_gtk4:
        w.tv.grab_focus()
    _settle(0.2)
    assert len(w.get_selected()) == 0
    w.select_path(['b'])
    assert list(w.get_selected()) == ['b']


# (matplotlib uses deprecated functions of GTK 4)
@pytest.mark.filterwarnings("ignore:Gtk.:DeprecationWarning")
def test_plot_size(app):
    pytest.importorskip('matplotlib')
    pytest.importorskip('cairo')
    from ginga.gw import Plot
    from ginga.plot.PlotView import PlotViewGw
    from ginga.misc import log

    top = app.make_window("test")
    plot = Plot.PlotWidget(PlotViewGw(logger=log.get_logger('test',
                                                            null=True)),
                           width=400, height=300)
    label = Widgets.Label("x")
    w = Widgets.Splitter(orientation='vertical')
    w.add_widget(plot)
    w.add_widget(label)
    top.set_widget(w)
    minimum, natural = plot.get_widget().get_preferred_size()
    assert (natural.width, natural.height) == (400, 300)
    assert max(minimum.width, minimum.height) < 50
    top.show()
    try:
        # it gets most of the space, but doesn't limit the window
        assert _wait_size(top, (450, 400)) == (450, 400)
        assert _get_size(plot.get_widget())[1] > 250
        assert _wait_size(top, (300, 200)) == (300, 200)
    finally:
        top.delete()


def test_resize_on_hidden_page(app):
    # e.g. a size from a saved layout, on a page that isn't shown
    top = app.make_window("test")
    tabs = Widgets.TabWidget()
    shown, hidden = Widgets.Label("a"), Widgets.VBox()
    tabs.add_widget(shown, title="a")
    tabs.add_widget(hidden, title="b")
    hidden.resize(600, 700)
    top.set_widget(tabs)
    top.show()
    try:
        _settle(0.5)
        assert not hidden.get_widget().get_mapped()
        assert _wait_size(top, (400, 300)) == (400, 300)
        # also if the window is shown already
        hidden.resize(650, 600)
        _settle(0.5)
        assert _wait_size(top, (350, 250)) == (350, 250)
    finally:
        top.delete()


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_toolbar_scrolls(app, orientation):
    top = app.make_window("test")
    w = Widgets.Toolbar(orientation=orientation)
    for i in range(40):
        w.add_action(f"Button {i}")
    horizontal = (orientation == 'horizontal')
    box = Widgets.VBox() if horizontal else Widgets.HBox()
    box.add_widget(w)
    box.add_widget(Widgets.Label("x"), stretch=1)
    top.set_widget(box)
    top.show()
    native = w.get_widget()
    first, last = native._buttons
    adj = native._adjustment

    def buttons():
        return [(button.get_visible(), button.get_sensitive())
                for button in (first, last)]

    try:
        size = (400, 200) if horizontal else (300, 250)
        assert _wait_size(top, size) == size
        _wait_for(first.get_visible)
        assert buttons() == [(True, False), (True, True)]
        assert min(_get_size(native)) > 10

        # clicks go to the end, and back
        last.emit('clicked')
        _settle(0.2)
        assert adj.get_value() > 0
        assert buttons() == [(True, True), (True, True)]
        while last.get_sensitive():
            last.emit('clicked')
            _settle(0.1)
        assert adj.get_value() == adj.get_upper() - adj.get_page_size()
        assert buttons() == [(True, True), (True, False)]
        while first.get_sensitive():
            first.emit('clicked')
            _settle(0.1)
        assert adj.get_value() == 0

        # so does the mouse wheel, in either direction
        controller = getattr(native, '_scroll_controller', None)
        if controller is None:
            controller = Gtk.EventControllerScroll.new(
                Gtk.EventControllerScrollFlags.BOTH_AXES)
        assert native._scroll_cb(controller, 0, 2)
        assert adj.get_value() > 0
        assert native._scroll_cb(controller, -5000, 0)
        assert adj.get_value() == 0

        # no buttons if everything fits
        for child in list(w.get_children())[2:]:
            w.remove(child)
        _wait_for(lambda: not first.get_visible())
        assert not first.get_visible() and not last.get_visible()
        assert not native._scroll_cb(controller, 0, 1)
    finally:
        top.delete()


# (used to load images that may be animated)
@pytest.mark.filterwarnings(
    "ignore:GdkPixbuf.PixbufAnimation:DeprecationWarning")
def test_image_keeps_its_size(top):
    area, vbox, image = Widgets.ScrollArea(), Widgets.VBox(), Widgets.Image()
    image.load_file(os.path.join(icondir, 'ginga-512x512.png'))
    vbox.add_widget(image)
    area.set_widget(vbox)
    top.set_widget(area)
    adj = area.get_widget().get_vadjustment()

    # not larger than it is
    assert _wait_size(top, (700, 650)) == (700, 650)
    _wait_for(lambda: _get_size(image.get_widget())[1] == 512)
    assert _get_size(image.get_widget())[1] == 512

    # and if there is less space, it can be scrolled
    assert _wait_size(top, (300, 250)) == (300, 250)
    _wait_for(lambda: adj.get_page_size() < 260)
    assert _get_size(image.get_widget()) == (512, 512)
    assert adj.get_upper() >= 512
    area.scroll_to_end()
    _settle(0.2)
    end = adj.get_upper() - adj.get_page_size()
    assert adj.get_value() == end > 200

    # to a fraction, in either direction and within limits
    hadj = area.get_widget().get_hadjustment()
    for pct, expected in [(0.5, 0.5), (0.0, 0.0), (3, 1.0), (-1, 0.0)]:
        area.scroll_to_pct(pct)
        assert adj.get_value() == pytest.approx(expected * end)
        assert hadj.get_value() == 0
    area.scroll_to_pct(0.25, vertical=False, horizontal=True)
    assert adj.get_value() == 0
    assert hadj.get_value() == pytest.approx(
        0.25 * (hadj.get_upper() - hadj.get_page_size())) != 0


@pytest.mark.parametrize('make', [lambda: Widgets.SpinBox(dtype=float),
                                  lambda: Widgets.Slider(dtype=float)])
def test_set_limits_keeps_value(app, calls, make):
    w = make()
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    w.set_limits(-10, 10, 0.5)
    assert w.get_value() == 0
    w.set_value(7.5)
    w.set_limits(0, 100, 0.5)
    assert w.get_value() == 7.5
    w.set_limits(0, 5, 0.5)
    assert w.get_value() == 5
    # over the limit, so there is no change
    w.set_value(80)
    # only the user makes the callback, and each time
    assert calls == []
    w.get_widget().get_adjustment().set_value(2.5)
    w.get_widget().get_adjustment().set_value(3.5)
    assert calls == [2.5, 3.5]


def test_spinbox_shows_value(app):
    w = Widgets.SpinBox(dtype=int)
    w.set_limits(0, 100)
    assert w.get_widget().get_text() == '0'
    w = Widgets.SpinBox(dtype=float)
    w.set_limits(-10, 10, 0.1)
    w.set_value(5.5)
    assert w.get_widget().get_text() == '5.50'
    w.set_decimals(1)
    assert w.get_widget().get_text() == '5.5'


def test_radiobutton_group(app, calls):
    first = Widgets.RadioButton("0")
    buttons = [first] + [Widgets.RadioButton(str(i), group=first)
                         for i in (1, 2)]
    for i, w in enumerate(buttons):
        w.add_callback('activated', lambda w, tf, i: calls.append((i, tf)), i)

    # by the program: no callbacks, for any of them
    for i in (0, 2, 1):
        buttons[i].set_state(True)
        assert [w.get_state() for w in buttons] == [j == i for j in range(3)]
    assert calls == []

    # by the user
    buttons[2].get_widget().toggle()
    assert sorted(calls) == [(1, False), (2, True)]


def test_combobox_choice(app, calls):
    w = Widgets.ComboBox()
    w.add_callback('activated', lambda w, idx: calls.append(idx))
    assert (w.get_index(), w.get_text()) == (-1, '')
    for text in ('b', 'd', 'c'):
        w.insert_alpha(text)
    # the first item is chosen, and stays that
    assert (w.get_index(), w.get_text()) == (0, 'b')
    w.insert_alpha('a')
    assert (w.get_index(), w.get_text()) == (1, 'b')
    # deleting it chooses the one in its place
    w.delete_alpha('b')
    assert (w.get_index(), w.get_text()) == (1, 'c')
    w.set_index(2)
    w.delete_alpha('d')
    assert (w.get_index(), w.get_text()) == (1, 'c')
    w.clear()
    assert (w.get_index(), w.get_text()) == (-1, '')
    w.append_text('e')
    assert (w.get_index(), w.get_text()) == (0, 'e')
    assert calls == []


def test_progressbar_text(app):
    w = Widgets.ProgressBar()
    w.set_value(0.29)
    assert w.get_widget().get_show_text()
    assert w.get_widget().get_text() == '29%'


def test_gridbox_shows_new_widgets(top):
    grid = Widgets.GridBox(rows=1, columns=1)
    grid.add_widget(Widgets.Label("a"), 0, 0)
    top.set_widget(grid)
    _settle()
    # when the grid is already shown
    labels = [Widgets.Label(text) for text in "bcd"]
    grid.insert_row(0, [labels[0]])
    grid.append_row([labels[1]])
    grid.add_widget(labels[2], 1, 1)
    _wait_for(lambda: all(w.get_widget().get_mapped() for w in labels))
    assert all(w.get_widget().get_mapped() for w in labels)


EXIT_SCRIPT = """
import importlib, sys, time
Widgets = importlib.import_module(sys.argv[1])
from gi.repository import GLib
app = Widgets.Application()
top, tabs = app.make_window("test"), Widgets.TabWidget()
for title in ("a", "b"):
    tabs.add_widget(Widgets.Label(title), title=title)
top.set_widget(tabs)
top.show()
end = time.time() + 0.5
while time.time() < end:
    GLib.MainContext.default().iteration(False)
top.delete()
"""


def test_exit_after_deleting_tabs():
    # Gtk frees the notebook after Python has shut down
    proc = subprocess.run([sys.executable, '-c', EXIT_SCRIPT,
                           Widgets.__name__], capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr.decode()


def test_window_is_fullscreen(top):
    """is_fullscreen() follows the state of the window, and isn't confused
    by maximizing it."""
    def wait_for(func, value):
        # it is up to the window manager when (and if) this happens
        end = time.time() + 3.0
        while func() != value and time.time() < end:
            _settle(0.05)
        return func() == value

    assert not top.is_fullscreen()
    for _ in range(2):
        top.fullscreen()
        if not wait_for(top.is_fullscreen, True):
            pytest.skip("no window manager that does fullscreen")
        top.unfullscreen()
        assert wait_for(top.is_fullscreen, False)
        _settle(0.2)
    top.maximize()
    if wait_for(top.is_maximized, True):
        assert not top.is_fullscreen()
        top.unmaximize()
        assert wait_for(top.is_maximized, False)
    assert not top.is_fullscreen()


@pytest.mark.parametrize('size,expected', [
    ((300, 250), (300, 250)), ((600, 500), (600, 500)),
    ((300, -1), (300, 400)), ((-1, 250), (500, 250))])
def test_window_resize_after_contents(app, size, expected):
    """The size given to the window last counts, not the one its contents
    were given before (the -g option of the reference viewer)."""
    top = app.make_window("test")
    vbox = Widgets.VBox()
    vbox.add_widget(Widgets.Label("x"), stretch=1)
    vbox.resize(500, 400)
    top.resize(500, 400)
    top.set_widget(vbox)
    top.show()
    top.resize(*size)
    try:
        # (_wait_size() isn't used, as it repeats the resize)
        _settle(0.8)
        wd, ht = top.get_size()
        if is_gtk4 and size[1] < 0:
            # NOTE: with Wayland the title bar is a part of the window, which
            # opened with enough space for it and the contents
            _, rect = vbox.get_widget().compute_bounds(top.get_widget())
            ht -= int(rect.get_y())
        assert (wd, ht) == expected
        assert tuple(vbox.get_widget().get_size_request()) == (-1, -1)
    finally:
        top.delete()


def test_window_resize_keeps_min_size(app):
    top = app.make_window("test")
    vbox = Widgets.VBox()
    vbox.set_min_size(400, 300)
    top.set_widget(vbox)
    top.show()
    top.resize(200, 150)
    try:
        _settle(0.5)
        wd, ht = top.get_size()
        assert wd >= 400 and ht >= 300
        assert tuple(vbox.get_widget().get_size_request()) == (400, 300)
    finally:
        top.delete()


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_toolbar_separator(app, orientation):
    """The separator is a thin line across the toolbar."""
    top = app.make_window("test")
    w = Widgets.Toolbar(orientation=orientation)
    w.add_action("A")
    w.add_separator()
    w.add_action("B")
    horizontal = (orientation == 'horizontal')
    box = Widgets.VBox() if horizontal else Widgets.HBox()
    box.add_widget(w)
    top.set_widget(box)
    top.show()
    try:
        _settle(0.5)
        button, sep = [child.get_widget() for child in w.get_children()[:2]]
        assert isinstance(sep, Gtk.Separator if is_gtk4
                          else Gtk.SeparatorToolItem)
        along, across = _get_size(sep)[::1 if horizontal else -1]
        length = _get_size(button)[1 if horizontal else 0]
        assert 0 < along < 20
        assert across > length / 2
    finally:
        top.delete()


@pytest.mark.skipif('gtk4' not in Widgets.__name__,
                    reason="for the dialogs that are GTK 4's own")
@pytest.mark.parametrize('name', ['ColorDialog', 'FileDialog'])
def test_native_dialog_close(app, name):
    """Made if the user dismisses the dialog, but not for hide()."""
    from gi.repository import GLib, Gtk

    class NativeDialog:
        def __init__(self, code):
            self.code = code

        def finish(self, result):
            raise GLib.Error.new_literal(Gtk.DialogError.quark(), "x",
                                         self.code)
        choose_rgba_finish = finish

    dialog = getattr(Widgets, name)(title='x')
    args = () if name == 'ColorDialog' else ('finish',)
    calls = []
    dialog.add_callback('close', lambda w: calls.append(w))
    dialog._done_cb(NativeDialog(Gtk.DialogError.CANCELLED), None, *args)
    assert calls == []
    dialog._done_cb(NativeDialog(Gtk.DialogError.DISMISSED), None, *args)
    assert calls == [dialog]


@pytest.mark.parametrize('cls', ['TextEntry', 'TextEntrySet'])
def test_entry_length(app, cls):
    w = getattr(Widgets, cls)()
    entry = w.get_widget() if cls == 'TextEntry' else w.entry
    w.set_length(12)
    assert entry.get_width_chars() == 12
    w.set_text('x' * 20)            # it doesn't limit the text
    assert w.get_text() == 'x' * 20


@pytest.mark.parametrize('how', ['argument', 'method'])
def test_slider_tracking(app, calls, how):
    def press(w, down):
        if is_gtk4:
            class Controller:
                def get_current_event(self):
                    return self

                def get_event_type(self):
                    return (Gdk.EventType.BUTTON_PRESS if down
                            else Gdk.EventType.BUTTON_RELEASE)
            w._event_cb(Controller(), None)
        else:
            event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS if down
                                  else Gdk.EventType.BUTTON_RELEASE)
            w.get_widget().emit('event', event)

    def make(track):
        if how == 'argument':
            w = Widgets.Slider(track=track)
        else:
            w = Widgets.Slider(track=not track)
            w.set_tracking(track)
        w.set_limits(0, 10, 1)
        w.add_callback('value-changed', lambda w, val: calls.append(val))
        return w

    def move(w, val):
        w.get_widget().emit('change-value', Gtk.ScrollType.JUMP, val)

    w = make(False)
    press(w, True)
    move(w, 3)
    move(w, 5)
    assert calls == []
    press(w, False)
    assert calls == [5]
    press(w, True)                  # nothing has changed
    press(w, False)
    assert calls == [5]
    move(w, 6)                      # e.g. with the keyboard
    assert calls == [5, 6]
    press(w, True)
    w.set_value(2)                  # the program makes no callback
    press(w, False)
    assert calls == [5, 6]

    calls.clear()
    w = make(True)
    press(w, True)
    move(w, 3)
    move(w, 5)
    assert calls == [3, 5]
    press(w, False)
    assert calls == [3, 5]


def test_set_expanding(app):
    box = Widgets.VBox()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    two.set_expanding(vertical=True)
    box.add_widget(one, stretch=0)
    box.add_widget(two, stretch=0)
    top = _show(app, box)
    try:
        ht1, ht2 = [w.get_widget().get_height() if is_gtk4 else
                    w.get_widget().get_allocated_height()
                    for w in (one, two)]
        assert ht2 > 2 * ht1
    finally:
        top.delete()
    # `False` leaves it as it is
    two.set_expanding(horizontal=True)
    assert two.get_widget().get_vexpand()
    assert two.get_widget().get_hexpand()


def test_fixed_layout(app, calls):
    w = Widgets.FixedLayout()
    w.add_callback('widget-added', lambda w, child: calls.append(child))
    one, two = Widgets.Button("one"), Widgets.Button("two")
    w.add_widget(one, 10, 20)
    top = _show(app, w)
    try:
        w.add_widget(two, 50, 70)   # also if it is shown
        _settle()
        assert calls == w.get_children() == [one, two]
        for child, pos in ((one, (10, 20)), (two, (50, 70))):
            child_w = child.get_widget()
            assert child_w.get_mapped()
            if is_gtk4:
                found, rect = child_w.compute_bounds(w.get_widget())
                assert (rect.get_x(), rect.get_y()) == pos
            else:
                assert child_w.translate_coordinates(
                    w.get_widget(), 0, 0) == pos
        w.remove(one)
        assert w.get_children() == [two]
        assert not _is_inside(one, w)
    finally:
        top.delete()


def test_dialog_window_methods(app, calls):
    w = Widgets.Dialog(title="one", buttons=[("OK", 1)])
    w.add_callback('close', lambda w: calls.append('close'))
    w.set_title("two")
    assert w.get_widget().get_title() == "two"
    w.raise_()                      # does nothing before it is shown
    w.show()
    _settle()
    w.raise_()
    w.close()
    assert calls == ['close']
    w.delete()
    _settle()


def test_process_events(app, calls):
    GLib.idle_add(lambda: calls.append('idle') and False)
    app.process_events()
    assert calls == ['idle']


@needs_gtk4
def test_process_events_periodic(app):
    # these are always waiting, but that shouldn't keep us from returning
    counts = [0, 0]
    done = []

    def periodic(i):
        counts[i] += 1
        app.process_events()
        if len(done) > 0:
            raise RuntimeError("stop")

    bnchs = [Widgets.Bunch.Bunch(method=lambda i=i: periodic(i))
             for i in range(2)]
    ids = [GLib.idle_add(app._process_custom_events, b) for b in bnchs]
    assert len(ids) == 2
    app.process_events()
    before = list(counts)
    assert min(before) >= 1
    _settle(0.1)
    # and they continue after that
    assert min(counts) > max(before)
    for bnch in bnchs:
        bnch.method = lambda: None
    app._process_custom_events = lambda bnch: None


@needs_gtk4
def test_application_no_warnings():
    code = ("from ginga.gtk4w import Widgets; "
            "app = Widgets.Application(); app.process_events()")
    proc = subprocess.run([sys.executable, '-c', code], capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0
    assert 'g_application' not in proc.stderr


@pytest.mark.parametrize('notoggle', [False, True])
def test_expander_program_opens(app, notoggle):
    calls = []
    w = Widgets.Expander("title", notoggle=notoggle)
    for name in ('opened', 'closed'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    # also before it has contents, or is shown
    for tf in (False, True, True, False, True):
        w.expand(tf)
    assert calls == ['opened', 'closed', 'opened']
    child = Widgets.Label("one")
    w.set_widget(child)
    top = _show(app, w)
    try:
        assert child.get_widget().get_mapped()
        calls.clear()
        if notoggle:
            assert not w.get_widget().activate()    # nothing to click
            _settle()
            assert calls == []
            w.expand(False)
        else:
            # once is enough
            toggle = w.get_widget() if is_gtk4 else w.toggle.get_widget()
            toggle.activate()
        _settle(0.5)
        assert calls == ['closed']
        assert not child.get_widget().get_mapped()
    finally:
        top.delete()


@pytest.mark.skipif(is_gtk4, reason="gtk3 only")
def test_tableview_column_editable_by_key(app):
    w = Widgets.TableView(columns=[('A', 'a'), ('B', 'b')])
    w.append_row(dict(a='1', b='2'))
    w.set_column_editable('b', True)
    assert w._editable_cols == {1}
    w.set_column_editable('b', False)
    w.set_column_editable(0, True)
    assert w._editable_cols == {0}
    with pytest.raises(ValueError):
        w.set_column_editable('c', True)
    # the columns can also be set up as for a tree
    w = Widgets.TableView()
    w.setup_table([('A', 'a'), ('B', 'b')], 1, 'a')
    w.set_column_editable('b', True)
    assert w._editable_cols == {1}


@needs_gtk4
@pytest.mark.parametrize('kind', ['context', 'menubar'])
def test_menu_tooltips(app, kind):
    label = Widgets.Label("x")
    vbox = Widgets.VBox()
    if kind == 'menubar':
        bar = Widgets.Menubar()
        menu = bar.add_name("File")
        vbox.add_widget(bar)
    else:
        menu = Widgets.Menu()
    vbox.add_widget(label)
    # NOTE: two items have the same name
    menu.add_name("One").set_tooltip("first")
    menu.add_name("Two", checkable=True)
    menu.add_separator()
    submenu = menu.add_menu("Sub")
    submenu.add_name("A").set_tooltip("in submenu")
    menu.add_name("One").set_tooltip("last")
    top = _show(app, vbox)

    def find(widget, name):
        child = widget.get_first_child()
        while child is not None:
            if child.__gtype__.name == name:
                yield child
            yield from find(child, name)
            child = child.get_next_sibling()

    if kind == 'menubar':
        popover = next(find(bar.get_widget(), 'GtkPopoverMenu'))
    else:
        popover = menu.get_widget()

    def get_tooltips():
        if kind == 'menubar':
            popover.popup()
        else:
            menu.popup(label)
        _settle()
        res = [(button.get_property('text'), button.get_tooltip_text())
               for button in find(popover, 'GtkModelButton')]
        popover.popdown()
        _settle()
        return res

    try:
        assert get_tooltips() == [("One", "first"), ("Two", None),
                                  ("Sub", None), ("A", "in submenu"),
                                  ("One", "last")]
        # changes show when it is opened again
        menu.add_name("Three").set_tooltip("new")
        menu.get_menu("Two").set_tooltip("second")
        assert get_tooltips()[1] == ("Two", "second")
        assert get_tooltips()[-1] == ("Three", "new")
    finally:
        if kind == 'context':
            popover.unparent()
        top.delete()


@needs_gtk4
def test_entry_history(app):
    w = Widgets.TextEntry()
    for text in ('one', 'two'):
        w.set_text(text)
        w.get_widget().emit('activate')
    w.set_text('')
    ctrl = [c for c in w.get_widget().observe_controllers()
            if isinstance(c, Gtk.EventControllerKey) and
            c.get_propagation_phase() == Gtk.PropagationPhase.CAPTURE][0]

    def press(key):
        return ctrl.emit('key-pressed', key, 0, Gdk.ModifierType(0))

    shown = []
    for key in (Gdk.KEY_Up, Gdk.KEY_Up, Gdk.KEY_Up, Gdk.KEY_Down):
        assert press(key)
        shown.append(w.get_text())
    assert shown == ['two', 'one', 'one', 'two']
    assert not press(Gdk.KEY_a)


@pytest.mark.skipif(is_gtk4, reason="gtk3 only")
def test_expander_title_stays_left(app):
    w = Widgets.Expander("title")
    w.set_widget(Widgets.Label("one"))
    for tf in (False, True, False):
        w.expand(tf)
        inner = w.toggle.get_widget().get_child()
        assert inner.get_halign() == Gtk.Align.START


@pytest.mark.skipif(is_gtk4, reason="gtk3 only")
@pytest.mark.parametrize('display, expected', [('GdkX11Display', 1),
                                               ('GdkWaylandDisplay', 0)])
def test_viewer_process_updates(display, expected):
    from ginga.gtk3w.ImageViewGtk import ImageViewGtk

    class Window:
        count = 0

        def get_display(self):
            return type(display, (), {})()

        def process_updates(self, tf):
            self.count += 1

    class Stub:
        logger = logging.getLogger('test')
        wtype = 'widget'
        surface = object()
        win = Window()

        class renderer:
            dims = (10, 10)

        class imgwin:
            queue_draw_area = staticmethod(lambda *args: None)

        def _renderer_to_surface(self):
            pass

        def get_window_size(self):
            return (10, 10)

    stub = Stub()
    stub.imgwin.get_window = lambda: stub.win
    ImageViewGtk.update_widget(stub)
    assert stub.win.count == expected


@pytest.mark.parametrize('name', ['HBox', 'VBox', 'GridBox', 'Splitter',
                                  'TabWidget', 'StackWidget', 'MDIWidget',
                                  'Toolbar', 'Frame', 'Expander',
                                  'ScrollArea', 'TopLevel'])
def test_container_callbacks(app, name):
    """The same test is used with every toolkit."""
    w = getattr(Widgets, name)()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    calls = []
    for cb_name in ('widget-added', 'widget-removed'):
        w.add_callback(cb_name, lambda w, child, cb_name=cb_name:
                       calls.append((cb_name, child)))

    def check(*expected):
        assert calls == [('widget-' + what, child)
                         for what, child in expected]
        calls.clear()

    if hasattr(w, 'set_widget'):
        w.set_widget(one)
        check(('added', one))
        w.set_widget(two)
        check(('removed', one), ('added', two))
        assert w.get_children() == [two]
        w.remove(two)
        check(('removed', two))
        w.set_widget(one)
        check(('added', one))
        w.remove_all()
        check(('removed', one))
    else:
        for col, child in enumerate((one, two)):
            w.add_widget(child, *((0, col) if name == 'GridBox' else ()))
            check(('added', child))
        w.remove(one)
        check(('removed', one))
        if hasattr(w, 'insert_widget'):
            w.insert_widget(0, one)
        else:
            w.add_widget(one, *((0, 0) if name == 'GridBox' else ()))
        check(('added', one))
        children = list(w.get_children())
        assert len(children) == 2
        w.remove_all()
        check(*[('removed', child) for child in children])
    assert w.num_children() == 0


def test_set_scroll_pos(app):
    w = Widgets.TextArea()
    w.set_text('line\n' * 100)
    top = _show(app, w)
    try:
        _settle()
        vadj = w.get_widget().get_vadjustment()
        end = vadj.get_upper() - vadj.get_page_size()
        assert end > 50
        for pos in (0.5, 1, 0, 1.0, 0.0):
            w.set_scroll_pos(pos)
            assert vadj.get_value() == pytest.approx(pos * end, abs=1)
        for pos in (-1, 1.01, 5, float('nan')):
            with pytest.raises(ValueError):
                w.set_scroll_pos(pos)
        assert vadj.get_value() == 0
    finally:
        top.delete()
