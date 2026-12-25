"""Test that the garbage collector can free a gtk4 TabWidget.

Gtk switches the pages of a notebook while it frees it.  When the garbage
collector freed a TabWidget (e.g. in the GUI of a plugin that had been
closed), its signal handlers were called on the half-cleared TabWidget,
and the viewer crashed.  A crash would end the test process, so the test
runs in one of its own.  Skipped without gtk4 or a display.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import ginga

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

script = '''
import gc
import ginga.toolkit
ginga.toolkit.use('gtk4')
from ginga.gtk4w import Widgets
from ginga.misc import log

app = Widgets.Application(logger=log.get_logger('test', null=True))
for _ in range(3):
    tw = Widgets.TabWidget()
    for i in range(3):
        tw.add_widget(Widgets.Label('page %d' % i), title='t%d' % i)
    tw.set_index(1)
    # a reference cycle, as a plugin's GUI has, so that only the garbage
    # collector frees it
    tw.extdata.me = tw
    del tw
    gc.collect()
print('survived')
'''


def _have_gtk4():
    res = subprocess.run(
        [sys.executable, '-c',
         'import gi; gi.require_version("Gtk", "4.0"); '
         'from gi.repository import Gtk'], capture_output=True)
    return res.returncode == 0


@pytest.mark.skipif(not _have_gtk4(), reason="gtk4 is not available")
def test_tabwidget_freed_by_the_garbage_collector():
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(Path(ginga.__file__).parents[1])] +
        ([os.environ['PYTHONPATH']] if 'PYTHONPATH' in os.environ else [])))
    res = subprocess.run([sys.executable, '-c', script], env=env,
                         capture_output=True, encoding='utf-8', timeout=120)
    assert res.returncode == 0 and 'survived' in res.stdout, \
        "a TabWidget freed by the garbage collector doesn't crash " \
        "(exit %s): %s" % (res.returncode, res.stderr[-2000:])
