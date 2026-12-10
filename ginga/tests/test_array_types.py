"""Test that images made from dask and zarr arrays, and others that support
the Python array API standard, behave just like those made from numpy arrays.

Each test does the same thing with the same data in each type of array,
and compares the result to that for numpy.
"""
import io
import logging

import numpy as np
import pytest

from ginga import AutoCuts, trcalc
from ginga.AstroImage import AstroImage
from ginga.RGBImage import RGBImage
from ginga.canvas.types.basic import Circle
from ginga.misc import log
from ginga.pilw.ImageViewPil import CanvasView

HT, WD = 120, 150

# numpy warns when NaNs are converted to colors
ignore_nan_cast = pytest.mark.filterwarnings(
    "ignore:invalid value encountered in cast:RuntimeWarning")


def make_data(kind):
    rng = np.random.default_rng(1234)
    if kind in ('rgb', 'rgba'):
        return rng.integers(0, 256, (HT, WD, len(kind)), dtype=np.uint8)
    if kind == 'uint8':
        return rng.integers(0, 256, (HT, WD), dtype=np.uint8)
    if kind == 'int':
        return rng.integers(-1000, 1000, (HT, WD), dtype=np.int32)
    if kind == 'cube':
        return rng.normal(100, 10, (6, HT, WD)).astype(np.float32)
    data = rng.normal(100, 10, (HT, WD)).astype(np.float32)
    if kind == 'nonfinite':
        # (with a whole chunk of NaNs)
        data[:40, :40] = np.nan
        data[50, 60] = np.inf
        data[70, 80] = -np.inf
    return data


def to_numpy(data):
    return data.copy()


def to_dask(data):
    da = pytest.importorskip('dask.array')
    return da.from_array(data, chunks=40)


def to_zarr(data):
    # (zarr 2 is no longer maintained)
    zarr = pytest.importorskip('zarr', minversion='3')
    return zarr.array(data, chunks=(40,) * data.ndim)


def to_strict(data):
    # a minimal implementation of the array API standard, for testing
    xp = pytest.importorskip('array_api_strict')
    return xp.asarray(data.copy())


def to_strict_device(data):
    # the same, but pretending that the data is not in main memory, like
    # that of an array on a GPU: numpy can't access it directly
    xp = pytest.importorskip('array_api_strict')
    arr = xp.asarray(data.copy(), device=xp.Device('device1'))
    with pytest.raises(RuntimeError):
        np.asarray(arr)
    return arr


def to_jax(data):
    jnp = pytest.importorskip('jax.numpy')
    return jnp.asarray(data)


def to_torch(data):
    # (tensors don't support the standard by themselves)
    pytest.importorskip('array_api_compat')
    torch = pytest.importorskip('torch')
    return torch.tensor(data)


@pytest.fixture(params=[to_numpy, to_dask, to_zarr, to_strict,
                        to_strict_device, to_jax, to_torch],
                ids=lambda func: func.__name__[3:])
def convert(request):
    """A function to convert a numpy array to the type being tested."""
    # skip now if we don't have the package
    request.param(np.zeros((2, 2)))
    return request.param


@pytest.fixture(params=['opencv', 'pillow'])
def resizer(request, monkeypatch):
    if request.param == 'opencv' and not trcalc.have_opencv:
        pytest.skip("opencv is not installed")
    monkeypatch.setattr(trcalc, '_use', request.param)
    return request.param


def make_image(data):
    logger = log.get_logger("TestArrayTypes", null=True)
    klass = RGBImage if data.ndim == 3 else AstroImage
    image = klass(logger=logger)
    image.set_data(data)
    return image


def make_viewer(image, **settings):
    # errors while drawing are only logged: make them fail the test
    class Collect(logging.Handler):
        def emit(self, record):
            errors.append(record.getMessage())

    errors = []
    logger = logging.Logger("TestArrayTypes", level=logging.ERROR)
    logger.addHandler(Collect())
    viewer = CanvasView(logger=logger)
    viewer.configure(200, 200)
    viewer.get_settings().set(**settings)
    viewer.set_image(image)
    viewer.redraw_now(whence=0)
    assert errors == []
    viewer.errors = errors
    return viewer


def draw(viewer):
    viewer.redraw_now(whence=0)
    assert viewer.errors == []
    arr = viewer.renderer.get_surface_as_array('RGB').copy()
    # not blank
    assert len(np.unique(arr.reshape(-1, 3), axis=0)) > 10
    return arr


def check(result, expected):
    assert isinstance(result, np.ndarray)
    assert result.dtype == expected.dtype
    np.testing.assert_array_equal(result, expected)


# ---- indexing ----

@pytest.mark.parametrize('kind', ['float', 'rgb'])
@pytest.mark.parametrize('view', [
    np.s_[10:111:11, 12:149:3],
    # (extends beyond the data)
    np.s_[100:1000, -20:1000:2],
    np.s_[5:1000, ..., 1:1000],
    np.s_[5:10, 3],
    (np.array([1, 5, 5, 119]), np.array([0, 3, 149])),
    (np.array([90, 2]), np.array([100, 4, 4])),
])
def test_fancy_index(convert, kind, view):
    data = make_data(kind)
    expected = data[view] if isinstance(view[0], slice) else data[np.ix_(*view)]
    check(trcalc.to_numpy(trcalc.fancy_index(convert(data), view)), expected)


