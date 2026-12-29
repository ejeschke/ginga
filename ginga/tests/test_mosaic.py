"""Tests of ginga.util.mosaic.ImageMosaicer."""

import logging
from unittest import mock

import numpy as np
import pytest

from ginga import trcalc
from ginga.util import dp, mosaic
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


# --- placing tiles to a fraction of a pixel ---

@pytest.fixture(params=['opencv', 'numpy'])
def interpolator(request, monkeypatch):
    if request.param == 'numpy':
        monkeypatch.setattr(trcalc, 'have_opencv', False)
    elif not trcalc.have_opencv:
        pytest.skip("OpenCV is not installed")
    return request.param


def _sky_tile(x0, y0=0.0, wd=20, ht=16, func=None, dtype=np.float32,
              angle=0.0):
    """A tile whose first pixel is at (x0, y0) on a plane with pixels of the
    size of those of the mosaic.  Pixels have the value ``func(x, y)``."""
    from ginga.AstroImage import AstroImage

    t = np.radians(angle)
    header = dict(NAXIS=2, NAXIS1=wd, NAXIS2=ht, CTYPE1='RA---TAN',
                  CTYPE2='DEC--TAN', CRVAL1=RA, CRVAL2=DEC,
                  CD1_1=-SCALE * np.cos(t), CD1_2=SCALE * np.sin(t),
                  CD2_1=SCALE * np.sin(t), CD2_2=SCALE * np.cos(t),
                  CUNIT1='deg', CUNIT2='deg', EQUINOX=2000.0, RADESYS='ICRS')
    # position of the center of the plane (its (0, 0)) in the tile
    cx, cy = np.array([[np.cos(t), np.sin(t)],
                       [-np.sin(t), np.cos(t)]]) @ (-x0, -y0)
    header.update(CRPIX1=cx + 1, CRPIX2=cy + 1)
    yi, xi = np.mgrid[:ht, :wd]
    x = x0 + xi * np.cos(t) - yi * np.sin(t)
    y = y0 + xi * np.sin(t) + yi * np.cos(t)
    data = np.ones((ht, wd)) * func(x, y)
    if np.issubdtype(dtype, np.integer):
        data = np.rint(data)
    img = AstroImage(logger=logger)
    img.set_data(data.astype(dtype))
    img.update_keywords(header)
    return img


def _plane_coords(img):
    """The position on the plane of ``_sky_tile`` of a mosaic's pixels."""
    x, y = img.radectopix(RADEC0[0], RADEC0[1])
    yi, xi = np.indices(img._get_data().shape[:2])
    return xi - x, yi - y


RADEC0 = (RA, DEC)


def _covered(mosaicer):
    return mosaicer._covered / 255.0


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('name', list(_orientations()))
def test_subpixel_orientation(method, name, interpolator):
    """A star is in the right place, to a small fraction of a pixel."""
    from ginga.tests.test_orientation import make_cd

    blank = _star_tile(RADEC, **make_cd(0))
    blank.set_data(np.zeros((2, 2)))
    tiles = [blank, _star_tile(RADEC, **_orientations()[name])]
    _, img = _mosaic(tiles, mosaic_method=method, subpixel=True)
    data = img._get_data()
    x, y = _centroid(data[..., 0] * (data[..., 1] > 0))
    np.testing.assert_allclose((x, y), img.radectopix(*RADEC), rtol=0,
                               atol=0.02)


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('merge', [False, True])
@pytest.mark.parametrize('alpha_layer', [False, True])
@pytest.mark.parametrize('dtype', [np.float32, np.float64, np.int16,
                                   np.int32])
