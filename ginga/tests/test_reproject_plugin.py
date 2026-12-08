"""Tests of the reprojection done by the Reproject plugin."""

import logging

import numpy as np
import pytest

pytest.importorskip('reproject')

from astropy.wcs import WCS, Sip  # noqa: E402
from astropy.wcs.utils import proj_plane_pixel_scales  # noqa: E402

from ginga.AstroImage import AstroImage  # noqa: E402
from ginga.misc import Bunch  # noqa: E402
from ginga.rv.plugins import Reproject as rp  # noqa: E402

logger = logging.getLogger('test_reproject_plugin')
logger.addHandler(logging.NullHandler())


def _wcs(crval, rot_deg, scale, shape, sip=None,
         ctype=('RA---TAN', 'DEC--TAN')):
    ht, wd = shape
    w = WCS(naxis=2)
    w.wcs.ctype = list(ctype)
    w.wcs.crval = crval
    w.wcs.crpix = [wd / 2 + 0.5, ht / 2 + 0.5]
    t = np.radians(rot_deg)
    w.wcs.cd = scale * np.array([[-np.cos(t), np.sin(t)],
                                 [np.sin(t), np.cos(t)]])
    if sip is not None:
        # (a barrel distortion)
        a = np.zeros((4, 4))
        b = np.zeros((4, 4))
        a[3, 0] = a[1, 2] = b[0, 3] = b[2, 1] = sip
        w.sip = Sip(a, b, None, None, w.wcs.crpix)
        w.wcs.ctype = ['RA---TAN-SIP', 'DEC--TAN-SIP']
    w.pixel_shape = (wd, ht)
    return w


def _image(w, shape):
    hdr = w.to_header(relax=True)
    hdr['NAXIS'] = 2
    hdr['NAXIS1'] = shape[1]
    hdr['NAXIS2'] = shape[0]
    img = AstroImage(np.ones(shape, dtype=np.float32), logger=logger)
    img.update_keywords(dict(hdr.items()))
    img.set(name='img')
    return img


class _Combo:
    def __init__(self, text):
        self.text = text

    def get_text(self):
        return self.text


def _plugin(proj_type, param, ref=None):
    plugin = rp.Reproject.__new__(rp.Reproject)
    plugin.logger = logger
    plugin.count = 1
    plugin.img_out = ref
    plugin._proj_type = proj_type
    plugin._grid = 'image'
    plugin.w = Bunch.Bunch(order=_Combo(param))
    return plugin


def _all_there(image, out, margin=2):
    """Every pixel of `out` whose center is inside `image` (more than
    `margin` pixels from its edges, where the methods differ) has data."""
    ht, wd = out.get_data().shape
    y, x = np.mgrid[0:ht, 0:wd]
    w_in = image.wcs.wcs
    # (through sky coordinates, which may be in different frames)
    ix, iy = w_in.world_to_pixel(
        out.wcs.wcs.pixel_to_world(x.ravel(), y.ravel()))
    ht_in, wd_in = image.get_data().shape
    inside = ((ix > margin - 0.5) & (ix < wd_in - 0.5 - margin) &
              (iy > margin - 0.5) & (iy < ht_in - 0.5 - margin))
    assert inside.sum() > 0.8 * (wd_in - 2 * margin) * (ht_in - 2 * margin)
    np.testing.assert_allclose(out.get_data().ravel()[inside], 1.0,
                               rtol=1e-5)


def _center_maps_back(image, out):
    """The center of `image` is at the same sky position in `out`."""
    ht, wd = image.get_data().shape
    sky = image.wcs.wcs.pixel_to_world(wd / 2, ht / 2)
    x, y = out.wcs.wcs.world_to_pixel(sky)
    data = out.get_data()
    assert data[int(round(float(y))), int(round(float(x)))] == \
        pytest.approx(1.0)


