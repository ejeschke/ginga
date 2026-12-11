"""Test that the qt Application turns off Qt's harmless Wayland text input
warnings, unless QT_LOGGING_RULES turns them on."""

import os
import subprocess
import sys

import pytest

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("no usable qt binding", allow_module_level=True)

# (in a new process, as there can be only one QApplication in a process)
SCRIPT = """
from ginga.qtw import Widgets
from ginga.qtw.QtHelp import QtCore
app = Widgets.Application()
for name in ('qt.qpa.wayland.textinput', 'qt.qpa.wayland'):
    print(QtCore.QLoggingCategory(name).isWarningEnabled())
"""


def run(rules=None):
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    env.pop('QT_LOGGING_RULES', None)
    if rules is not None:
        env['QT_LOGGING_RULES'] = rules
    res = subprocess.run([sys.executable, '-c', SCRIPT], env=env,
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return res.stdout.split()


def test_wayland_textinput_warnings_off():
    assert run() == ['False', 'True']


def test_logging_rules_take_precedence():
    assert run('qt.qpa.wayland.textinput=true') == ['True', 'True']
