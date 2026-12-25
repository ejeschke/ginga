"""Test the command-line options of the reference viewer: that each of them is
documented in the "Command-line Reference" chapter of the documentation, and
that they override the settings of general.cfg when, and only when, they are
given.
"""
import json
import os
import re
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path

import pytest

# (starts the reference viewer: see conftest.py)
pytestmark = pytest.mark.slow

import ginga
from ginga import toolkit
from ginga.misc import Settings
from ginga.rv.main import ReferenceViewer

doc_page = (Path(ginga.__file__).parents[1] / 'doc' / 'manual' /
            'commandline.rst')


def _option_strings():
    """The option strings of the reference viewer's parser."""
    argprs = ArgumentParser()
    ReferenceViewer().add_default_options(argprs)
    # added by reference_viewer() after the default options
    argprs.add_argument('-V', '--version', action='version', version='')
    return {opt for action in argprs._actions for opt in action.option_strings}


@pytest.mark.skipif(not doc_page.exists(),
                    reason="the documentation is not installed")
def test_every_option_is_documented():
    documented = set()
    for line in doc_page.read_text(encoding='utf-8').splitlines():
        match = re.match(r'^\.\. option:: (.+)$', line)
        if match:
            for spec in match.group(1).split(','):
                documented.add(spec.split()[0])
    options = _option_strings()
    assert options - documented == set(), "options missing from the page"
    assert documented - options == set(), "documented options that don't exist"


@pytest.mark.parametrize('name', ['bogus', 'qt4', 'gtk2', 'tkinter', 'pgw'])
def test_unknown_toolkit_is_an_error(name):
    with pytest.raises(toolkit.ToolKitError):
        toolkit.use(name)


def test_settings_loaded_only_from_file(tmp_path):
    preffile = tmp_path / 'general.cfg'
    settings = Settings.SettingGroup(name='general', preffile=str(preffile))
    assert not settings.loaded

    # a missing file
    settings.load(onError='silent')
    assert not settings.loaded

    # a buffer is not the file
    settings.load(buf="numImages = 3\n")
    assert not settings.loaded
    assert settings.get('numImages') == 3

    preffile.write_text("numImages = 7\n")
    settings.load()
    assert settings.loaded
    assert settings.get('numImages') == 7


# NOTE: the reference viewer runs in a process of its own, because
# ginga.rv.Control uses ginga.gw.Widgets, which can be bound to only one
# toolkit in a process.  This script starts it, writes the settings in effect
# when the command-line files would be loaded, and quits.
script = '''
import json
import os
import sys

from ginga.rv import main

def process_args(self, args):
    shell = self.ginga_shell
    banner = []
    shell.banner = lambda *args, **kwargs: banner.append(True)
    orig_process_args(self, args)
    channel = shell.get_channel(shell.get_channel_names()[0])
    results = dict(channels=shell.get_channel_names(),
                   banner=len(banner) > 0,
                   bufsize=channel.datasrc.get_bufsize(),
                   max_bytes=channel.datasrc.get_max_bytes(),
                   separate_channels=self.settings.get('separate_channels'))
    with open(os.environ['CLITEST_OUT'], 'w') as f:
        json.dump(results, f)
    os._exit(0)

orig_process_args = main.ReferenceViewer.process_args
main.ReferenceViewer.process_args = process_args
sys.argv = ['ginga', '-t', 'qt', '--norestore'] + sys.argv[1:]
main._main()
'''


def _run_viewer(tmp_path, args):
    """Run the reference viewer with `args`; returns the settings in effect."""
    out = tmp_path / 'results.json'
    if out.exists():
        out.unlink()
    pythonpath = [str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath), CLITEST_OUT=str(out))
    cmd = [sys.executable, '-c', script,
           '--basedir={}'.format(tmp_path / 'home')] + args
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), res.stderr
    return json.loads(out.read_text())


def _have_qt():
    try:
        import qtpy                          # noqa: F401
    except Exception:
        # qtpy can be installed without a usable binding, which raises
        # ImportError rather than ModuleNotFoundError
        return False
    return True


@pytest.mark.skipif(not _have_qt(), reason="no usable qt binding")
def test_options_override_general_cfg(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'general.cfg').write_text(
        "channels = 'FromCfg'\n"
        "showBanner = True\n"
        "numImages = 7\n"
        "memoryLimitMB = 30\n"
        "separate_channels = True\n")

    # options that are not given leave the settings of general.cfg alone
    results = _run_viewer(tmp_path, [])
    assert results['channels'] == ['FromCfg']
    assert results['banner'] is True
    assert results['bufsize'] == 7
    assert results['max_bytes'] == 30 * 1024 * 1024
    assert results['separate_channels'] is True

    # options that are given override them
    results = _run_viewer(tmp_path, ['-c', 'FromCmdLine', '--nosplash',
                                     '--bufsize', '3', '--memlimit', '2.5'])
    assert results['channels'] == ['FromCmdLine']
    assert results['banner'] is False
    assert results['bufsize'] == 3
    assert results['max_bytes'] == int(2.5 * 1024 * 1024)