def test_fit_output_wcs():
    # an image far from the reference point of the output WCS and rotated
    shape = (100, 200)
    w_in = _wcs([150.03, 2.01], 30.0, 1e-4, shape)
    w_out = _wcs([150.0, 2.0], 0.0, 1e-4, (10, 10))
    crpix = w_out.wcs.crpix.copy()
    w_fit, (ht, wd) = rp.fit_output_wcs(w_in, shape, w_out)
    # (a copy)
    np.testing.assert_array_equal(w_out.wcs.crpix, crpix)
    # the bounding box of the rotated image
    t = np.radians(30.0)
    assert wd == pytest.approx(200 * np.cos(t) + 100 * np.sin(t), abs=1.5)
    assert ht == pytest.approx(200 * np.sin(t) + 100 * np.cos(t), abs=1.5)
    # the corners of the image are inside the output grid, near its edges
    x, y = rp._edge_points(shape)
    ox, oy = w_fit.world_to_pixel_values(*w_in.pixel_to_world_values(x, y))
    assert ox.min() >= -0.5 - 1e-6 and ox.max() <= wd - 0.5 + 1e-6
    assert oy.min() >= -0.5 - 1e-6 and oy.max() <= ht - 0.5 + 1e-6
    assert ox.min() < 0.5 and ox.max() > wd - 1.5
    assert oy.min() < 0.5 and oy.max() > ht - 1.5


def test_fit_output_wcs_too_large():
    shape = (100, 100)
    w_in = _wcs([150.0, 2.0], 0.0, 1e-4, shape)
    # 10x finer pixels: 100x the pixels
    w_out = _wcs([150.0, 2.0], 0.0, 1e-5, shape)
    with pytest.raises(ValueError, match="too large"):
        rp.fit_output_wcs(w_in, shape, w_out)


def test_scaled_wcs():
    w_ref = _wcs([150.0, 2.0], 20.0, 1e-4, (300, 300), sip=1e-7)
    w_in = _wcs([150.03, 2.01], 30.0, 2.5e-4, (100, 100))
    w = rp.scaled_wcs(w_ref, w_in)
    np.testing.assert_allclose(proj_plane_pixel_scales(w), [2.5e-4, 2.5e-4])
    # (the orientation and reference point of the reference)
    np.testing.assert_allclose(w.pixel_scale_matrix / 2.5,
                               w_ref.pixel_scale_matrix)
    np.testing.assert_array_equal(w.wcs.crval, w_ref.wcs.crval)
    assert w.sip is None
    # (the reference is unchanged)
    assert w_ref.sip is not None
    np.testing.assert_allclose(proj_plane_pixel_scales(w_ref), [1e-4, 1e-4])


@pytest.mark.parametrize('proj_type,param', [('interp', 'bilinear'),
                                             ('interp', 'nearest-neighbor'),
                                             ('adaptive', 'gaussian'),
                                             ('exact', 'n/a')])
def test_reproject_not_clipped(proj_type, param):
    # an image away from the reference point of the saved WCS, rotated
    # and at another scale, is reprojected whole
    shape = (100, 200)
    img = _image(_wcs([150.03, 2.01], 30.0, 2e-4, shape), shape)
    ref = _image(_wcs([150.0, 2.0], 0.0, 1e-4, (300, 300)), (300, 300))
    ref_hdr = dict(ref.get_header().items())

    out = _plugin(proj_type, param, ref=ref).reproject(img, cache_dir=None)
    _all_there(img, out)
    _center_maps_back(img, out)
    # the saved image is unchanged
    assert dict(ref.get_header().items()) == ref_hdr


def test_undistort_not_clipped():
    # a barrel distortion moves the corners out by about 8 pixels
    shape = (200, 200)
    img = _image(_wcs([150.0, 2.0], 0.0, 2e-4, shape, sip=4e-6), shape)
    out = _plugin('interp', 'bilinear').reproject(img, undistort=True,
                                                  cache_dir=None)
    data = out.get_data()
    assert data.shape[0] > shape[0] + 10 and data.shape[1] > shape[1] + 10
    _all_there(img, out)
    assert out.wcs.wcs.sip is None
    _center_maps_back(img, out)


