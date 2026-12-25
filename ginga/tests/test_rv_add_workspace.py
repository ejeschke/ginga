"""Test adding a workspace with the add_workspace() of the generic shell
(GenericControl.GenericShell) and of the reference viewer (Control).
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
# saw to the file named by $ADDWSTEST_OUT.
plugin = '''
import json
import os

from ginga import GingaPlugin
from ginga.rv.GenericControl import GenericShell


class AddWsTest(GingaPlugin.GlobalPlugin):

    def start(self):
        self.fv.gui_do_oneshot('addwstest', self.fv.gui_call, self.run)

    def describe(self, ws):
        ds = self.fv.ds
        main = ds.get_ws(self.fv.main_wsname)
        rec = ds.tab[ws.name]
        return dict(widget_is_ws=rec.widget is ws,
                    in_main=main.nb.index_of(ws) >= 0,
                    movable=ws.movable, detachable=ws.detachable)

    def run(self):
        results = {}
        try:
            # the generic shell's version, as an application built only on
            # GenericShell has it
            ws = GenericShell.add_workspace(self.fv, 'generic', 'tabs')
            results['generic'] = self.describe(ws)
            ws = self.fv.add_workspace('reference', 'tabs')
            results['reference'] = self.describe(ws)
        except Exception as e:
            results['error'] = repr(e)
        with open(os.environ['ADDWSTEST_OUT'], 'w') as f:
            json.dump(results, f)
        self.fv.quit()
'''


def test_add_workspace(tmp_path):
    pkg = tmp_path / 'addwstest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'AddWsTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               ADDWSTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=addwstest.AddWsTest", '
           '"--norestore", "--nosplash", f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    assert results['generic'] == dict(widget_is_ws=True, in_main=True,
                                      movable=False, detachable=False), \
        "the generic shell adds the workspace itself as a tab of the main " \
        "workspace: %s" % (results['generic'],)
    assert results['reference'] == dict(widget_is_ws=True, in_main=True,
                                        movable=True, detachable=True), \
        "the reference viewer adds it the same way, with tabs that can be " \
        "dragged: %s" % (results['reference'],)
