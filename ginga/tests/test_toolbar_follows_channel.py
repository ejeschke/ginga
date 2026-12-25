"""Test that the panels of the Info and Toolbar plugins, and the title of the
main window, follow the focused channel of the reference viewer when the
channels are replaced, e.g. when all channels are deleted and a new channel
is added to show a plot.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# (starts the reference viewer: see conftest.py)
pytestmark = pytest.mark.slow

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# (the test shows a plot, and the plot viewer needs matplotlib)
pytest.importorskip('matplotlib')

import ginga  # noqa: E402

# NOTE: the reference viewer runs in a process of its own, because
# ginga.rv.Control uses ginga.gw.Widgets, which can be bound to only one
# toolkit in a process.  This global plugin drives it and writes what is
# shown after each step.
plugin = '''
import json
import os

import numpy as np

from ginga import GingaPlugin
from ginga.AstroImage import AstroImage
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.plot.Plotable import Plotable


class FollowTest(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        super().__init__(fv)
        self.results = {}

    def start(self):
        self.fv.gui_do_oneshot('followtest', self.fv.gui_call, self.run)

    def shown_panel(self, plname):
        """Name of the panel shown by a Toolbar-type plugin, and the number
        of panels it holds."""
        pl = self.fv.gpmon.get_plugin(plname)
        idx = pl.w.nb.get_index()
        # (the panels are kept by (channel, opname))
        shown = ['{}_{}'.format(channel.name, opname)
                 for (channel, opname), vbox in pl.panels.items()
                 if vbox is not None and pl.w.nb.index_of(vbox) == idx]
        return (shown[0] if len(shown) > 0 else None), pl.w.nb.num_children()

    def record(self, step):
        self.fv.update_pending()
        res = dict(title=self.fv.w.root.get_widget().windowTitle())
        res['info'], res['info_count'] = self.shown_panel('Info')
        res['toolbar'], res['toolbar_count'] = self.shown_panel('Toolbar')
        channel = self.fv.get_channel_info()
        if channel is not None and channel.viewer.vname == 'Ginga Plot':
            p_obj = channel.opmon.get_plugin('Info_Ginga_Plot')
            (x_lo, x_hi), _ = channel.viewer.get_ranges()
            res['x_hi'] = (float(p_obj.w.x_hi.get_text()), float(x_hi))
        self.results[step] = res

    def add_image(self, chname):
        image = AstroImage(np.zeros((20, 30)), logger=self.logger)
        image.set(name=chname + '-image')
        self.fv.add_channel(chname).add_image(image)
        self.fv.change_channel(chname)

    def replace_with_plot(self, chname, size):
        for name in list(self.fv.get_channel_names()):
            self.fv.delete_channel(name)
        channel = self.fv.add_channel(chname)
        self.fv.change_channel(chname)
        plot = Plotable(logger=self.logger)
        x = np.linspace(0., size, 20)
        plot.get_canvas().add(get_canvas_types().Path(np.array((x, x)).T))
        plot.set(name=chname + '-plot', nothumb=True)
        channel.add_image(plot)

    def run(self):
        try:
            self.add_image('A')
            self.add_image('B')
            self.record('image B')
            self.replace_with_plot('P1', 100.)
            self.record('plot P1')
            self.replace_with_plot('P2', 200.)
            self.record('plot P2')
            self.replace_with_plot('P1', 300.)
            self.record('plot P1 again')
            self.fv.delete_channel('P1')
            self.record('no channel')
        except Exception as e:
            self.results['error'] = repr(e)
        with open(os.environ['FOLLOWTEST_OUT'], 'w') as f:
            json.dump(self.results, f)
        self.fv.quit()
'''


def test_panels_and_title_follow_new_channels(tmp_path):
    # NOTE: ginga loads the global plugin "pkg.Name" from module Name of
    # package pkg
    pkg = tmp_path / 'followtest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'FollowTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    # the ginga under test, and the plugin
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               FOLLOWTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=followtest.FollowTest", '
           '"--norestore", "--nosplash", f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')

    # an ordinary change of channel
    step = results['image B']
    assert step['title'] == 'Ginga: B'
    assert step['info'] == 'B_Info_Ginga_Image'
    assert step['toolbar'] == 'B_Toolbar_Ginga_Image'

    # all channels replaced by a new one, with a plot: the panels of the
    # new channel are shown, and those of the deleted channels are removed
    for step_name, chname, x_hi in [('plot P1', 'P1', 100.),
                                    ('plot P2', 'P2', 200.),
                                    ('plot P1 again', 'P1', 300.)]:
        step = results[step_name]
        assert step['title'] == 'Ginga: ' + chname, step_name
        assert step['info'] == chname + '_Info_Ginga_Plot', step_name
        assert step['toolbar'] == chname + '_Toolbar_Ginga_Plot', step_name
        assert step['info_count'] == 1, step_name
        assert step['toolbar_count'] == 1, step_name
        # the plot controls show the limits of the new plot, even for a
        # channel with the name of a deleted one
        panel_x_hi, viewer_x_hi = step['x_hi']
        assert viewer_x_hi == pytest.approx(x_hi), step_name
        assert panel_x_hi == pytest.approx(viewer_x_hi), step_name

    step = results['no channel']
    assert step['title'] == 'Ginga'
    assert step['info'] is None and step['info_count'] == 0
    assert step['toolbar'] is None and step['toolbar_count'] == 0


# drives a reference viewer in which a Toolbar-type plugin (Info) is not
# started (as configured in plugins.yml), while channels are added and
# changed, and then is started
plugin_stopped = '''
import json
import os

import numpy as np

from ginga import GingaPlugin
from ginga.AstroImage import AstroImage


class StoppedTest(GingaPlugin.GlobalPlugin):

    def start(self):
        self.fv.gui_do_oneshot('stoppedtest', self.fv.gui_call, self.run)

    def add_image(self, chname):
        image = AstroImage(np.zeros((20, 30)), logger=self.logger)
        image.set(name=chname + '-image')
        self.fv.add_channel(chname).add_image(image)
        self.fv.change_channel(chname)

    def run(self):
        results = {}
        try:
            for name in list(self.fv.get_channel_names()):
                self.fv.delete_channel(name)
            self.add_image('A')
            self.add_image('B')
            info = self.fv.gpmon.get_plugin('Info')
            results['stopped'] = dict(gui_up=getattr(info, 'gui_up', None),
                                      panels=len(info.panels))
            self.fv.start_global_plugin('Info')
            self.fv.update_pending()
            shown = [channel.name
                     for (channel, opname), vbox in info.panels.items()
                     if info.w.nb.index_of(vbox) == info.w.nb.get_index()]
            results['started'] = dict(gui_up=getattr(info, 'gui_up', None),
                                      shown=shown,
                                      panels=len(info.panels))
        except Exception as e:
            results['error'] = repr(e)
        with open(os.environ['STOPPEDTEST_OUT'], 'w') as f:
            json.dump(results, f)
        self.fv.quit()
'''


def test_unstarted_panel_plugin_ignores_channels_until_started(tmp_path):
    pkg = tmp_path / 'stoppedtest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'StoppedTest.py').write_text(plugin_stopped)
    out = tmp_path / 'results.json'
    # (as in the "twofer" example layout)
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'plugins.yml').write_text('- module: Info\n  start: false\n')
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               STOPPEDTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=stoppedtest.StoppedTest", '
           '"--norestore", "--nosplash", "--stderr", "--loglevel=40", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(home)]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    assert 'Error making callback' not in res.stderr, \
        "a Toolbar-type plugin that is not started must not fail on the channel " \
        "callbacks: %s" % (res.stderr,)
    assert results['stopped'] == dict(gui_up=False, panels=0), \
        "until it is started, it makes no panels: %s" % (results['stopped'],)
    started = results['started']
    assert started['gui_up'] is True and started['shown'] == ['B'], \
        "when it is started, it shows the panel of the current channel: " \
        "%s" % (started,)