@pytest.mark.parametrize('proj_type,param', [('interp', 'bilinear'),
                                             ('adaptive', 'gaussian'),
                                             ('exact', 'n/a')])
def test_strips_same_as_whole(proj_type, param):
    # reprojecting in strips (for the progress) gives the same result
    shape = (300, 150)
    w_in = _wcs([150.0, 2.0], 30.0, 1e-4, shape)
    data = np.random.default_rng(1).random(shape)
    w_out, shape_out = rp.fit_output_wcs(w_in, shape,
                                         _wcs([150.0, 2.0], 0.0, 1.3e-4,
                                              (10, 10)))
    ch = rp._choose[proj_type]
    kwargs = {} if ch['param'] is None else {ch['param']: param}
    whole, fp_whole = ch['method']((data, w_in), w_out, shape_out=shape_out,
                                   **kwargs)
    fractions = []
    strips, fp = rp.reproject_in_strips(ch['method'], (data, w_in), w_out,
                                        shape_out, min_rows=16,
                                        progress_cb=fractions.append,
                                        **kwargs)
    np.testing.assert_array_equal(strips, whole)
    np.testing.assert_array_equal(fp, fp_whole)
    # the progress goes up to 1 in several steps
    assert len(fractions) > 5
    assert np.all(np.diff(fractions) > 0) and fractions[-1] == 1.0


def test_strips_stopped():
    import threading
    shape = (300, 150)
    w_in = _wcs([150.0, 2.0], 0.0, 1e-4, shape)
    ev_intr = threading.Event()
    fractions = []

    def progress(fraction):
        fractions.append(fraction)
        if len(fractions) == 2:
            # (the user clicks Stop)
            ev_intr.set()

    with pytest.raises(rp.ReprojectInterrupted):
        rp.reproject_in_strips(rp._choose['interp']['method'],
                               (np.ones(shape), w_in), w_in, shape,
                               min_rows=16, progress_cb=progress,
                               ev_intr=ev_intr)
    # it stopped after the strip being done
    assert len(fractions) == 2


def test_plugin_reports_progress():
    shape = (200, 200)
    img = _image(_wcs([150.0, 2.0], 0.0, 2e-4, shape, sip=4e-6), shape)
    fractions = []
    out = _plugin('interp', 'bilinear').reproject(
        img, undistort=True, cache_dir=None, order='nearest-neighbor',
        progress_cb=fractions.append)
    assert fractions[-1] == 1.0 and len(fractions) > 1
    _all_there(img, out)


@pytest.mark.parametrize('to_galactic', [True, False])
def test_reproject_other_frame(to_galactic):
    # an equatorial image reprojected to a galactic WCS, and the reverse
    # (e.g. the 2MASS and MSX images of the Galactic Center)
    gal = ('GLON-CAR', 'GLAT-CAR')
    shape = (120, 160)
    if to_galactic:
        # (the Galactic Center, in RA/Dec)
        img = _image(_wcs([266.4, -28.93], 0.0, 1.5e-3, shape), shape)
        ref = _image(_wcs([0.0, 0.0], 0.0, 6.7e-3, (149, 149), ctype=gal),
                     (149, 149))
    else:
        img = _image(_wcs([0.0, 0.0], 0.0, 6.7e-3, shape, ctype=gal), shape)
        ref = _image(_wcs([266.4, -28.93], 0.0, 1.5e-3, (300, 300)),
                     (300, 300))
    out = _plugin('interp', 'bilinear', ref=ref).reproject(img,
                                                           cache_dir=None)
    assert out.get_header()['CTYPE1'] == ref.get_header()['CTYPE1']
    _all_there(img, out)
    _center_maps_back(img, out)


