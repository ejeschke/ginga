"""Tests of measuring the rotation and scale of images from their WCS."""

import logging

import numpy as np
import pytest
from numpy.testing import assert_allclose

from ginga import AstroImage
from ginga.util import wcs, wcsmod
from ginga.util.wcsmod import common

logger = logging.getLogger('test_orientation')
logger.addHandler(logging.NullHandler())

S = 1.0 / 3600      # deg/pixel


def get_class(modname):
    if not wcsmod.use(modname, raise_err=False):
        pytest.skip("WCS '{}' not available".format(modname))
    wcsmod.use('astropy')
    return wcsmod.get_wcs_class(modname).wrapper_class


def make_header(**kwds):
    hdr = dict(NAXIS=2, NAXIS1=200, NAXIS2=100,
               CTYPE1='RA---TAN', CTYPE2='DEC--TAN', CUNIT1='deg',
               CUNIT2='deg', CRVAL1=150.0, CRVAL2=20.0, CRPIX1=100.5,
               CRPIX2=50.5, RADESYS='ICRS')
    hdr.update(kwds)
    return hdr


def make_image(modname='astropy', **kwds):
    image = AstroImage.AstroImage(np.zeros((100, 200)), logger=logger,
                                  wcsclass=get_class(modname))
    image.update_keywords(make_header(**kwds))
    return image