def test_subpixel_seam(method, merge, alpha_layer, dtype, interpolator):
    """There is no trace of the seam of tiles that touch between pixels."""
    def sky(x, y):
        return 1000 + 10 * x + 4 * y

    # (the first tile is the reference, so it is on whole pixels)
    tiles = [_sky_tile(0, func=sky, dtype=dtype),
             _sky_tile(20.0, func=sky, dtype=dtype),
             _sky_tile(-20.4, 0.3, func=sky, dtype=dtype),
             _sky_tile(-40.4, 0.3, func=sky, dtype=dtype)]
    mosaicer, img = _mosaic(tiles, mosaic_method=method, merge=merge,
                            alpha_layer=alpha_layer, subpixel=True)
    data = img._get_data()
    assert data.dtype == dtype
    assert data.ndim == (3 if alpha_layer else 2)
    if alpha_layer:
        data = data[..., 0]
    x, y = _plane_coords(img)
    cov = _covered(mosaicer)

    # the pixels of the seam between the last two tiles are whole again
    row = (np.abs(y - 8) < 0.1)
    inside = row & (x > -40.1) & (x < -20.9)
    assert np.count_nonzero(inside) == 20
    np.testing.assert_allclose(cov[inside], 1.0, atol=0.005)
    # (a slope is unchanged by interpolating it)
    np.testing.assert_allclose(data[inside], sky(x, y)[inside],
                               atol=0.3 if dtype(0.5) else 1.1)
    # the first two tiles are not interpolated
    inside = (x > -0.1) & (x < 39.1) & (y > -0.1) & (y < 15.1)
    if not merge:
        inside &= (cov == 1.0) & (x > 0.1)
        np.testing.assert_allclose(data[inside], sky(x, y)[inside],
                                   atol=0.01)


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('angle', [0.0, 20.0])
def test_subpixel_coverage(method, angle, interpolator):
    """Edge pixels are covered by the part of them that is on the tile, and
    have the value of the tile (not mixed with a fill value)."""
    tiles = [_sky_tile(0, wd=2, ht=2, func=lambda x, y: 100.0),
             _sky_tile(10.3, 5.6, func=lambda x, y: 100.0, angle=angle)]
    mosaicer, img = _mosaic(tiles, mosaic_method=method, subpixel=True)
    data = img._get_data()
    cov = _covered(mosaicer)
    # area of the two tiles
    assert abs(cov.sum() - (4 + 320)) < 1.5
    if angle == 0:
        assert sorted(np.unique(np.round(cov, 1))) == \
            [0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 1.0]
    np.testing.assert_allclose(data[..., 0][cov > 0], 100.0, rtol=1e-5)
    np.testing.assert_array_equal(data[..., 1] > 0, cov > 0)


@pytest.mark.parametrize('merge', [False, True])
def test_subpixel_overlap(merge):
    """The first tile stays on top, but only gets its part of the pixels at
    its edges; with merge the data is added."""
    tiles = [_sky_tile(0, func=lambda x, y: 100.0),
             _sky_tile(10.25, func=lambda x, y: 200.0)]
    _, img = _mosaic(tiles[::-1], merge=merge, subpixel=True)
    data = img._get_data()
    # (the other one is now the reference, on whole pixels)
    x, y = img.radectopix(*tiles[0].pixtoradec(0, 8))
    x, y = int(np.floor(x + 0.01)), int(round(y))
    row = data[y, x:x + 31, 0]
    assert abs(x + 0.75 - img.radectopix(*tiles[0].pixtoradec(0, 8))[0]) < 0.01
    np.testing.assert_allclose(row[:11], 100.0, rtol=1e-3)
    if merge:
        np.testing.assert_allclose(row[11:20], 300.0, rtol=1e-3)
        # the last pixel of the tile covers 0.75 of this one
        assert abs(row[20] - (200 + 0.75 * 100)) < 0.5
    else:
        np.testing.assert_allclose(row[11:21], 200.0, rtol=1e-3)
    np.testing.assert_allclose(row[21:], 200.0, rtol=1e-3)


@pytest.mark.parametrize('method', ['simple', 'warp'])
def test_subpixel_trim(method):
    def sky(x, y):
        return 1000 + 10 * x + 4 * y

    tiles = [_sky_tile(0, func=sky), _sky_tile(30.4, 0.7, func=sky)]
    mosaicer, img = _mosaic(tiles, mosaic_method=method, trim_px=3,
                            subpixel=True)
    x, y = _plane_coords(img)
    whole = _covered(mosaicer) == 1.0
    assert np.count_nonzero(whole) == 14 * 10 + 13 * 9
    np.testing.assert_allclose(img._get_data()[..., 0][whole],
                               sky(x, y)[whole], atol=0.05)