@pytest.mark.parametrize('ref_sip', [None, 1e-7])
def test_reproject_same_grid(ref_sip):
    # "Saved grid": the result is on the pixel grid of the saved image
    # (its shape and WCS, including any SIP distortion), at its scale
    shape = (100, 200)
    img = _image(_wcs([150.01, 2.005], 30.0, 2e-4, shape), shape)
    ref_shape = (300, 260)
    ref = _image(_wcs([150.0, 2.0], 0.0, 1e-4, ref_shape, sip=ref_sip),
                 ref_shape)
    out = _plugin('interp', 'bilinear', ref=ref).reproject(
        img, cache_dir=None, grid='saved')
    assert out.get_data().shape == ref_shape
    w_out, w_ref = out.wcs.wcs, ref.wcs.wcs
    np.testing.assert_allclose(w_out.wcs.crpix, w_ref.wcs.crpix)
    np.testing.assert_allclose(w_out.pixel_scale_matrix,
                               w_ref.pixel_scale_matrix)
    assert (w_out.sip is None) == (ref_sip is None)
    # the same sky position at every pixel as the saved image
    y, x = np.mgrid[0:ref_shape[0]:10, 0:ref_shape[1]:10]
    np.testing.assert_allclose(
        w_out.pixel_to_world_values(x.ravel(), y.ravel()),
        w_ref.pixel_to_world_values(x.ravel(), y.ravel()), atol=1e-10)
    # (at 2x the image's resolution: about 4x its pixels, part cut off)
    _all_there(img, out)
    _center_maps_back(img, out)


def test_reproject_same_grid_no_overlap():
    shape = (100, 100)
    img = _image(_wcs([151.0, 2.0], 0.0, 2e-4, shape), shape)
    ref = _image(_wcs([150.0, 2.0], 0.0, 1e-4, shape), shape)
    with pytest.raises(ValueError, match="does not overlap"):
        _plugin('interp', 'bilinear', ref=ref).reproject(
            img, cache_dir=None, grid='saved')


def test_strips_with_sip_output():
    # strips of an output WCS with SIP distortion (e.g. the saved image's
    # grid) give the same result as one call
    shape = (200, 200)
    w_in = _wcs([150.0, 2.0], 20.0, 1.5e-4, (150, 150))
    data = np.random.default_rng(2).random((150, 150))
    w_out = _wcs([150.0, 2.0], 0.0, 1e-4, shape, sip=4e-6)
    fn = rp._choose['interp']['method']
    whole, _ = fn((data, w_in), w_out, shape_out=shape)
    strips, _ = rp.reproject_in_strips(fn, (data, w_in), w_out, shape,
                                       min_rows=16)
    # (to rounding: the distortion is computed from a shifted origin)
    np.testing.assert_array_equal(np.isnan(strips), np.isnan(whole))
    np.testing.assert_allclose(strips, whole, rtol=1e-9)


@pytest.mark.parametrize('ref_sip', [None, 1e-7])
def test_reproject_extended_grid(ref_sip):
    # "Saved grid, extended": the pixels of the saved image, extended to
    # hold all of the image (which sticks out of the saved image) and the
    # saved image (which the image covers only part of)
    shape = (100, 200)
    img = _image(_wcs([150.012, 2.006], 30.0, 2e-4, shape), shape)
    ref_shape = (300, 260)
    ref = _image(_wcs([150.0, 2.0], 0.0, 1e-4, ref_shape, sip=ref_sip),
                 ref_shape)
    out = _plugin('interp', 'bilinear', ref=ref).reproject(
        img, cache_dir=None, grid='extended')
    w_out, w_ref = out.wcs.wcs, ref.wcs.wcs
    # the saved image's pixels, offset by whole pixels
    offset = w_ref.wcs.crpix - w_out.wcs.crpix
    np.testing.assert_allclose(offset, np.round(offset))
    assert np.all(offset <= 0)
    dx, dy = -np.round(offset).astype(int)
    ht, wd = out.get_data().shape
    # (it covers the saved image, and more on the side the image sticks out)
    assert ht >= dy + ref_shape[0] and wd >= dx + ref_shape[1]
    assert ht * wd > ref_shape[0] * ref_shape[1]
    np.testing.assert_allclose(w_out.pixel_scale_matrix,
                               w_ref.pixel_scale_matrix)
    assert (w_out.sip is None) == (ref_sip is None)
    y, x = np.mgrid[0:ref_shape[0]:10, 0:ref_shape[1]:10]
    np.testing.assert_allclose(
        w_out.pixel_to_world_values(x.ravel() + dx, y.ravel() + dy),
        w_ref.pixel_to_world_values(x.ravel(), y.ravel()), atol=1e-10)
    # nothing of the image is cut off
    _all_there(img, out)
    _center_maps_back(img, out)


