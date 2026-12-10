"""Test importing and exporting regions with the Drawing plugin (Qt)."""
import os
import subprocess
import sys

import pytest

pytest.importorskip('regions')
try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# NOTE: run in a process of its own, because the plugin uses
# ginga.gw.Widgets, which can be bound to only one toolkit in a process
script = '''
import logging
import os
import sys
from unittest import mock

from ginga import toolkit
toolkit.use('qt')
from ginga.gw import Widgets
from ginga.misc import Settings
from ginga.pilw.ImageViewPil import CanvasView
from ginga.rv.plugins.Drawing import Drawing

folder = sys.argv[1]
logger = logging.getLogger("TestDrawingPlugin")
app = Widgets.Application(logger=logger)
viewer = CanvasView(logger=logger)
viewer.configure(100, 100)
fv = mock.MagicMock()
fv.logger = logger
fv.get_draw_classes.return_value = viewer.get_canvas().get_draw_classes()
fv.get_preferences.return_value = Settings.Preferences(basefolder=folder,
                                                       logger=logger)
plugin = Drawing(fv, viewer)
container = Widgets.VBox()
plugin.build_gui(container)

# the buttons open the dialogs
for button, dialog in (('import_regions', 'read_fs'),
                       ('export_regions', 'write_fs')):
    with mock.patch.object(plugin.w[dialog], 'popup') as popup:
        plugin.w[button].get_widget().click()
        popup.assert_called_once()

# what they do once a file is chosen
path = os.path.join(folder, 'test.reg')
plugin.canvas.add(plugin.dc.Circle(42, 43, 10, color='red'))
plugin.w.reg_format.set_text('ds9')
plugin.w.write_fs.make_callback('activated', [path])

plugin.canvas.delete_all_objects()
plugin.w.read_fs.make_callback('activated', [path])
obj, = plugin.canvas.get_objects()
assert obj.kind == 'circle' and obj.color == 'red'
assert max(abs(obj.x - 42), abs(obj.y - 43), abs(obj.radius - 10)) < 0.001
print("finished")
'''


def test_regions_round_trip(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    res = subprocess.run([sys.executable, '-c', script, str(tmp_path)],
                         env=env, capture_output=True, text=True, timeout=120)
    assert "finished" in res.stdout, res.stderr
