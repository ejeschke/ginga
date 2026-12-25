"""Test the "Restore" button of the ColorMapPicker plugin, which sets the
color map of a channel back to the one it had when the plugin was started
(or, for the global plugin, before the plugin first changed it).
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

import ginga  # noqa: E402

# NOTE: the reference viewer runs in a process of its own, because
# ginga.rv.Control uses ginga.gw.Widgets, which can be bound to only one
# toolkit in a process.  This global plugin drives it and writes the color
# maps of the channels after each step.
plugin = '''
import json
import os

from ginga import GingaPlugin


class RestoreTest(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        super().__init__(fv)
        self.results = {}

    def start(self):
        self.fv.gui_do_oneshot('restoretest', self.fv.gui_call, self.run)

    def cmaps(self):
        return {name: self.fv.get_channel(name).fitsimage.get_settings().get(
            'color_map') for name in ('A', 'B', 'C')}

    def pick(self, pl, name):
        """Click on the bar of color map `name`."""
        i = pl.cm_names.index(name)
        pl.select_cb(pl.c_view, None, pl._cmxoff + 1,
                     i * (pl._cmht + pl._cmsep) + 1)
        self.fv.update_pending()

    def restore(self, pl):
        pl.w_restore.get_widget().click()
        self.fv.update_pending()

    def step(self, name):
        self.results[name] = self.cmaps()

    def run(self):
        try:
            for chname, cm in (('A', 'gray'), ('B', 'heat'), ('C', 'smooth')):
                channel = self.fv.add_channel(chname)
                channel.fitsimage.set_color_map(cm)
            self.fv.update_pending()

            # global
            self.fv.change_channel('A')
            self.fv.start_global_plugin('ColorMapPicker[G]')
            self.fv.update_pending()
            pl = self.fv.gpmon.get_plugin('ColorMapPicker[G]')
            self.pick(pl, 'rainbow')
            self.pick(pl, 'stairs8')
            self.fv.change_channel('B')
            self.pick(pl, 'rainbow')
            self.step('picked')
            self.fv.change_channel('A')
            self.restore(pl)
            self.step('restored A')
            self.fv.change_channel('B')
            self.restore(pl)
            self.step('restored B')
            self.fv.change_channel('C')
            self.restore(pl)
            self.step('restored C')

            # started again: the color maps then are restored
            self.fv.stop_global_plugin('ColorMapPicker[G]')
            self.fv.get_channel('A').fitsimage.set_color_map('stairs8')
            self.fv.change_channel('A')
            self.fv.start_global_plugin('ColorMapPicker[G]')
            self.fv.update_pending()
            self.pick(pl, 'rainbow')
            self.restore(pl)
            self.step('restarted')
            self.fv.stop_global_plugin('ColorMapPicker[G]')

            # local, in channel B (whichever channel is active)
            self.fv.get_channel('B').fitsimage.set_color_map('smooth')
            self.fv.start_local_plugin('B', 'ColorMapPicker', None)
            self.fv.update_pending()
            pl = self.fv.get_channel('B').opmon.get_plugin('ColorMapPicker')
            self.fv.change_channel('C')
            self.pick(pl, 'heat')
            self.step('local picked')
            self.restore(pl)
            self.step('local restored')
        except Exception:
            import traceback
            self.results['error'] = traceback.format_exc()
        with open(os.environ['RESTORETEST_OUT'], 'w') as f:
            json.dump(self.results, f)
        self.fv.quit()
'''


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp('restoretest')
    # NOTE: ginga loads the global plugin "pkg.Name" from module Name of
    # package pkg
    pkg = tmp_path / 'restoretest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'RestoreTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    # the ginga under test, and the plugin
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               RESTORETEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=restoretest.RestoreTest", '
           '"--norestore", "--nosplash", "-g", "1200x900", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), "the viewer wrote no results: " + res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    return results


def test_global_restore(results):
    assert results['picked'] == dict(A='stairs8', B='rainbow', C='smooth'), \
        "clicking a bar sets the color map of the active channel: %s" % (
            results['picked'],)
    assert results['restored A'] == dict(A='gray', B='rainbow', C='smooth'), \
        "Restore sets the active channel back to the color map it had " \
        "when the plugin was started: %s" % (results['restored A'],)
    assert results['restored B'] == dict(A='gray', B='heat', C='smooth'), \
        "and another channel back to the one it had before the plugin " \
        "first changed it: %s" % (results['restored B'],)
    assert results['restored C'] == dict(A='gray', B='heat', C='smooth'), \
        "Restore leaves a channel the plugin hasn't changed: %s" % (
            results['restored C'],)


def test_restore_after_restart(results):
    assert results['restarted']['A'] == 'stairs8', \
        "a plugin started again restores the color map in use then: %s" % (
            results['restarted'],)


def test_local_restore(results):
    assert results['local picked'] == dict(A='stairs8', B='heat', C='smooth'), \
        "the local plugin sets the color map of its own channel: %s" % (
            results['local picked'],)
    assert results['local restored']['B'] == 'smooth', \
        "and restores it: %s" % (results['local restored'],)