def test_fancy_index_3_axes(convert):
    data = make_data('cube')
    view = (np.array([0, 0, 5]), np.array([7, 100]), np.array([3, 3, 4, 149]))
    check(trcalc.to_numpy(trcalc.fancy_index(convert(data), view)),
          data[np.ix_(*view)])


@pytest.mark.parametrize('yi, xi', [([3, 119, 3], [0, 149, 0]), ([], [])])
def test_index_points(convert, yi, xi):
    yi, xi = np.array(yi, dtype=int), np.array(xi, dtype=int)
    data = make_data('float')
    check(trcalc.index_points(convert(data), yi, xi), data[yi, xi])
    data = make_data('rgb')
    check(trcalc.index_points(convert(data), yi, xi, z=1), data[yi, xi, 1])


# ---- minimum and maximum ----

@pytest.mark.parametrize('kind', ['float', 'int', 'rgb', 'nonfinite'])
def test_minmax(convert, kind):
    data = make_data(kind)
    image = make_image(convert(data))
    finite = data[np.isfinite(data)]

    for noinf, expected in [
            (False, (np.nanmin(data), np.nanmax(data))),
            (True, (finite.min(), finite.max()))]:
        result = image.get_minmax(noinf=noinf)
        assert result == expected
        # should be actual numbers (i.e. not yet to be calculated)
        assert all(isinstance(val, np.generic) for val in result)


def test_minmax_no_finite_values(convert):
    image = make_image(convert(np.full((50, 50), np.inf)))
    assert image.get_minmax() == (np.inf, np.inf)
    assert image.get_minmax(noinf=True) == (np.inf, np.inf)


def test_minmax_no_data(convert):
    assert make_image(convert(np.zeros((0, 0)))).get_minmax() == (0, 0)


def test_dask_reads_data_once():
    """Setting the data should read each chunk once, and using the minimum
    and maximum should not read them again."""
    da = pytest.importorskip('dask.array')
    data = make_data('nonfinite')
    reads = []

    def read(block_info=None):
        location = block_info[None]['array-location']
        reads.append(tuple(location))
        return data[tuple(slice(*rng) for rng in location)]

    arr = da.map_blocks(read, chunks=((40, 40, 40), (50, 50, 50)),
                        dtype=data.dtype, meta=np.empty((0, 0), data.dtype))
    image = make_image(arr)
    assert len(reads) == 9 and len(set(reads)) == 9

    [float(val) for val in image.get_minmax() + image.get_minmax(noinf=True)]
    assert len(reads) == 9

    # reading a pixel reads only the chunk it is in
    assert image.get_data_xy(140, 110) == data[110, 140]
    assert len(reads) == 10


# ---- image methods ----

def test_get_data_xy(convert):
    for kind in ('float', 'rgb'):
        data = make_data(kind)
        image = make_image(convert(data))
        np.testing.assert_array_equal(image.get_data_xy(30, 4), data[4, 30])
        np.testing.assert_array_equal(image.info_xy(30, 4, {}).value,
                                      data[4, 30])


def test_cutouts(convert):
    data = make_data('float')
    image = make_image(convert(data))
    check(image.cutout_data(5, 6, 50, 60, xstep=2, ystep=3),
          data[6:60:3, 5:50:2])
    check(image.cutout_radius(50, 60, 10)[0], data[50:71, 40:61])
    x0, y0, xarr, yarr = image.cutout_cross(50, 60, 10)
    check(xarr, data[60, 40:61])
    check(yarr, data[50:71, 50])


def test_cutout_shape(convert):
    data = make_data('float')
    image = make_image(convert(data))
    viewer = make_viewer(image)
    circle = Circle(70, 60, 20)
    viewer.get_canvas().add(circle)

    result = image.cutout_shape(circle)
    expected = make_image(data).cutout_shape(circle)
    assert 0 < result.count() < result.size
    check(result.filled(0), expected.filled(0))


def test_color_channels(convert):
    data = make_data('rgb')
    image = make_image(convert(data))
    check(image.get_slice('G'), data[..., 1])
    check(image.get_array('BGR'), data[..., ::-1])


@pytest.mark.parametrize('kind', ['float', 'rgb'])
def test_copy(convert, kind):
    data = make_data(kind)
    image = make_image(convert(data))
    other = image.copy()
    assert other is not image
    check(trcalc.to_numpy(other.get_data()), data)
    check(trcalc.to_numpy(image.copy_data()), data)


def test_set_data_astype(convert):
    data = make_data('int')
    image = AstroImage()
    image.set_data(convert(data), astype=np.float64)
    assert image.dtype == np.float64
    check(trcalc.to_numpy(image.get_data()), data.astype(np.float64))


