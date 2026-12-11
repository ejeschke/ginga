"""Tests of saving and inheriting the primary header of a FITS file."""

import logging

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.table.AstroTable import AstroTable
from ginga.util import loader

fits = pytest.importorskip('astropy.io.fits')
Table = pytest.importorskip('astropy.table').Table

logger = logging.getLogger('test_primary_header')


@pytest.fixture(scope='module')
def path(tmp_path_factory):
    pri = fits.PrimaryHDU()
    pri.header['TELESCOP'] = 'Subaru'
    pri.header['OBJECT'] = 'M31'
    img = fits.ImageHDU(np.zeros((4, 5), dtype=np.float32), name='SCI')
    img.header['OBJECT'] = 'mine'
    tab = fits.table_to_hdu(Table({'a': [1, 2], 'b': [3.0, 4.0]}))
    tab.header['EXTNAME'] = 'CAT'
    tab.header['OBJECT'] = 'mine'
    p = tmp_path_factory.mktemp('prihdr') / 'test.fits'
    fits.HDUList([pri, img, tab]).writeto(p)
    return str(p)


@pytest.mark.parametrize(('extname', 'klass'),
                         [('SCI', AstroImage), ('CAT', AstroTable)])
@pytest.mark.parametrize('inherit', [False, True])
def test_primary_header(path, extname, klass, inherit):
    obj = loader.load_data('{}[{}]'.format(path, extname), logger=logger,
                           save_primary_header=True,
                           inherit_primary_header=inherit)
    assert isinstance(obj, klass)
    assert obj.has_primary_header()

    hdr = obj.get_header()
    assert ('TELESCOP' in hdr) == inherit
    hdr = obj.get_header(include_primary_header=True)
    assert hdr['TELESCOP'] == 'Subaru'
    # the extension's own keywords take precedence
    assert hdr['OBJECT'] == 'mine'
    hdr = obj.get_header(include_primary_header=False)
    assert 'TELESCOP' not in hdr

    # the header of the extension itself is unchanged
    assert 'TELESCOP' not in obj['header']


@pytest.mark.parametrize('extname', ['SCI', 'CAT'])
def test_no_primary_header(path, extname):
    obj = loader.load_data('{}[{}]'.format(path, extname), logger=logger)
    assert not obj.has_primary_header()
    assert 'TELESCOP' not in obj.get_header(include_primary_header=True)
