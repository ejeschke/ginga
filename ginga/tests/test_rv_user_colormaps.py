"""Test that the reference viewer adds the user's color maps, from the
"colormaps" folder of its home folder, when it starts.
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
# toolkit in a process.  This global plugin writes what it finds.
plugin = '''
import json
import os

from ginga import GingaPlugin, cmap


class CmapTest(GingaPlugin.GlobalPlugin):

    def start(self):
        self.fv.gui_do_oneshot('cmaptest', self.fv.gui_call, self.run)

    def run(self):
        results = {}
        try:
            results['names'] = cmap.get_names()
            channel = self.fv.add_channel('A')
            channel.fitsimage.set_color_map('user_bands')
            self.fv.update_pending()
            results['channel_cmap'] = \\
                channel.fitsimage.get_rgbmap().get_cmap().name
            # the ColorMapPicker shows them
            self.fv.start_global_plugin('ColorMapPicker[G]')
            self.fv.update_pending()
            pl = self.fv.gpmon.get_plugin('ColorMapPicker[G]')
            results['picker'] = list(pl.cm_names)
        except Exception:
            import traceback
            results['error'] = traceback.format_exc()
        with open(os.environ['CMAPTEST_OUT'], 'w') as f:
            json.dump(results, f)
        self.fv.quit()
'''


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp('cmaptest')
    pkg = tmp_path / 'cmaptest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'CmapTest.py').write_text(plugin)
    home = tmp_path / 'home'
    cmap_dir = home / 'colormaps'
    cmap_dir.mkdir(parents=True)
    (cmap_dir / 'mine.yml').write_text(
        "- name: user_bands\n  colors: [red, green, blue]\n"
        "  interpolate: false\n"
        "- name: user_smooth\n  colors: [black, orange, white]\n")
    (cmap_dir / 'user_sao.sao').write_text(
        "PSEUDOCOLOR\nRED:\n(0,0)(1,1)\nGREEN:\n(0,0)(1,0)\nBLUE:\n"
        "(0,1)(1,0)\n")
    (cmap_dir / 'broken.yml').write_text("- name: user_broken\n")
    out = tmp_path / 'results.json'
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               CMAPTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=cmaptest.CmapTest", '
           '"--norestore", "--nosplash", "--stderr", "-g", "1200x900", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(home)]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), "the viewer wrote no results: " + res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    results['stderr'] = res.stderr
    return results


def test_user_colormaps_added(results):
    for name in ('user_bands', 'user_smooth', 'user_sao'):
        assert name in results['names'], \
            f"the user's color map {name!r} should be added at startup"
        assert name in results['picker'], \
            f"the ColorMapPicker should show the user's color map {name!r}"


def test_user_colormap_used_by_channel(results):
    assert results['channel_cmap'] == 'user_bands', \
        "a channel should be able to use a user's color map"


def test_broken_file_skipped(results):
    assert 'user_broken' not in results['names'], \
        "a color map file that isn't valid should be skipped"
    assert 'broken.yml' in results['stderr'], \
        "the error in a color map file should be logged"
