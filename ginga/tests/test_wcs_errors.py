"""Tests of how errors from the WCS of an image are reported."""

import logging
from unittest import mock

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.misc import Bunch, Settings
from ginga.util import wcs
from ginga.util.wcsmod.common import WCSError

fits = pytest.importorskip('astropy.io.fits')

logger = logging.getLogger('test_wcs_errors')


def make_image(ctype='SIN'):
    """An image whose pixels beyond 90 degrees from the corner are off the
    sky (for a SIN projection)."""
    hdr = fits.Header(dict(NAXIS=2, NAXIS1=400, NAXIS2=400,
                           CTYPE1='RA---' + ctype, CTYPE2='DEC--' + ctype,
                           CRPIX1=1, CRPIX2=1, CRVAL1=10.0, CRVAL2=0.0,
                           CDELT1=-1.0, CDELT2=1.0))
    image = AstroImage(np.zeros((400, 400)), logger=logger)
    image.update_keywords(hdr)
    image.wcs.load_header(image.get_header())
    return image


def info_xy(image, x, y):
    return image.info_xy(x, y, Settings.SettingGroup())


def test_deg_to_hms():
    assert wcs.degToHms(15.0) == (1, 0, 0.0)
    # wrapped into [0, 360)
    assert wcs.degToHms(-15.0) == (23, 0, 0.0)
    assert wcs.degToHms(375.0) == (1, 0, 0.0)
    with pytest.raises(wcs.WCSError, match='not a finite number'):
        wcs.degToHms(np.nan)


def test_deg_to_dms():
    assert wcs.degToDms(-30.5) == (-1, 30, 30, 0.0)
    assert wcs.degToDms(200.0, isLatitude=False) == (1, 200, 0, 0.0)
    with pytest.raises(wcs.WCSError, match='between -90 and 90'):
        wcs.degToDms(91.0)
    with pytest.raises(wcs.WCSError, match='not a finite number'):
        wcs.degToDms(np.nan)


def test_info_xy(caplog):
    image = make_image()
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        info = info_xy(image, 10, 10)
    assert info.ra_txt not in ('', 'BAD WCS')
    assert 'wcs_error' not in info
    assert len(caplog.records) == 0


def test_off_sky(caplog):
    """A pixel with no position on the sky is not an error."""
    image = make_image()
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        info = info_xy(image, 300, 300)
    assert info.ra_txt == info.dec_txt == ''
    assert 'wcs_error' not in info
    assert len(caplog.records) == 0


def test_bad_wcs(caplog):
    """An error is recorded in the result, and only logged for debugging."""
    image = make_image()
    error = WCSError('it broke')
    with mock.patch.object(image.wcs, 'pixtosystem', side_effect=error):
        with caplog.at_level(logging.INFO, logger=logger.name):
            info = info_xy(image, 10, 10)
        assert info.ra_txt == info.dec_txt == 'BAD WCS'
        assert info.wcs_error is error
        assert error.__traceback__ is not None
        assert len(caplog.records) == 0

        with caplog.at_level(logging.DEBUG, logger=logger.name):
            info_xy(image, 10, 10)
        assert [r.levelno for r in caplog.records] == [logging.DEBUG]
        assert caplog.records[0].exc_info is not None


def test_wrapper_errors(caplog):
    """The WCS wrapper raises an error converting a position, and only
    logs it for debugging."""
    image = make_image()
    with mock.patch.object(image.wcs, '_pix_to_world',
                           side_effect=ValueError('no')):
        with caplog.at_level(logging.INFO, logger=logger.name):
            with pytest.raises(WCSError):
                image.wcs.pixtoradec((10, 10))
    assert len(caplog.records) == 0


def make_cursor(show_wcs_errors):
    from ginga.rv.plugins.Cursor import Cursor

    plugin = Cursor.__new__(Cursor)
    plugin.logger = mock.Mock()
    plugin.settings = Settings.SettingGroup()
    plugin.settings.set(show_wcs_errors=show_wcs_errors)
    plugin.gui_up = True
    plugin._last_wcs_error = None
    viewer = mock.Mock()
    viewer.get_dataobj.return_value = Bunch.Bunch(name='img1')
    plugin.readout = Bunch.Bunch(ext_viewer=viewer, maxx=0, maxy=0, maxv=0,
                                 set_text=mock.Mock())
    channel = Bunch.Bunch(name='Image', viewer=viewer)
    return plugin, channel


def bad_info(image, msg):
    with mock.patch.object(image.wcs, 'pixtosystem',
                           side_effect=WCSError(msg)):
        return info_xy(image, 10, 10)


@pytest.mark.parametrize('show_wcs_errors', [False, True])
def test_cursor(show_wcs_errors):
    plugin, channel = make_cursor(show_wcs_errors)
    image = make_image()
    for msg in ['first', 'first', 'second', 'second']:
        plugin.field_info_cb(None, channel, bad_info(image, msg))
    plugin.field_info_cb(None, channel, info_xy(image, 10, 10))
    assert 'BAD WCS' in plugin.readout.set_text.call_args_list[0][0][0]

    warnings = plugin.logger.warning.call_args_list
    if not show_wcs_errors:
        assert len(warnings) == 0
        return
    # each different error is logged once, with its traceback
    assert len(warnings) == 2
    for call, msg in zip(warnings, ['first', 'second']):
        text = call[0][0] % call[0][1:]
        assert msg in text and 'img1' in text
        exc_info = call[1]['exc_info']
        assert str(exc_info[1]) == msg and exc_info[2] is not None