def make_cd(rot_deg, scale_x=S, scale_y=S, parity=-1):
    """The keywords for an image with north `rot_deg` counterclockwise from
    the Y axis (if the pixels are square)."""
    t = np.radians(rot_deg)
    rot = [[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]
    cd = np.diag((parity, 1)) @ rot @ np.diag((scale_x, scale_y))
    return dict(CD1_1=cd[0, 0], CD1_2=cd[0, 1], CD2_1=cd[1, 0],
                CD2_2=cd[1, 1])


def make_keywordless(**kwds):
    """An image whose WCS does not come from its header."""
    from astropy.nddata import NDData
    from astropy.wcs.wcsapi import HighLevelWCSWrapper, SlicedLowLevelWCS

    src = make_image(**kwds)
    low = SlicedLowLevelWCS(src.wcs.wcs, (slice(None), slice(None)))
    image = AstroImage.AstroImage(logger=logger)
    image.load_nddata(NDData(src.get_data(), wcs=HighLevelWCSWrapper(low)))
    assert 'CRVAL1' not in image.get_header()
    return image


def check(image, rot_deg, cdelt1=-S, cdelt2=S, **kwds):
    (xrot, yrot), cdelts = wcs.get_xy_rotation_and_scale(image, **kwds)
    assert_allclose(common.wrap_angle(np.array((xrot, yrot)) - rot_deg + 90),
                    90, atol=1e-4)
    assert_allclose(cdelts, (cdelt1, cdelt2), rtol=1e-5)


_c, _s = np.cos(np.radians(30)), np.sin(np.radians(30))
_cases = {
    'crota': (dict(CDELT1=-S, CDELT2=S, CROTA2=30.0), 30),
    'pc': (dict(CDELT1=-S, CDELT2=S, PC1_1=_c, PC1_2=_s, PC2_1=-_s,
                PC2_2=_c), 30),
    'pc without cdelt': (dict(PC1_1=-_c * S, PC1_2=-_s * S, PC2_1=-_s * S,
                              PC2_2=_c * S), 30),
    'cd without zeros': (dict(CD1_2=S, CD2_1=S), -90),
    'lonpole': (dict(LONPOLE=150.0, CDELT1=-S, CDELT2=S), 30),
    'lat first': (dict(CTYPE1='DEC--TAN', CTYPE2='RA---TAN', CRVAL1=20.0,
                       CRVAL2=150.0, CD1_1=0.0, CD1_2=S, CD2_1=-S,
                       CD2_2=0.0), 0),
}


@pytest.mark.parametrize('modname', ['astropy', 'starlink'])
@pytest.mark.parametrize('rot', [0, 30, 90, 120, 180, -150])
@pytest.mark.parametrize('parity', [-1, 1])
@pytest.mark.parametrize('scale_y', [S, 2 * S])
def test_cd(modname, rot, parity, scale_y):
    kwds = make_cd(rot, scale_y=scale_y, parity=parity)
    image = make_image(modname, **kwds)
    check(image, rot, cdelt1=parity * S, cdelt2=scale_y)
    check(image.get_header(), rot, cdelt1=parity * S, cdelt2=scale_y)


@pytest.mark.parametrize('modname', ['astropy', 'starlink'])
@pytest.mark.parametrize('name', list(_cases))
def test_keywords(modname, name):
    kwds, rot = _cases[name]
    image = make_image(modname, **kwds)
    check(image, rot)
    check(make_header(**kwds), rot)
    assert_allclose(wcs.get_rotation_and_scale(image, skew_threshold=0.01),
                    (rot, -S, S), atol=1e-4)


def test_units():
    kwds = {key: val * 3600 for key, val in make_cd(30).items()}
    check(make_image(CUNIT1='arcsec', CUNIT2='arcsec', CRVAL1=150.0 * 3600,
                     CRVAL2=20.0 * 3600, **kwds), 30)


def test_not_from_keywords():
    check(make_keywordless(**make_cd(30)), 30)


def test_gwcs():
    from ginga.tests.test_asdf import make_gwcs
    pytest.importorskip('gwcs')
    from astropy.nddata import NDData

    gw = make_gwcs()
    image = AstroImage.AstroImage(logger=logger)
    image.load_nddata(NDData(np.zeros((100, 100)), wcs=gw))
    ort = wcs.get_orientation(image)
    # compare to the change of position over one pixel
    ra, dec = np.array([image.pixtoradec(*pt) for pt in
                        ((49, 49.5), (50, 49.5), (49.5, 49), (49.5, 50))]).T
    cos_dec = np.cos(np.radians(dec.mean()))
    expect = [[(ra[1] - ra[0]) * cos_dec, (ra[3] - ra[2]) * cos_dec],
              [dec[1] - dec[0], dec[3] - dec[2]]]
    assert_allclose(ort.matrix, expect, atol=1e-4 * ort.scale_x)


def test_position():
    """North depends on the position in the image near to the pole."""
    image = make_image(CRVAL2=89.9, **make_cd(0))
    (x0, y0), (x1, y1) = (99.5, 49.5), (0.0, 49.5)
    check(image, 0, x=x0, y=y0)
    ra0, _ = image.pixtoradec(x0, y0)
    ra1, _ = image.pixtoradec(x1, y1)
    _, yrot = wcs.get_xy_rotation_and_scale(image, x=x1, y=y1)[0]
    # (the meridians converge, nearly as they do on a plane)
    assert abs(ra1 - ra0) > 10
    assert_allclose(yrot, ra0 - ra1, atol=0.1)


def test_wrap_longitude():
    check(make_image(CRVAL1=0.0, **make_cd(30)), 30)


def test_cube():
    kwds = dict(NAXIS=3, NAXIS3=4, CTYPE3='WAVE', CUNIT3='m', CRVAL3=1e-6,
                CRPIX3=1.0, CD3_3=1e-9, **make_cd(30))
    image = AstroImage.AstroImage(logger=logger)
    image.load_data(np.zeros((4, 100, 200)))
    image.update_keywords(make_header(**kwds))
    check(image, 30)
    check(make_header(**kwds), 30)


def test_linear():
    """World coordinates that are not sky coordinates."""
    hdr = dict(NAXIS=2, NAXIS1=200, NAXIS2=100, CTYPE1='LINEAR',
               CTYPE2='LINEAR', CRPIX1=1.0, CRPIX2=1.0, CRVAL1=5.0,
               CRVAL2=80.0, CDELT1=3.0, CDELT2=2.0)
    check(hdr, 0, cdelt1=3.0, cdelt2=2.0)


def test_unusable():
    image = AstroImage.AstroImage(np.zeros((10, 10)), logger=logger)
    image.wcs.wcs = None
    with pytest.raises(common.WCSError):
        wcs.get_xy_rotation_and_scale(image)


@pytest.mark.parametrize('skew', [-1.0, 1.0])
def test_skew(skew):
    t = np.radians(skew)
    image = make_image(CD1_1=-S, CD1_2=-S * np.sin(t), CD2_1=0.0,
                       CD2_2=S * np.cos(t))
    assert_allclose(wcs.get_orientation(image).skew_deg, -skew, atol=1e-4)
    with pytest.raises(ValueError, match='Skew'):
        wcs.get_rotation_and_scale(image)
    rot, _, _ = wcs.get_rotation_and_scale(image, skew_threshold=1.1)
    assert_allclose(rot, skew, atol=1e-4)


@pytest.mark.parametrize('rot', [0, 30, 180, -100])
@pytest.mark.parametrize('cdbase', [[1, 1], [-1, 1], [1, -1]])
def test_simple_wcs(rot, cdbase):
    """The scales are those of the pixel axes."""
    hdr = make_header(**wcs.simple_wcs(99.5, 49.5, 150.0, 20.0, (S, 2 * S),
                                       rot, cdbase=cdbase))
    parity = cdbase[0] * cdbase[1]
    check(hdr, rot + (180 if cdbase[1] < 0 else 0), cdelt1=parity * S,
          cdelt2=2 * S)


@pytest.mark.parametrize('dec', [20.0, 89.99, 90.0])
@pytest.mark.parametrize('rot', [0, 30, 180])
@pytest.mark.parametrize('parity', [-1, 1])
def test_relative(dec, rot, parity):
    """The result is what maps the pixels of one image to the other."""
    ref = make_image(CRVAL2=dec, LONPOLE=180.0, **make_cd(10))
    image = make_image(CRVAL2=dec, LONPOLE=180.0,
                       **make_cd(10 + rot, scale_x=2 * S, scale_y=3 * S,
                                 parity=parity))
    ort = wcs.get_relative_orientation(image, ref)
    assert_allclose((ort.rscale_x, ort.rscale_y), (2, 3), rtol=1e-5)
    assert ort.flip_x == (parity > 0)

    # scale, flip and then rotate (clockwise) an offset in pixels
    off = np.array((5.0, 8.0))
    x, y = off * (ort.rscale_x, ort.rscale_y)
    if ort.flip_x:
        x = -x
    t = np.radians(-ort.rrot_deg)
    expect = (99.5 + x * np.cos(t) - y * np.sin(t),
              49.5 + x * np.sin(t) + y * np.cos(t))
    res = ref.radectopix(*image.pixtoradec(99.5 + off[0], 49.5 + off[1]))
    assert_allclose(res, expect, atol=1e-3)


def test_relative_far_apart():
    """Each is measured at its own center."""
    ort = wcs.get_relative_orientation(make_image(CRVAL1=330.0, CRVAL2=-20.0,
                                                  **make_cd(30)),
                                       make_image(**make_cd(0)))
    assert_allclose((ort.rscale_x, ort.rscale_y), (1, 1), rtol=1e-5)


@pytest.mark.parametrize('modname', ['astropy', 'starlink'])
def test_copy(modname):
    image = make_image(modname, **make_cd(30))
    other = image.wcs.copy()
    assert other.wcs is not image.wcs.wcs
    assert other.coordsys == image.wcs.coordsys
    assert_allclose(other.pixtoradec((3, 4)), image.pixtoradec(3, 4))


def test_copy_not_from_keywords():
    image = make_keywordless(**make_cd(30))
    other = image.wcs.copy()
    assert_allclose(other.pixtoradec((3, 4)), image.pixtoradec(3, 4))
