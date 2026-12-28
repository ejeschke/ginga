"""Tests of ginga.util.mosaic.ImageMosaicer."""

import logging
from unittest import mock

import numpy as np
import pytest

from ginga.util import dp
from ginga.util.mosaic import ImageMosaicer, fill_value

logger = logging.getLogger('test_mosaic')
logger.addHandler(logging.NullHandler())

RA, DEC = 150.0, 2.0
SCALE = 0.0005           # deg/pixel
TILE_FOV = 0.01          # deg (20 pixels)


def _tile(dec_off, value, dtype):
    """A tile, centered `dec_off` degrees north of (RA, DEC), all of whose
    pixels are `value`."""
    img = dp.create_blank_image(RA, DEC + dec_off, TILE_FOV, (SCALE, SCALE),
                                0.0, dtype=dtype, logger=logger, fill=value)
    img.set(name='tile_{}'.format(value))
    return img


def _mosaic(tiles, logger=logger, **kwds):
    mosaicer = ImageMosaicer(logger)
    mosaicer.get_settings().set(fov_deg=0.05, **kwds)
    return mosaicer, mosaicer.mosaic(tiles)


def _gap(data):
    """A pixel between the two tiles (along the middle column)."""
    ht, wd = data.shape[:2]
    return data[ht // 2, wd // 2]


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('dtype', [np.float32, np.int32])
def test_alpha_layer(method, dtype):
    # two tiles with a gap between them
    tiles = [_tile(-0.01, 5, dtype), _tile(0.01, 7, dtype)]
    _, img = _mosaic(tiles, mosaic_method=method, alpha_layer=True)
    data = img.get_data()
    assert data.ndim == 3 and data.shape[2] == 2
    assert data.dtype == dtype
    # the gap is transparent
    assert _gap(data)[1] == 0
    covered = data[..., 1] > 0
    assert set(np.unique(data[..., 0][covered])) == {5, 7}
    # both tiles are entirely there
    assert np.count_nonzero(data[..., 0][covered] == 5) == 400
    assert np.count_nonzero(data[..., 0][covered] == 7) == 400


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('dtype', [np.float32, np.float64, np.int16,
                                   np.int32])
def test_no_alpha_layer(method, dtype):
    tiles = [_tile(-0.01, 5, dtype), _tile(0.01, 7, dtype)]
    _, img = _mosaic(tiles, mosaic_method=method, alpha_layer=False)
    data = img.get_data()
    # the same dimensions as the tiles
    assert data.ndim == 2
    assert data.dtype == dtype
    fill = fill_value(dtype)
    if np.isnan(fill):
        assert np.isnan(_gap(data))
        empty = np.isnan(data)
    else:
        assert fill == 0
        assert _gap(data) == 0
        empty = data == 0
    assert np.count_nonzero(data == 5) == 400
    assert np.count_nonzero(data == 7) == 400
    assert np.count_nonzero(~empty) == 800


@pytest.mark.parametrize('alpha_layer', [True, False])
@pytest.mark.parametrize('merge', [True, False])
def test_overlap(alpha_layer, merge):
    # tiles overlapping by half: the first one placed stays on top, unless
    # merging (adding) the data
    tiles = [_tile(0.0, 5, np.float32), _tile(TILE_FOV / 2, 7, np.float32)]
    _, img = _mosaic(tiles, alpha_layer=alpha_layer, merge=merge)
    data = img.get_data()
    if alpha_layer:
        data = np.where(data[..., 1] > 0, data[..., 0], np.nan)
    assert np.count_nonzero(data == 5) == 400 - (0 if not merge else 200)
    assert np.count_nonzero(data == 7) == 200
    assert np.count_nonzero(data == 12) == (200 if merge else 0)
    assert np.count_nonzero(np.isfinite(data)) == 600


@pytest.mark.parametrize('alpha_layer', [True, False])
@pytest.mark.parametrize('dtype', [np.float32, np.int32])
def test_expand(alpha_layer, dtype):
    # a tile outside of the FOV expands the mosaic (filled as before)
    mosaicer, img = _mosaic([_tile(0.0, 5, dtype)], alpha_layer=alpha_layer)
    shape1 = img.get_data().shape
    img = mosaicer.mosaic([_tile(0.1, 7, dtype)])
    data = img.get_data()
    assert data.shape[0] > shape1[0]
    assert data.ndim == (3 if alpha_layer else 2)
    if alpha_layer:
        values = data[..., 0][data[..., 1] > 0]
    else:
        values = data[(data != 0) & ~np.isnan(data)]
    assert np.count_nonzero(values == 5) == 400
    assert np.count_nonzero(values == 7) == 400
    assert len(values) == 800


def test_reuse_image_changes_alpha():
    # a reused mosaic image is replaced when the alpha layer is turned off
    mosaicer, img = _mosaic([_tile(0.0, 5, np.float32)], reuse_image=True)
    assert img.get_data().ndim == 3
    mosaicer.get_settings().set(alpha_layer=False)
    img = mosaicer.prepare_mosaic(_tile(0.0, 5, np.float32))
    assert img.get_data().ndim == 2
    assert np.all(np.isnan(img.get_data()))


def test_plugin_mosaic_from_nongui_thread():
    # Plugins built on Mosaic (e.g. stginga's MosaicAuto) call mosaic()
    # from a non-GUI thread (with fv.nongui_do), as it once required; it
    # hands the call over to the GUI thread
    from ginga.rv.plugins.Mosaic import Mosaic

    class FakeShell:
        def __init__(self):
            self.calls = []

        def is_gui_thread(self):
            return False

        def gui_do(self, method, *args, **kwargs):
            self.calls.append((method, args, kwargs))

        def error_wrap(self, method, *args, **kwargs):
            return method(*args, **kwargs)

    plugin = Mosaic.__new__(Mosaic)
    plugin.fv = FakeShell()
    plugin.mosaic(['a.fits', 'b.fits'], new_mosaic=True)

    assert len(plugin.fv.calls) == 1
    method, args, kwargs = plugin.fv.calls[0]
    assert method == plugin.fv.error_wrap
    assert args == (plugin.mosaic, ['a.fits', 'b.fits'])
    assert kwargs == dict(new_mosaic=True, name=None, image_loader=None,
                          preprocess=None)


# ---- Orientation of the tiles ----

def _star_tile(radec, keywordless=False, **kwds):
    """A tile with a star at `radec`."""
    from ginga.tests.test_orientation import make_image, make_keywordless

    image = (make_keywordless if keywordless else make_image)(**kwds)
    x, y = image.radectopix(*radec)
    ht, wd = image.get_data().shape
    yi, xi = np.mgrid[:ht, :wd]
    image.set_data(1000.0 * np.exp(-((xi - x)**2 + (yi - y)**2) / 18.0))
    return image


def _orientations():
    from ginga.tests.test_orientation import S, make_cd
    return {
        'rotated': make_cd(30),
        '180': dict(CD1_1=S, CD1_2=0.0, CD2_1=0.0, CD2_2=-S),
        'mirrored': make_cd(0, parity=1),
        'mirrored and rotated': make_cd(30, parity=1),
        'crota': dict(CDELT1=-S, CDELT2=S, CROTA2=30.0),
        'lonpole': dict(LONPOLE=150.0, **make_cd(0)),
        'smaller pixels': make_cd(30, scale_x=S / 2, scale_y=S / 2),
        'not square': make_cd(30, scale_y=2 * S),
        'not from keywords': dict(keywordless=True, **make_cd(30)),
    }


def _centroid(data):
    data = np.nan_to_num(data.astype(float))
    yi, xi = np.indices(data.shape)
    return ((data * xi).sum() / data.sum(), (data * yi).sum() / data.sum())


RADEC = (150.005, 20.004)


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('name', list(_orientations()))
@pytest.mark.parametrize('as_ref', [False, True])
def test_orientation(method, name, as_ref):
    """A star is in the right place in the mosaic."""
    from ginga.tests.test_orientation import make_cd

    tiles = [_star_tile(RADEC, **_orientations()[name])]
    if not as_ref:
        # the reference image is a small one without a star
        blank = _star_tile(RADEC, **make_cd(0))
        blank.set_data(np.zeros((2, 2)))
        tiles.insert(0, blank)
    _, img = _mosaic(tiles, mosaic_method=method, alpha_layer=True)
    x, y = _centroid(img._get_data()[..., 0])
    # ('simple' places tiles to the nearest pixel)
    np.testing.assert_allclose((x, y), img.radectopix(*RADEC), rtol=0,
                               atol=0.1 if method == 'warp' else 0.8)


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('name', list(_orientations()))
@pytest.mark.parametrize('ref_keywordless', [False, True])
def test_collage_orientation(method, name, ref_keywordless):
    """A star is in the right place in the collage."""
    from ginga.tests.test_orientation import make_cd
    from ginga.util.mosaic import CanvasMosaicer

    ref = _star_tile(RADEC, keywordless=ref_keywordless, **make_cd(0))
    tiles = [_star_tile(RADEC, **_orientations()[name]) for i in range(4)]
    collager = CanvasMosaicer(logger)
    collager.get_settings().set(collage_method=method, num_threads=2)
    collager.prepare_mosaic(ref)
    for tile in tiles:
        img = collager.transform_image(tile)
        data = img._get_data()
        x, y = _centroid(data if data.ndim == 2 else data[..., 0])
        xpos, ypos = img.get_list('xpos', 'ypos')
        np.testing.assert_allclose((x + xpos, y + ypos),
                                   ref.radectopix(*RADEC), rtol=0, atol=0.6)


@pytest.mark.parametrize('method', ['simple', 'warp'])
def test_trim(method):
    from ginga.tests.test_orientation import make_cd

    tile = _star_tile(RADEC, **make_cd(0, parity=1))
    _, img = _mosaic([tile], mosaic_method=method, trim_px=5)
    np.testing.assert_allclose(_centroid(img._get_data()[..., 0]),
                               img.radectopix(*RADEC), rtol=0, atol=0.6)


def test_mosaic_inline():
    from ginga.tests.test_orientation import S, make_cd
    from ginga.util.mosaic import mosaic_inline

    base = dp.create_blank_image(150.0, 20.0, 0.02, (S, S), 0.0,
                                 cdbase=[-1, 1], logger=logger)
    base.minval = base.maxval = 0
    mosaic_inline(base, [_star_tile(RADEC, **make_cd(30))])
    np.testing.assert_allclose(_centroid(base._get_data()),
                               base.radectopix(*RADEC), rtol=0, atol=0.8)


@pytest.mark.parametrize('skew', [-0.02, 0.02])
def test_skew_limit(skew):
    """The 'simple' method warns about a skewed reference image."""
    from ginga.tests.test_orientation import S

    kwds = dict(CD1_1=-S, CD1_2=S * skew, CD2_1=0.0, CD2_2=S)
    logger = mock.Mock()
    _mosaic([_star_tile(RADEC, **kwds)], logger=logger)
    logger.warning.assert_called_once()
    assert 'skewed by 1.146 deg' in logger.warning.call_args[0][0]
    logger = mock.Mock()
    _mosaic([_star_tile(RADEC, **kwds)], skew_limit=1.2, logger=logger)
    logger.warning.assert_not_called()
    _, img = _mosaic([_star_tile(RADEC, **kwds)], mosaic_method='warp')
    np.testing.assert_allclose(_centroid(img._get_data()[..., 0]),
                               img.radectopix(*RADEC), rtol=0, atol=0.6)
