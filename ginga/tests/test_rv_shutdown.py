"""Test the shutdown of the reference viewer: quitting without confirmation
when it is turned off, and the desktop's 'all-closed' callback after the
last window has been closed.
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
# toolkit in a process.  This global plugin drives it, and writes what it
# saw to the file named by $SHUTDOWNTEST_OUT.
plugin = '''
import json
import os

from ginga import GingaPlugin


class ShutdownTest(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        super().__init__(fv)
        self.results = dict(all_closed=[])

    def start(self):
        self.fv.gui_do_oneshot('shutdowntest', self.fv.gui_call, self.run)

    def all_closed_cb(self, ds):
        self.results['all_closed'].append(len(ds.toplevels))
        self.write()

    def write(self):
        with open(os.environ['SHUTDOWNTEST_OUT'], 'w') as f:
            json.dump(self.results, f)

    def run(self):
        fv = self.fv
        try:
            fv.ds.add_callback('all-closed', self.all_closed_cb)
            self.results['toplevels'] = len(fv.ds.toplevels)

            # with confirmation turned off, close_cb() quits at once, with
            # no dialog (fv.quit() is replaced here, to look afterwards)
            quits = []
            fv.quit = lambda *args: quits.append(True)
            fv.settings.set(confirm_shutdown=False)
            fv.close_cb(fv)
            self.results['unconfirmed'] = dict(
                quits=len(quits), dialog=fv.w.get('quit_dialog') is not None)
            # (the desktop has not closed any window yet)
            self.results['before_quit'] = list(self.results['all_closed'])
            del fv.quit
        except Exception as e:
            self.results['error'] = repr(e)
        self.write()
        # the real thing
        fv.quit()
'''


def test_shutdown_without_confirmation_and_all_closed(tmp_path):
    pkg = tmp_path / 'shutdowntest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'ShutdownTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               SHUTDOWNTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=shutdowntest.ShutdownTest", '
           '"--norestore", "--nosplash", f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')

    assert results['unconfirmed'] == dict(quits=1, dialog=False), \
        "with confirm_shutdown off, close_cb() quits once and makes no " \
        "confirmation dialog: %s" % (results['unconfirmed'],)
    assert results['toplevels'] > 0, "the desktop has a window"
    assert results['before_quit'] == [], \
        "no 'all-closed' callback is made before the viewer quits"
    assert results['all_closed'] == [0], \
        "the desktop makes 'all-closed' once, when its last window has " \
        "been closed: %s" % (results['all_closed'],)
    assert res.returncode == 0, res.stderr