def test_subpixel_tile_alpha():
    """Transparent pixels of a tile are not used."""
    tile = _sky_tile(10.3, 5.6, func=lambda x, y: 100.0)
    data = trcalc.add_alpha(tile.get_data(), alpha=1.0)
    data[:, :10] = (-9999.0, 0.0)
    tile.set_data(data)
    tiles = [_sky_tile(0, wd=2, ht=2, func=lambda x, y: 100.0), tile]
    mosaicer, img = _mosaic(tiles, subpixel=True)
    cov = _covered(mosaicer)
    np.testing.assert_allclose(img._get_data()[..., 0][cov > 0], 100.0,
                               rtol=1e-5)
    assert 4 + 9 * 16 < cov.sum() < 4 + 10 * 16


def test_subpixel_keeps_reference_image():
    """The reference image isn't interpolated, wherever its reference
    pixel is."""
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 1, (16, 20))
    tile = _sky_tile(-3.3, 5.6, func=lambda x, y: noise)
    mosaicer, img = _mosaic([tile], subpixel=True)
    whole = _covered(mosaicer) > 0
    assert np.all(_covered(mosaicer)[whole] == 1.0)
    np.testing.assert_array_equal(img._get_data()[..., 0][whole],
                                  tile.get_data().ravel())


def test_subpixel_setting_is_for_new_mosaics():
    """Changing the setting doesn't affect the current mosaic."""
    tiles = [_sky_tile(i * 20.4, func=lambda x, y: 100.0) for i in range(3)]
    mosaicer, _ = _mosaic(tiles[:1], subpixel=False)
    mosaicer.get_settings().set(subpixel=True)
    mosaicer.mosaic(tiles[1:2])
    assert mosaicer._covered is None
    mosaicer.reset()
    mosaicer.mosaic(tiles[:1])
    assert mosaicer._covered.dtype == np.uint8
    mosaicer.get_settings().set(subpixel=False)
    mosaicer.mosaic(tiles[1:])
    assert 0 < np.count_nonzero(np.abs(_covered(mosaicer) - 0.6) < 0.01)


@pytest.mark.parametrize('dtype', [np.uint8, np.uint16, np.int16, np.float32,
                                   np.float64, '>i2', '>f4', '>f8'])
def test_interpolators_agree(dtype, monkeypatch):
    if not trcalc.have_opencv:
        pytest.skip("OpenCV is not installed")
    rng = np.random.default_rng(1)
    data = rng.integers(0, 250, (30, 40)).astype(dtype)
    in_x, in_y = rng.uniform(-3, 43, (2, 25, 35)).astype(np.float32)
    res = mosaic.interpolate(data, in_x, in_y)
    monkeypatch.setattr(trcalc, 'have_opencv', False)
    res2 = mosaic.interpolate(data, in_x, in_y)
    assert res.dtype == res2.dtype == np.dtype(dtype)
    # (some versions of OpenCV round the positions to 1/32 pixel)
    np.testing.assert_allclose(res.astype(float), res2.astype(float),
                               atol=250 / 32 + 1)


@pytest.mark.parametrize('shape', [(1, 1), (1, 9), (9, 1)])
def test_interpolate_thin(shape, interpolator):
    data = np.full(shape, 7.0, dtype=np.float32)
    in_y, in_x = np.mgrid[-1:shape[0] + 1, -1:shape[1] + 1] + 0.3
    res = mosaic.interpolate(data, in_x.astype(np.float32),
                             in_y.astype(np.float32))
    np.testing.assert_allclose(res, 7.0)


# --- the same, for a collage ---