def test_reproject_extended_grid_coarse_image():
    # a much coarser image onto the extended grid of a finer saved image
    # (e.g. MSX onto 2MASS) is allowed: the limit is from the larger image
    shape = (60, 60)
    img = _image(_wcs([150.0, 2.0], 0.0, 1e-3, shape), shape)
    ref_shape = (200, 200)
    ref = _image(_wcs([150.01, 2.0], 0.0, 2e-4, ref_shape), ref_shape)
    out = _plugin('interp', 'bilinear', ref=ref).reproject(
        img, cache_dir=None, grid='extended')
    assert out.get_data().size > 16 * img.get_data().size
    _all_there(img, out)


def _d2im_file(tmp_path, shift=2.0, varying=False):
    # an image whose only distortion is HST-style lookup tables (a shift
    # of `shift` pixels along X everywhere, none along Y), read from the
    # file; if `varying`, the shift along X goes from 0 to `shift` across
    # the image
    from astropy.io import fits
    hdr = fits.Header()
    for kwd, val in (('CTYPE1', 'RA---TAN'), ('CTYPE2', 'DEC--TAN'),
                     ('CRVAL1', 150.0), ('CRVAL2', 2.0),
                     ('CRPIX1', 50.5), ('CRPIX2', 40.5),
                     ('CD1_1', -1e-4), ('CD1_2', 0.0),
                     ('CD2_1', 0.0), ('CD2_2', 1e-4),
                     ('D2IMDIS1', 'LOOKUP'), ('D2IMERR1', shift),
                     ('D2IM1.EXTVER', 1.0), ('D2IM1.NAXES', 2.0),
                     ('D2IM1.AXIS.1', 1.0), ('D2IM1.AXIS.2', 2.0),
                     ('D2IMDIS2', 'LOOKUP'), ('D2IMERR2', 0.0),
                     ('D2IM2.EXTVER', 2.0), ('D2IM2.NAXES', 2.0),
                     ('D2IM2.AXIS.1', 1.0), ('D2IM2.AXIS.2', 2.0)):
        hdr[kwd] = val
    tables = []
    for extver, value in ((1, shift), (2, 0.0)):
        values = np.full((10, 10), value, dtype=np.float32)
        if varying:
            values *= np.linspace(0, 1, 10, dtype=np.float32)[np.newaxis, :]
        table = fits.ImageHDU(values, name='D2IMARR')
        table.header['EXTVER'] = extver
        for kwd, val in (('CRPIX1', 0.0), ('CRPIX2', 0.0), ('CRVAL1', 0.0),
                         ('CRVAL2', 0.0), ('CDELT1', 11.0), ('CDELT2', 11.0)):
            table.header[kwd] = val
        tables.append(table)
    data = np.zeros((80, 100), dtype=np.float32)
    data[30:33, 40:43] = 1.0     # a "star"
    path = str(tmp_path / 'd2im.fits')
    fits.HDUList([fits.PrimaryHDU(),
                  fits.ImageHDU(data, header=hdr, name='SCI')] +
                 tables).writeto(path)
    return path


