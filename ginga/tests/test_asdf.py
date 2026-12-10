"""Test loading ASDF files."""
import logging

import numpy as np
import pytest
from numpy.testing import assert_allclose, assert_array_equal

asdf = pytest.importorskip('asdf', minversion='3')
pytest.importorskip('asdf_astropy')

from astropy.io import fits

from ginga.util import loader
from ginga.util.io import io_asdf

_logger = logging.getLogger("TestASDF")

DATA = np.arange(80 * 100, dtype=np.float32).reshape(80, 100)


def make_gwcs():
    gwcs = pytest.importorskip('gwcs')
    from astropy import units as u
    from astropy.coordinates import ICRS
    from astropy.modeling import models
    from gwcs import coordinate_frames as cf

    # a WCS that contains an array, which is stored separately in the file
    x = np.arange(100.0)
    table = models.Tabular1D(points=x, lookup_table=x + 0.1 * np.sin(x / 10))
    transform = (table & models.Identity(1) |
                 models.Shift(-49.0) & models.Shift(-39.0) |
                 models.Scale(-0.001) & models.Scale(0.001) |
                 models.Pix2Sky_TAN() |
                 models.RotateNative2Celestial(150.0, 2.0, 180.0))
    detector = cf.Frame2D(name='detector', unit=(u.pix, u.pix))
    sky = cf.CelestialFrame(reference_frame=ICRS(), name='world',
                            unit=(u.deg, u.deg))
    return gwcs.WCS([(detector, transform), (sky, None)])


def check(image, wcs):
    """Check an image, after the file it came from was closed."""
    assert_array_equal(image.get_data(), DATA)
    radec = wcs.pixel_to_world_values(20, 30)
    assert_allclose(image.pixtoradec(20, 30), radec)
    assert_allclose(image.radectopix(*radec), (20, 30), atol=1e-5)
    assert_allclose(image.wcs.pixtosystem((20, 30), system='icrs'), radec)


def test_have_asdf():
    assert io_asdf.have_asdf


@pytest.mark.parametrize('compression', [None, 'zlib', 'lz4'])
@pytest.mark.parametrize('layout', [
    lambda wcs: dict(data=DATA, meta=dict(wcs=wcs)),
    lambda wcs: dict(data=DATA, wcs=wcs),
    lambda wcs: dict(sci=DATA, wcs=wcs, meta={}),
    lambda wcs: dict(roman=dict(data=DATA, err=DATA, meta=dict(wcs=wcs)))],
    ids=['meta', 'top', 'sci', 'roman'])
def test_load_file(tmp_path, layout, compression):
    if compression == 'lz4':
        pytest.importorskip('lz4')
    path = str(tmp_path / 'test.asdf')
    wcs = make_gwcs()
    asdf.AsdfFile(layout(wcs)).write_to(path,
                                        all_array_compression=compression)
    image = loader.load_data(path, logger=_logger)
    check(image, wcs)
    assert image.wcs.coordsys == 'world'
    assert image.get('name') == 'test'


def test_load_open_file(tmp_path):
    path = str(tmp_path / 'test.asdf')
    wcs = make_gwcs()
    asdf.AsdfFile(dict(data=DATA, meta=dict(wcs=wcs))).write_to(path)
    with asdf.open(path) as asdf_f:
        image = io_asdf.load_asdf(asdf_f, logger=_logger)
    check(image, wcs)


def test_fits_wcs(tmp_path):
    from astropy.wcs import WCS
    wcs = WCS(fits.Header(dict(
        CTYPE1='GLON-TAN', CTYPE2='GLAT-TAN', CRVAL1=150.0, CRVAL2=2.0,
        CRPIX1=50.0, CRPIX2=40.0, CDELT1=-0.001, CDELT2=0.001,
        CUNIT1='deg', CUNIT2='deg')))
    path = str(tmp_path / 'test.asdf')
    asdf.AsdfFile(dict(data=DATA, wcs=wcs)).write_to(path)
    image = loader.load_data(path, logger=_logger)
    assert image.wcs.coordsys == 'galactic'
    assert_allclose(image.pixtoradec(20, 30),
                    wcs.pixel_to_world_values(20, 30))


def test_no_wcs(tmp_path):
    path = str(tmp_path / 'test.asdf')
    asdf.AsdfFile(dict(data=DATA)).write_to(path)
    image = loader.load_data(path, logger=_logger)
    assert_array_equal(image.get_data(), DATA)
    assert not image.wcs.has_valid_wcs()


def test_unusable_wcs(caplog):
    # what asdf gives for an object if it doesn't know how to make it
    with caplog.at_level(logging.WARNING, logger=_logger.name):
        image = io_asdf.load_asdf(
            asdf.AsdfFile(dict(data=DATA, wcs=dict(name='', steps=[]))),
            logger=_logger)
    assert "install 'gwcs'" in caplog.text
    assert_array_equal(image.get_data(), DATA)
    assert not image.wcs.has_valid_wcs()


def test_asdf_in_fits(tmp_path):
    # (e.g. from JWST)
    asdf_in_fits = pytest.importorskip('stdatamodels.asdf_in_fits')
    path = str(tmp_path / 'test.fits')
    wcs = make_gwcs()
    hdulist = fits.HDUList([fits.PrimaryHDU(),
                            fits.ImageHDU(DATA, name='SCI')])
    asdf_in_fits.write(path, dict(data=hdulist['SCI'].data,
                                  meta=dict(wcs=wcs)), hdulist=hdulist)
    image = loader.load_data(path + '[ASDF]', logger=_logger)
    check(image, wcs)