def test_multidim(convert):
    data = make_data('cube')
    image = AstroImage()
    image.load_data(convert(data))
    for num in (0, 4):
        image.set_naxispath([num])
        assert image.shape == (HT, WD)
        check(trcalc.to_numpy(image.get_data()), data[num])


def test_save_fits(convert, tmp_path):
    from astropy.io import fits
    data = make_data('float')
    path = tmp_path / "test.fits"
    image = AstroImage()
    image.load_data(convert(data))
    image.as_hdu().writeto(path)
    np.testing.assert_array_equal(fits.getdata(path), data)


def test_rgb_get_buffer(convert):
    from PIL import Image
    data = make_data('rgb')
    buf = make_image(convert(data)).get_buffer('png')
    if not isinstance(buf, bytes):
        buf = buf.getvalue()
    check(np.array(Image.open(io.BytesIO(buf))), data)


# ---- scaling ----

@pytest.mark.parametrize('kind', ['float', 'uint8', 'rgb', 'rgba'])
@pytest.mark.parametrize('method', trcalc.interpolation_methods)
@pytest.mark.parametrize('scale', [0.5, 2.0])
def test_scaled_cutout(convert, resizer, kind, method, scale):
    data = make_data(kind)
    arr = convert(data)

    args = (10, 20, 89, 79, scale, scale)
    result, scales = trcalc.get_scaled_cutout_basic(arr, *args,
                                                    interpolation=method)
    expected, _ = trcalc.get_scaled_cutout_basic(data, *args,
                                                 interpolation=method)
    assert result.shape[:2] == (60 * scale, 80 * scale)
    assert scales == (scale, scale)
    check(result, expected)

    args = (10, 20, 89, 79, int(80 * scale), int(60 * scale))
    result, scales = trcalc.get_scaled_cutout_wdht(arr, *args,
                                                   interpolation=method)
    expected, _ = trcalc.get_scaled_cutout_wdht(data, *args,
                                                interpolation=method)
    assert scales == (scale, scale)
    check(result, expected)


def test_scaled_cutout_3_axes(convert):
    data = make_data('cube')[:, :5, :5]
    args = ((0, 0, 0), (5, 6, 5), (51, 52, 53))
    result, _ = trcalc.get_scaled_cutout_wdhtdp(convert(data), *args)
    assert result.shape == (52, 51, 53)
    check(result, trcalc.get_scaled_cutout_wdhtdp(data, *args)[0])


@pytest.mark.parametrize('kind', ['float', 'rgb'])
def test_thumbnail(convert, kind):
    data = make_data(kind)
    result = make_image(convert(data)).get_thumbnail(50)
    assert result.shape[:2] == (40, 50)
    check(result, make_image(data).get_thumbnail(50))


# ---- viewing ----

@ignore_nan_cast
@pytest.mark.parametrize('kind', ['float', 'int', 'rgb', 'rgba', 'nonfinite'])
def test_view(convert, kind):
    data = make_data(kind)
    viewers = [make_viewer(make_image(arr), autocut_method='zscale')
               for arr in (convert(data), data)]
    assert viewers[0].get_cut_levels() == viewers[1].get_cut_levels()
    check(*[draw(viewer) for viewer in viewers])

    for change in (lambda viewer: viewer.scale_to(4.0, 4.0),
                   lambda viewer: viewer.rotate(30.0),
                   lambda viewer: viewer.transform(True, False, True)):
        for viewer in viewers:
            change(viewer)
        check(*[draw(viewer) for viewer in viewers])


@pytest.mark.parametrize('kind', ['float', 'rgb'])
@pytest.mark.parametrize('method', trcalc.interpolation_methods)
def test_view_interpolation(convert, kind, method):
    data = make_data(kind)
    images = []
    for arr in (convert(data), data):
        viewer = make_viewer(make_image(arr), interpolation=method)
        viewer.scale_to(3.0, 3.0)
        images.append(draw(viewer))
    check(*images)


@ignore_nan_cast
@pytest.mark.parametrize('kind', ['float', 'rgb', 'rgba', 'nonfinite'])
def test_read_through_viewer(convert, kind):
    """Test reading the data under an area of the viewer, as many plugins
    do."""
    data = make_data(kind)
    if kind == 'rgba':
        data[..., 3] = 255
        data[30:40, 30:40, 3] = 0
    results = []
    for arr in (convert(data), data):
        vip = make_viewer(make_image(arr)).get_vip()
        # (partly off the image)
        results.append(vip.cutout_data(-10, 20, 80, 90, xstep=2, ystep=3))
    assert np.isfinite(results[1]).any()
    check(*results)


@pytest.mark.parametrize('method', ['minmax', 'median', 'histogram',
                                    'stddev', 'zscale'])
def test_autocuts(convert, method):
    data = make_data('float')
    logger = log.get_logger("TestArrayTypes", null=True)
    results = []
    for arr in (convert(data), data):
        autocuts = AutoCuts.get_autocuts(method)(logger)
        results.append(autocuts.calc_cut_levels(make_image(arr)))
    lo, hi = results[0]
    assert lo < hi
    assert results[0] == results[1]