def _collage(ref, tiles, **settings):
    from ginga.util.mosaic import CanvasMosaicer

    collager = CanvasMosaicer(logger)
    collager.get_settings().set(subpixel=True, **settings)
    collager.prepare_mosaic(ref)
    return [collager.transform_image(tile) for tile in tiles]


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('name', list(_orientations()))
@pytest.mark.parametrize('ref_keywordless', [False, True])
def test_collage_subpixel_orientation(method, name, ref_keywordless,
                                      interpolator):
    """A star is in the right place, to a small fraction of a pixel."""
    from ginga.tests.test_orientation import make_cd

    ref = _star_tile(RADEC, keywordless=ref_keywordless, **make_cd(0))
    tile = _star_tile(RADEC, **_orientations()[name])
    img, = _collage(ref, [tile], collage_method=method)
    data = img._get_data()
    if data.ndim == 3:
        data = data[..., 0] * (data[..., 1] > 0)
    xpos, ypos = img.get_list('xpos', 'ypos')
    assert (xpos, ypos) == (int(xpos), int(ypos))
    x, y = _centroid(data)
    np.testing.assert_allclose((x + xpos, y + ypos),
                               ref.radectopix(*RADEC), rtol=0, atol=0.02)


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('match_bg', [False, True])
@pytest.mark.parametrize('dtype', [np.uint16, np.int32, np.float32, '>f4'])
def test_collage_subpixel_values(method, match_bg, dtype, interpolator):
    """Tiles that touch between pixels leave no gap, and have the right
    values, also at their edges."""
    dtype = np.dtype(dtype)
    ref = _sky_tile(0, func=lambda x, y: 1000.0, dtype=dtype)
    # (flat, so that values at the edges are the same)
    tiles = [_sky_tile(30.4, 0.3, func=lambda x, y: 1000.0, dtype=dtype),
             _sky_tile(50.4, 0.3, func=lambda x, y: 1000.0, dtype=dtype)]
    imgs = _collage(ref, tiles, collage_method=method, match_bg=match_bg)
    for img in imgs:
        # all pixels are covered, so there is no need for an alpha layer
        assert img._get_data().shape == (17, 21)
        np.testing.assert_allclose(img._get_data(), 1000, rtol=1e-6)
        if not match_bg:
            assert img._get_data().dtype == dtype
    # they share a column of pixels
    assert imgs[0].get('xpos') + 20 == imgs[1].get('xpos')


@pytest.mark.parametrize('method', ['simple', 'warp'])
@pytest.mark.parametrize('dtype', [np.uint16, np.float32])
def test_collage_subpixel_alpha(method, dtype):
    """Pixels off a rotated tile are transparent, as are those that were in
    the tile itself."""
    ref = _sky_tile(0, func=lambda x, y: 0.0)
    tile = _sky_tile(10.3, 5.6, func=lambda x, y: 100.0, angle=20.0,
                     dtype=dtype)
    img, = _collage(ref, [tile], collage_method=method)
    data = img._get_data()
    _, maxv = trcalc.get_minmax_dtype(np.dtype(dtype))
    assert data.dtype == dtype
    assert img.get('ignore_alpha')
    assert set(np.unique(data[..., 1])) == {0, maxv}
    num = np.count_nonzero(data[..., 1])
    assert 320 < num < 320 + 2 * (20 + 16) + 4
    np.testing.assert_allclose(data[..., 0][data[..., 1] > 0], 100, rtol=1e-5)

    arr = trcalc.add_alpha(tile._get_data(), alpha=maxv)
    arr[:, :10] = (0, 0)
    tile.set_data(arr)
    img, = _collage(ref, [tile], collage_method=method)
    data = img._get_data()
    assert 9 * 16 - 20 < np.count_nonzero(data[..., 1]) < num / 2 + 10
    np.testing.assert_allclose(data[..., 0][data[..., 1] > 0], 100, rtol=1e-5)


def test_collage_subpixel_rgb():
    """Color images are interpolated in each band."""
    ref = _sky_tile(0, func=lambda x, y: 0.0)
    tile = _sky_tile(10.3, 5.6, func=lambda x, y: 1.0, dtype=np.uint8)
    rgb = np.dstack([tile._get_data() * k for k in (50, 100, 200)])
    tile.set_data(rgb)
    img, = _collage(ref, [tile])
    assert img._get_data().shape == (17, 21, 3)
    assert np.all(img._get_data() == (50, 100, 200))
