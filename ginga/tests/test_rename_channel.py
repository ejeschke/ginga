"""Test renaming a channel of the reference viewer (``Control.rename_channel``
and the "Rename Channel" dialog of the "Channel" menu): the channel keeps
its viewer, data, settings and open plugins, and its tab, the tabs of its
local plugins, its saved preferences and the plugins that list channels by
name take the new name.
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
# toolkit in a process.  This global plugin drives it and writes what is
# shown before and after the channel is renamed.
plugin = '''
import json
import os
import time
from datetime import datetime, timezone

import numpy as np
from qtpy import QtWidgets

from ginga import GingaPlugin
from ginga.AstroImage import AstroImage


class RenameTest(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        super().__init__(fv)
        self.results = {}

    def start(self):
        self.fv.gui_do_oneshot('renametest', self.fv.gui_call, self.run)

    def wait(self, secs=1.0):
        t_end = time.time() + secs
        while time.time() < t_end:
            self.fv.update_pending()
            time.sleep(0.02)

    def tab_title(self, tabname):
        """The title shown on the tab of `tabname`."""
        bnch = self.fv.ds.tab[tabname]
        nb = bnch.workspace.nb
        return nb.get_widget().tabText(nb.index_of(bnch.widget))

    def gpl(self, name):
        return self.fv.gpmon.get_plugin(name)

    def state(self, chname):
        fv = self.fv
        channel = fv.get_channel(chname)
        res = dict(names=list(fv.get_channel_names()),
                   tabnames=sorted(fv.ds.get_tabnames(None)),
                   tab_title=self.tab_title(channel.name),
                   title=fv.w.root.get_widget().windowTitle(),
                   images=sorted(channel.get_image_names()))
        prefs = fv.get_preferences()
        cat = 'channel_' + channel.name
        res['prefs_own'] = prefs.get_settings(cat) is channel.settings
        res['prefs_file'] = os.path.basename(channel.settings.preffile)
        res['prefs_files'] = sorted(n for n in os.listdir(
            prefs.get_base_folder()) if n.startswith('channel_'))

        # the local plugin open in the channel
        pick = channel.opmon.get_plugin('Pick')
        res['pick_chname'] = pick.chname
        res['pick_tab'] = pick_tab = [n for n in res['tabnames']
                                      if n.endswith(': Pick')]
        res['pick_tab_title'] = self.tab_title(pick_tab[0])
        bnch = channel.opmon.get_info('Pick')
        label = bnch.get('label', None)
        res['pick_label'] = None if label is None else label.get_text()

        ops = self.gpl('Operations')
        res['ops_channels'] = [ops.w.channel.get_alpha(i)
                               for i in range(len(res['names']))]
        contents = self.gpl('Contents')
        res['contents'] = {k: sorted(v.keys())
                           for k, v in contents.name_dict.items()}
        res['contents_chnames'] = list(contents.chnames)
        thumbs = self.gpl('Thumbs')
        res['thumb_keys'] = sorted(k[0] for k in thumbs.thumb_list)
        res['thumb_chnames'] = sorted(set(b.chname for b in
                                          thumbs.thumb_dict.values()))
        res['history'] = {k: sorted(v.keys())
                          for k, v in self.gpl('ChangeHistory')
                          .name_dict.items()}
        wcsmatch = self.gpl('WCSMatch')
        res['wcsmatch_chnames'] = list(wcsmatch.chnames)
        res['wcsmatch_ref'] = wcsmatch.w.ref_channel.get_alpha(
            wcsmatch.w.ref_channel.get_index())
        saveimage = self.gpl('SaveImage')
        res['saveimage_chname'] = saveimage.chname
        res['saveimage_chnames'] = list(saveimage.chnames)
        res['same_channel'] = channel is self.channel
        return res

    def rename_with_dialog(self, new_chname):
        """Rename the current channel with the "Rename Channel" dialog."""
        self.fv.gui_rename_channel()
        self.fv.update_pending()
        dialog = self.fv.ds._cur_dialogs[-1]
        entry = dialog.get_widget().findChildren(QtWidgets.QLineEdit)[0]
        entry.setText(new_chname)
        dialog.make_callback('activated', 1)
        self.wait(0.5)

    def run(self):
        fv = self.fv
        try:
            fv.add_channel('B')
            channel = fv.get_channel_on_demand('Image')
            self.channel = channel
            self.wait(0.3)
            for name in ('Contents', 'Thumbs', 'ChangeHistory', 'WCSMatch',
                         'SaveImage', 'Operations'):
                if not fv.gpmon.is_active(name):
                    fv.start_global_plugin(name)
            self.wait(0.3)
            fv.change_channel('Image')
            y, x = np.mgrid[0:50, 0:60]
            for name in ('img1', 'img2'):
                image = AstroImage(np.sin(x / 7.) * y, logger=self.logger)
                image.set(name=name)
                channel.add_image(image)
            # an entry in the change history
            fv.update_image_info(image, dict(
                time_modified=datetime.now(tz=timezone.utc),
                reason_modified='test'))

            # the color map, to restore after the rename
            channel.viewer.set_color_map('gray')
            fv.start_global_plugin('ColorMapPicker[G]')
            cmp = self.gpl('ColorMapPicker[G]')
            i = cmp.cm_names.index('heat')
            cmp.select_cb(cmp.c_view, None, cmp._cmxoff + 1,
                          i * (cmp._cmht + cmp._cmsep) + 1)

            fv.start_local_plugin('Image', 'Pick', None)
            self.gpl('WCSMatch').set_reference_channel('Image')
            saveimage = self.gpl('SaveImage')
            saveimage.select_channel_cb(
                None, saveimage.chnames.index('Image'))
            channel.settings.save()
            fv.change_channel('Image')
            self.wait(1.5)
            self.results['before'] = self.state('Image')

            self.rename_with_dialog('Science')
            self.wait(1.0)
            self.results['after'] = self.state('Science')

            # the thumbs, made again for the new name, load their images
            thumbs = self.gpl('Thumbs')
            bnch = [b for k, b in thumbs.thumb_dict.items()
                    if k[1] == 'img1'][0]
            res = dict(made='widget' in bnch)
            if 'widget' in bnch:
                bnch.widget.make_callback('pick-down', None, None, None)
                self.wait(0.5)
            res['image'] = channel.get_current_image().get('name')
            self.results['thumb_click'] = res

            # the color map that the channel had before the plugin changed
            # it is restored
            cmp.w_restore.get_widget().click()
            self.wait(0.2)
            self.results['cmap'] = channel.viewer.get_settings().get(
                'color_map')

            errors = {}
            for new_chname in ('B', 'b', '  '):
                try:
                    fv.rename_channel('Science', new_chname)
                    errors[new_chname] = None
                except ValueError as e:
                    errors[new_chname] = str(e)
            self.results['errors'] = errors

            # a change only in case
            fv.rename_channel('Science', 'SCIENCE')
            self.wait(0.3)
            self.results['case'] = dict(
                names=list(fv.get_channel_names()),
                same=fv.get_channel('science') is channel,
                tab_title=self.tab_title('SCIENCE'),
                prefs_files=sorted(n for n in os.listdir(
                    fv.get_preferences().get_base_folder())
                    if n.startswith('channel_')))

            fv.delete_channel('SCIENCE')
            self.wait(0.3)
            self.results['deleted'] = dict(
                names=list(fv.get_channel_names()),
                tabnames=sorted(fv.ds.get_tabnames(None)))
        except Exception:
            import traceback
            self.results['error'] = traceback.format_exc()
        with open(os.environ['RENAMETEST_OUT'], 'w') as f:
            json.dump(self.results, f)
        fv.quit()
'''


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp('renametest')
    # NOTE: ginga loads the global plugin "pkg.Name" from module Name of
    # package pkg
    pkg = tmp_path / 'renametest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'RenameTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    # the ginga under test, and the plugin
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               RENAMETEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=renametest.RenameTest", '
           '"--norestore", "--nosplash", "-g", "1200x900", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), "the viewer wrote no results: " + res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    return results


def test_setup(results):
    # (the state before the rename, which the other tests compare with)
    res = results['before']
    assert res['names'] == ['B', 'Image'] and res['tab_title'] == 'Image', \
        "the channel is named 'Image' before the rename: %s" % (res,)
    assert res['pick_tab'] == ['IMAGE: Pick'] and \
        res['contents']['Image'] == ['img1', 'img2'] and \
        res['thumb_keys'] == ['Image', 'Image'] and \
        res['history'] == {'Image': ['img2']} and \
        res['wcsmatch_ref'] == 'Image' and \
        res['saveimage_chname'] == 'Image', \
        "the plugins list the channel under its name: %s" % (res,)
    assert res['prefs_files'] == ['channel_Image.cfg'], \
        "the preferences of the channel are saved: %s" % (res,)


def test_channel_and_tab(results):
    res = results['after']
    assert res['same_channel'] and res['images'] == ['img1', 'img2'], \
        "the channel keeps its identity and its data: %s" % (res,)
    assert res['names'] == ['B', 'Science'], \
        "the channel has the new name: %s" % (res['names'],)
    assert 'Science' in res['tabnames'] and 'Image' not in res['tabnames'], \
        "its tab has the new name: %s" % (res['tabnames'],)
    assert res['tab_title'] == 'Science', \
        "and shows it: %r" % (res['tab_title'],)
    assert 'Science' in res['title'], \
        "the title of the window shows the new name of the current " \
        "channel: %r" % (res['title'],)


def test_preferences(results):
    res = results['after']
    assert res['prefs_own'] and res['prefs_file'] == 'channel_Science.cfg', \
        "the preferences of the channel take the new name: %s" % (res,)
    assert res['prefs_files'] == ['channel_Science.cfg'], \
        "and so does their saved file: %s" % (res['prefs_files'],)


def test_local_plugin(results):
    res = results['after']
    assert res['pick_chname'] == 'Science', \
        "a local plugin open in the channel has its new name: %s" % (
            res['pick_chname'],)
    assert res['pick_tab'] == ['SCIENCE: Pick'] and \
        res['pick_tab_title'] == 'SCIENCE: Pick', \
        "and so does its tab: %s %r" % (
            res['pick_tab'], res['pick_tab_title'])
    assert res['pick_label'] == ' SCIENCE:\n Pick ', \
        "and its label in the Operations tray: %r" % (res['pick_label'],)


def test_plugins(results):
    res = results['after']
    assert sorted(res['ops_channels']) == ['B', 'Science'], \
        "Operations lists the new name: %s" % (res['ops_channels'],)
    assert res['contents'] == {'B': [], 'Science': ['img1', 'img2']} and \
        sorted(res['contents_chnames']) == ['B', 'Science'], \
        "Contents lists the images under the new name: %s" % (
            res['contents'],)
    assert res['thumb_keys'] == ['Science', 'Science'] and \
        res['thumb_chnames'] == ['Science'], \
        "Thumbs has the thumbs under the new name: %s" % (res,)
    assert res['history'] == {'Science': ['img2']}, \
        "ChangeHistory lists the change under the new name: %s" % (
            res['history'],)
    assert 'Science' in res['wcsmatch_chnames'] and \
        res['wcsmatch_ref'] == 'Science', \
        "WCSMatch shows the reference channel by its new name: %s" % (res,)
    assert res['saveimage_chname'] == 'Science' and \
        'Science' in res['saveimage_chnames'], \
        "SaveImage shows the channel by its new name: %s" % (res,)


def test_thumb_click(results):
    res = results['thumb_click']
    assert res['made'] and res['image'] == 'img1', \
        "clicking a thumb of the renamed channel loads its image: %s" % (
            res,)


def test_colormappicker_restore(results):
    assert results['cmap'] == 'gray', \
        "ColorMapPicker restores the color map of the renamed channel: " \
        "%s" % (results['cmap'],)


def test_errors(results):
    errors = results['errors']
    for name in ('B', 'b'):
        assert errors[name] == "Channel name already in use: '%s'" % (
            name,), \
            "the name of another channel (in any case) can't be used: " \
            "%s" % (errors,)
    assert errors['  '] is not None, \
        "an empty name can't be used: %s" % (errors,)


def test_case_change_and_delete(results):
    res = results['case']
    assert res['names'] == ['B', 'SCIENCE'] and res['same'] and \
        res['tab_title'] == 'SCIENCE', \
        "a channel can be renamed with a change only in case: %s" % (res,)
    assert res['prefs_files'] == ['channel_SCIENCE.cfg'], \
        "and its preferences file too: %s" % (res['prefs_files'],)
    res = results['deleted']
    assert res['names'] == ['B'] and 'SCIENCE' not in res['tabnames'], \
        "a renamed channel can be deleted: %s" % (res,)
