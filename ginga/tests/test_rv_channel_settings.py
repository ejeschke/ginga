"""Test that the reference viewer reads an older channel settings file (with
all the settings at the top), gives each part of the channel its own
section, and saves the file with the sections.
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
from ginga.misc import Settings  # noqa: E402

# NOTE: the reference viewer runs in a process of its own, because
# ginga.rv.Control uses ginga.gw.Widgets, which can be bound to only one
# toolkit in a process.  This global plugin writes what it finds.
plugin = '''
import json
import os

from ginga import GingaPlugin


class SettingsTest(GingaPlugin.GlobalPlugin):

    def start(self):
        self.fv.gui_do_oneshot('settingstest', self.fv.gui_call, self.run)

    def run(self):
        results = {}
        try:
            channel = self.fv.add_channel('Image')
            self.fv.update_pending()
            results['sections'] = channel.settings.section_names()
            results['color_map'] = \\
                channel.fitsimage.get_rgbmap().get_cmap().name
            results['image_color_map'] = \\
                channel.settings.get_section('ginga_image')['color_map']
            results['num_images'] = channel.channel_settings['numImages']
            results['bufsize'] = channel.datasrc.get_bufsize()
            results['switchnew'] = channel.channel_settings['switchnew']
            # (through the fallback, as before the sections)
            results['fallback_color_map'] = channel.settings['color_map']
            results['fallback_num_images'] = \\
                channel.fitsimage.get_settings()['numImages']

            # a plot viewer takes its settings from its own section (it
            # needs matplotlib)
            try:
                import matplotlib  # noqa: F401
                results['have_mpl'] = True
            except ImportError:
                results['have_mpl'] = False
            if results['have_mpl']:
                plot = channel.get_viewer('Ginga Plot')
                results['plot_bg'] = plot.get_settings()['plot_bg']

            # a new channel copies the settings of the "Image" channel
            b = self.fv.add_channel('B')
            results['b_color_map'] = \\
                b.settings.get_section('ginga_image')['color_map']
            results['b_num_images'] = b.channel_settings['numImages']

            # a channel with a file in the new format, among older ones
            c = self.fv.add_channel('C')
            results['c_color_map'] = \\
                c.fitsimage.get_rgbmap().get_cmap().name
            results['c_num_images'] = c.channel_settings['numImages']

            # Preferences saves the channel's file
            self.fv.start_local_plugin('Image', 'Preferences', None)
            self.fv.update_pending()
            pl = channel.opmon.get_plugin('Preferences')
            pl.w.num_images.set_text('5')
            pl.set_buffer_cb()
            pl.save_preferences()
        except Exception:
            import traceback
            results['error'] = traceback.format_exc()
        with open(os.environ['SETTINGSTEST_OUT'], 'w') as f:
            json.dump(results, f)
        self.fv.quit()
'''

old_file = """\
# an older file, with all the settings at the top
color_map = 'heat'
numImages = 3
switchnew = False
plot_bg = 'black'
unknown_key = [
 [True],
 [None]]
"""


new_file = """\
[channel]
numImages = 6

[ginga_image]
color_map = 'rainbow'
"""


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp('settingstest')
    pkg = tmp_path / 'settingstest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'SettingsTest.py').write_text(plugin)
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'channel_Image.cfg').write_text(old_file)
    (home / 'channel_C.cfg').write_text(new_file)
    out = tmp_path / 'results.json'
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               SETTINGSTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=settingstest.SettingsTest", '
           '"--norestore", "--nosplash", "--stderr", "-g", "1200x900", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(home)]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), "the viewer wrote no results: " + res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    results['saved'] = (home / 'channel_Image.cfg').read_text()
    return results


def test_old_file_read(results):
    assert results['color_map'] == 'heat', \
        "the image viewer should use the color map of the older file"
    assert results['image_color_map'] == 'heat', \
        "the color map should be in the image viewer's section"
    assert results['num_images'] == 3 and results['bufsize'] == 3, \
        "the channel should use the number of images of the older file"
    assert results['switchnew'] is False, \
        "the channel should use the 'switchnew' of the older file"
    if results['have_mpl']:
        assert results['plot_bg'] == 'black', \
            "the plot viewer should use the 'plot_bg' of the older file"


def test_sections_made(results):
    # (the plot viewer, which needs matplotlib, is made only with it)
    names = ['channel', 'ginga_image']
    if results['have_mpl']:
        names.append('ginga_plot')
    for name in names:
        assert name in results['sections'], \
            f"the channel's settings should have a {name!r} section"


def test_fallback(results):
    assert results['fallback_color_map'] == 'heat', \
        "a viewer setting should still be found in the channel's settings"
    assert results['fallback_num_images'] == 3, \
        "a channel setting should still be found in the viewer's settings"


def test_new_channel_copies_sections(results):
    assert results['b_color_map'] == 'heat', \
        "a new channel should copy the image viewer section of 'Image'"
    assert results['b_num_images'] == 3, \
        "a new channel should copy the channel section of 'Image'"


def test_saved_in_new_format(results):
    top, sections = Settings.parse_settings(results['saved'])
    assert sections['channel']['numImages'] == 5, \
        "the number of images set in Preferences should be saved in the " \
        "channel section"
    assert sections['channel']['switchnew'] is False, \
        "the channel's settings should be saved in its section"
    assert sections['ginga_image']['color_map'] == 'heat', \
        "the image viewer's settings should be saved in its section"
    expected_top = {'unknown_key': [[True], [None]]}
    if results['have_mpl']:
        assert sections['ginga_plot']['plot_bg'] == 'black', \
            "the plot viewer's settings should be saved in its section"
    else:
        # (no plot viewer was made to take it over)
        expected_top['plot_bg'] = 'black'
    assert top == expected_top, \
        "only the settings that no part of the channel uses should stay " \
        "at the top"


def test_mixed_old_and_new_files(results):
    assert results['c_color_map'] == 'rainbow' and \
        results['c_num_images'] == 6, \
        "a file in the new format should be read among files in the older " \
        "format"
