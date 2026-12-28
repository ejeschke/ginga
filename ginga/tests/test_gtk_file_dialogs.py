"""Tests for the file filters of FileDialog (gtk backends).

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable -- run it in each environment
to cover both.  Everything is skipped when gi or a display is missing.
"""

import importlib
import os
import sys

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

toolkit = None
for _name in ('gtk3', 'gtk4'):
    try:
        importlib.import_module(f'ginga.{_name}w.Widgets')
        toolkit = _name
        break
    except Exception:                                  # pragma: no cover
        continue
if toolkit is None:                                    # pragma: no cover
    pytest.skip("no gtk backend importable", allow_module_level=True)

# ginga.gw.Widgets binds to a toolkit when first imported, and stays bound:
# if another test module in this process got there first, these tests
# can't run here (run this file on its own)
_gw = sys.modules.get('ginga.gw.Widgets')
if _gw is not None and getattr(_gw, 'tkname', None) != toolkit:
    pytest.skip("ginga.gw.Widgets is already bound to another toolkit "
                "in this process", allow_module_level=True)

import ginga.toolkit  # noqa: E402
ginga.toolkit.use(toolkit)

from gi.repository import Gtk, Gio  # noqa: E402

from ginga.misc import log  # noqa: E402
from ginga.gw import Widgets  # noqa: E402


@pytest.fixture(scope='module')
def app():
    return Widgets.Application(logger=log.get_logger('test', null=True))


def _filters(fs):
    """The filters offered, and the one shown at first."""
    if toolkit == 'gtk3':
        return list(fs.chooser.list_filters()), fs.chooser.get_filter()
    filters = fs.dialog.get_filters()
    return ([] if filters is None else list(filters),
            fs.dialog.get_default_filter())


def _matches(filt, names):
    res = []
    for name in names:
        if toolkit == 'gtk3':
            info = Gtk.FileFilterInfo()
            info.contains = Gtk.FileFilterFlags.DISPLAY_NAME
            info.display_name = name
            matched = filt.filter(info)
        else:
            info = Gio.FileInfo()
            info.set_display_name(name)
            matched = filt.match(info)
        if matched:
            res.append(name)
    return res


def test_file_dialog_filters(app):
    names = ['a.csv', 'b.txt', 'c.md', 'd.fits']
    fs = Widgets.FileDialog(title='Choose')

    # a single category: no combined filter
    fs.add_ext_filter('CSV', '.csv')
    filters, first = _filters(fs)
    assert [_matches(f, names) for f in filters] == [['a.csv'], names]
    assert first == filters[0]

    # several: starts with all of them combined
    fs.add_ext_filter('Text', 'txt')
    fs.add_ext_filter('Text', 'md')
    filters, first = _filters(fs)
    assert [_matches(f, names) for f in filters] == [
        ['a.csv', 'b.txt', 'c.md'], ['a.csv'], ['b.txt', 'c.md'], names]
    assert first == filters[0]

    # the case doesn't matter, and an extension can have several parts
    fs.add_ext_filter('FITS', 'fits.gz')
    filters, first = _filters(fs)
    names = ['A.CSV', 'b.Txt', 'c.fits', 'd.FITS.gz', 'csv', 'e.csvx']
    assert _matches(first, names) == ['A.CSV', 'b.Txt', 'd.FITS.gz']
    assert _matches(filters[1], names) == ['A.CSV']

    fs.clear_filters()
    assert _filters(fs) == ([], None)
