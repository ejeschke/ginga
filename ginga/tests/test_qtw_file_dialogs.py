"""Tests of the qt file dialogs: the older helpers (FileSelection,
DirectorySelection and SaveDialog) are deprecated in favor of FileDialog,
but can still be used."""

import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# Import the backend directly: ginga.gw.Widgets binds a toolkit at
# import time, so what it offers depends on whether an earlier import
# already fixed the family.
from ginga.qtw import Widgets, QtHelp  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402


@pytest.fixture(scope='module')
def app():
    # NOTE: reuse whatever QApplication another test module created (see
    # test_qtw_combobox)
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


@pytest.mark.parametrize('name, args, mode', [
    ('FileSelection', (None,), "'file' or 'files'"),
    ('DirectorySelection', (None,), "'directory'"),
    ('SaveDialog', (), "'save'"),
])
def test_deprecated_helpers_warn(app, name, args, mode):
    cls = getattr(QtHelp, name)
    with pytest.warns(DeprecationWarning,
                      match=f"{name} is deprecated.*FileDialog.*{mode}"):
        obj = cls(*args)
    # but they still work
    assert obj is not None


def test_widgets_savedialog_is_the_deprecated_one(app):
    # (the Widgets module offers SaveDialog too)
    with pytest.warns(DeprecationWarning, match="SaveDialog is deprecated"):
        Widgets.SaveDialog(title='Save')


@pytest.mark.parametrize('mode', ['file', 'files', 'save', 'directory'])
def test_file_dialog_modes(app, tmp_path, mode):
    fs = Widgets.FileDialog(title='Choose')
    fs.set_mode(mode)
    fs.set_directory(str(tmp_path))
    chosen = []
    fs.add_callback('activated', lambda w, paths: chosen.append(paths))
    fs.widget.filesSelected.emit([str(tmp_path / 'a.txt')])
    assert chosen == [[str(tmp_path / 'a.txt')]]
    expected = {'file': QtGui.QFileDialog.ExistingFile,
                'files': QtGui.QFileDialog.ExistingFiles,
                'save': QtGui.QFileDialog.AnyFile,
                'directory': QtGui.QFileDialog.Directory}[mode]
    assert fs.widget.fileMode() == expected


def test_file_dialog_filters(app):
    fs = Widgets.FileDialog(title='Choose')
    fs.add_ext_filter('CSV', '.csv')
    # a single category: no combined filter
    assert fs.widget.nameFilters() == ['CSV (*.csv)', 'All files (*)']
    fs.add_ext_filter('Text', 'txt')
    fs.add_ext_filter('Text', 'md')
    assert fs.widget.nameFilters() == ['CSV, Text (*.csv *.txt *.md)',
                                       'CSV (*.csv)', 'Text (*.txt *.md)',
                                       'All files (*)']
    # starts with the combined one
    assert fs.widget.selectedNameFilter() == fs.widget.nameFilters()[0]
