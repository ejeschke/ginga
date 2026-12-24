"""Tests that the cursor readout (AstroImage.info_xy) labels the coordinates
of each coordinate system that the WCS converts to as the WCSAxes grid and
the Compass do: the longitude in hours only for an equatorial system."""

import logging
import re

import numpy as np
import pytest
from astropy.io import fits

from ginga.AstroImage import AstroImage

logger = logging.getLogger('test_info_xy_labels')
logger.addHandler(logging.NullHandler())

HOURS = re.compile(r'^\d\d:\d\d:\d\d\.\d+$')
DEGREES = re.compile(r'^\+\d\d\d:\d\d:\d\d\.\d+$')


def make_image(ctype, crval):
    hdr = fits.Header()
    hdr.update(CTYPE1=ctype[0], CTYPE2=ctype[1], CRVAL1=crval[0],
               CRVAL2=crval[1], CRPIX1=100.5, CRPIX2=100.5, CDELT1=-0.001,
               CDELT2=0.001, CUNIT1='deg', CUNIT2='deg')
    if ctype[0].startswith('RA'):
        hdr['RADESYS'] = 'ICRS'
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200)), header=hdr))
    return image


IMAGES = {'icrs': (('RA---TAN', 'DEC--TAN'), (150.0, 20.0)),
          'galactic': (('GLON-TAN', 'GLAT-TAN'), (120.0, 10.0)),
          'ecliptic': (('ELON-TAN', 'ELAT-TAN'), (120.0, 10.0))}


@pytest.mark.parametrize('image_wcs', list(IMAGES))
@pytest.mark.parametrize('system, labels, lon_pat', [
    # (the WCS gives ICRS if no system is chosen)
    (None, ('\u03b1', '\u03b4'), HOURS),
    ('icrs', ('\u03b1', '\u03b4'), HOURS),
    ('fk5', ('\u03b1', '\u03b4'), HOURS),
    ('galactic', ('l', 'b'), DEGREES),
    ('supergalactic', ('l', 'b'), DEGREES),
    ('barycentricmeanecliptic', ('\u03bb', '\u03b2'), DEGREES),
    ('geocentrictrueecliptic', ('\u03bb', '\u03b2'), DEGREES)])
def test_labels(image_wcs, system, labels, lon_pat):
    """The labels and the format of the longitude follow the coordinate
    system shown, whatever that of the image."""
    image = make_image(*IMAGES[image_wcs])
    info = image.info_xy(100, 100, {'wcs_coords': system,
                                    'wcs_display': 'sexagesimal'})
    assert (info.ra_lbl, info.dec_lbl) == labels, \
        "the labels of %s coordinates" % (system)
    assert lon_pat.match(info.ra_txt), \
        "the longitude of %s coordinates: %r" % (system, info.ra_txt)


def test_values_match_labels():
    """With no system chosen, the values shown are ICRS ones, as labeled
    (an image in galactic coordinates included)."""
    image = make_image(*IMAGES['galactic'])
    unset = image.info_xy(100, 100, {'wcs_coords': None})
    icrs = image.info_xy(100, 100, {'wcs_coords': 'icrs'})
    assert (unset.ra_txt, unset.dec_txt) == (icrs.ra_txt, icrs.dec_txt), \
        "no system shows the ICRS coordinates"
