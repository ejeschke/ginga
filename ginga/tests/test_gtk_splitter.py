"""Tests for the minimum pane sizes of gtk Splitters.

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable -- run it in each environment
to cover both.  Everything is skipped when gi or a display is missing.
"""

import importlib
import os
import time

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

toolkit = None
for _name in ('gtk3', 'gtk4'):
    try:
        Widgets = importlib.import_module(f'ginga.{_name}w.Widgets')
        toolkit = _name
        break
    except Exception:                                  # pragma: no cover
        continue
if toolkit is None:                                    # pragma: no cover
    pytest.skip("no gtk backend importable", allow_module_level=True)

from gi.repository import GLib  # noqa: E402

from ginga.misc import log  # noqa: E402


@pytest.fixture(scope='module')
def app():
    return Widgets.Application(logger=log.get_logger('test', null=True))


def _flush(secs=0.3):
    # long enough for the window to be laid out again
    ctx = GLib.MainContext.default()
    t0 = time.time()
    while time.time() - t0 < secs:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


_keep = []


def _splitter():
    # the middle pane holds contents much wider than its minimum
    sp = Widgets.Splitter(orientation='horizontal')
    kids = []
    for i in range(3):
        box = Widgets.HBox()
        for j in range(6 if i == 1 else 1):
            box.add_widget(Widgets.Button(f"Button number {j}"))
        sp.add_widget(box)
        kids.append(box)
    top = Widgets.TopLevel()
    top.set_widget(sp)
    top.resize(1500, 300)
    top.show()
    _keep.append(top)
    _flush()
    return sp, kids


def _set(sp, sizes):
    # gtk takes the handle positions: the last pane gets what is left
    sp.set_sizes(sizes)
    _flush()
    return sp.get_sizes()


def test_minimum_size_zero_lets_the_pane_close(app):
    sp, kids = _splitter()
    sp.set_minimum_size(kids[1], 0)
    assert _set(sp, [700, 0])[1] == 0


def test_minimum_size_is_a_floor(app):
    sp, kids = _splitter()
    sp.set_minimum_size(kids[1], 200)
    # exactly the minimum given, not the contents' (much wider) one
    assert _set(sp, [700, 0])[1] == 200
    # and the handle before it can't squeeze it either
    assert _set(sp, [1450])[1] == 200


def test_minimum_size_of_the_last_pane(app):
    sp, kids = _splitter()
    sp.set_minimum_size(kids[2], 300)
    assert _set(sp, [1400, 0])[2] == 300


def test_not_a_child(app):
    sp, kids = _splitter()
    with pytest.raises(KeyError):
        sp.set_minimum_size(Widgets.VBox(), 0)