def _undistort_lookup(path):
    from ginga.util.io import io_fits
    img = io_fits.load_file(path, idx=1, logger=logger)
    wcs = rp.astropy_wcs(img)
    assert isinstance(wcs, WCS)
    assert wcs.sip is None and wcs.det2im1 is not None
    assert rp.has_distortion(wcs)
    out = _plugin('interp', 'nearest-neighbor').reproject(
        img, undistort=True, cache_dir=None)
    w_out = rp.astropy_wcs(out)
    assert not rp.has_distortion(w_out)
    # the star is where the distortion puts it on the sky
    d = np.nan_to_num(out.get_data())
    y, x = np.nonzero(d > 0.5)
    sky = w_out.pixel_to_world(x.mean(), y.mean())
    sx, sy = wcs.world_to_pixel(sky)
    np.testing.assert_allclose([sx, sy], [41, 31], atol=0.5)
    # (and 2 pixels from where it would be without the distortion)
    nx, ny = rp.without_distortion(wcs).world_to_pixel(sky)
    np.testing.assert_allclose([nx, ny], [43, 31], atol=0.5)


def test_undistort_lookup_table(tmp_path):
    # "Undistort" removes a lookup-table distortion too (no SIP)
    _undistort_lookup(_d2im_file(tmp_path))


def test_has_distortion():
    shape = (50, 60)
    assert not rp.has_distortion(None)
    assert not rp.has_distortion(_wcs([150.0, 2.0], 0.0, 1e-4, shape))
    assert rp.has_distortion(_wcs([150.0, 2.0], 0.0, 1e-4, shape, sip=1e-7))


def test_other_wcs_package(tmp_path):
    # with another WCS package (starlink), an astropy WCS is made from the
    # header (and the file, for the lookup tables)
    pytest.importorskip('starlink.Ast')
    from ginga.util import wcsmod
    old = wcsmod.WCS, wcsmod.coord_types
    try:
        wcsmod.use('starlink')
        path = _d2im_file(tmp_path)
        from ginga.util.io import io_fits
        img = io_fits.load_file(path, idx=1, logger=logger)
        assert not isinstance(img.wcs.wcs, WCS)
        _undistort_lookup(path)

        # reprojecting to a saved image works too
        shape = (60, 70)
        ref = _image(_wcs([150.0, 2.0], 20.0, 1e-4, shape), shape)
        assert not isinstance(ref.wcs.wcs, WCS)
        out = _plugin('interp', 'bilinear', ref=ref).reproject(
            img, cache_dir=None)
        assert rp.astropy_wcs(out) is not None
    finally:
        wcsmod.WCS, wcsmod.coord_types = old


@pytest.mark.parametrize('grid', ['saved', 'extended'])
def test_saved_grid_lookup_tables(tmp_path, grid):
    # the lookup tables of a saved (HST-style) image are kept in the WCS of
    # the result, both of the image added to the channel and in its file,
    # moved with the grid for the extended one
    from ginga.util.io import io_fits
    ref = io_fits.load_file(_d2im_file(tmp_path, shift=3.0, varying=True),
                            idx=1, logger=logger)
    w_ref = rp.astropy_wcs(ref)
    shape = (60, 80)
    img = _image(_wcs([150.0005, 2.0003], 25.0, 1e-4, shape), shape)
    out = _plugin('interp', 'bilinear', ref=ref).reproject(
        img, cache_dir=str(tmp_path), grid=grid)
    reloaded = io_fits.load_file(out.get('path'), logger=logger)
    for result in (out, reloaded):
        w_out = rp.astropy_wcs(result)
        assert w_out.det2im1 is not None and w_out.det2im2 is not None
        offset = np.round(w_ref.wcs.crpix - w_out.wcs.crpix)
        if grid == 'saved':
            assert np.all(offset == 0)
        else:
            assert np.any(offset != 0)
        x, y = np.meshgrid(np.arange(0, 100, 7.0), np.arange(0, 80, 7.0))
        np.testing.assert_allclose(
            w_out.all_pix2world(x.ravel() - offset[0], y.ravel() - offset[1],
                                0),
            w_ref.all_pix2world(x.ravel(), y.ravel(), 0), rtol=0, atol=1e-10)
