"""Tests of how the memory held by data objects is measured: memory that the
process holds is counted, memory mapped from a file is not, and memory that
several arrays or objects share is counted once."""

import logging
import mmap

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.RGBImage import RGBImage
from ginga.util import memuse

logger = logging.getLogger('test_memuse')


def test_array_in_memory_is_counted():
    arr = np.zeros((100, 200), dtype=np.float32)
    assert memuse.total(memuse.array_buffers(arr)) == arr.nbytes


def test_views_count_the_array_they_view():
    arr = np.zeros((100, 200), dtype=np.float64)
    view = arr[10:20, ::2]
    # a view holds on to all of the memory of the array it is a view of
    assert memuse.total(memuse.array_buffers(view)) == arr.nbytes
    # ... and counts it once together with that array
    assert memuse.total(memuse.array_buffers(arr, view)) == arr.nbytes


def test_shared_buffers_are_counted_once():
    a = np.zeros(1000, dtype=np.uint8)
    b = np.zeros(500, dtype=np.uint8)
    buffers_1 = memuse.array_buffers(a)
    buffers_2 = memuse.array_buffers(a, b)
    assert memuse.total(buffers_1, buffers_2) == 1500


def test_none_is_ignored():
    assert memuse.array_buffers(None) == {}


def test_array_from_bytes_counts_the_bytes():
    buf = bytes(4000)
    arr = np.frombuffer(buf, dtype=np.uint8)[:100]
    assert memuse.total(memuse.array_buffers(arr)) == 4000


def test_memory_mapped_arrays_are_not_counted(tmp_path):
    path = tmp_path / 'data.bin'
    path.write_bytes(bytes(8000))
    np_mapped = np.memmap(path, dtype=np.float64, mode='r')
    assert memuse.array_buffers(np_mapped) == {}
    assert memuse.array_buffers(np_mapped[10:20]) == {}

    # an array on a mmap object, as astropy makes them (the mmap is closed
    # when the array is no longer used)
    with open(path, 'rb') as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    arr = np.frombuffer(mm, dtype=np.float64).reshape((10, 100))
    assert memuse.array_buffers(arr) == {}


def test_image_memory_use():
    data = np.zeros((50, 60), dtype=np.float32)
    image = AstroImage(data_np=data, logger=logger)
    assert image.get_memory_use() == data.nbytes


def test_cube_counts_the_whole_cube():
    cube = np.zeros((5, 40, 30), dtype=np.float32)
    image = AstroImage(logger=logger)
    image.setup_data(cube)
    # the image shows a slice, but holds the whole cube
    assert image.get_data().shape == (40, 30)
    assert image.get_memory_use() == cube.nbytes


def test_rgb_image_memory_use():
    data = np.zeros((40, 50, 3), dtype=np.uint8)
    image = RGBImage(data_np=data, logger=logger)
    assert image.get_memory_use() == data.nbytes


def test_fits_memory_use(tmp_path):
    fits = pytest.importorskip('astropy.io.fits')
    from ginga.util import loader

    rng = np.random.default_rng(0)
    arr = rng.normal(100., 10., (200, 300)).astype(np.float32)
    fits.PrimaryHDU(arr).writeto(tmp_path / 'plain.fits')
    hdu = fits.PrimaryHDU((arr * 10).astype(np.int16))
    hdu.scale('int16', bzero=32768)
    hdu.writeto(tmp_path / 'scaled.fits')

    # plain data is read directly from the file (memory-mapped)
    image = loader.load_data(str(tmp_path / 'plain.fits'), logger=logger)
    assert image.get_memory_use() == 0
    # scaled data is converted, in memory
    image = loader.load_data(str(tmp_path / 'scaled.fits'), logger=logger)
    assert image.get_memory_use() == image.get_data().nbytes > 0


def test_rgb_file_memory_use(tmp_path):
    pil_image = pytest.importorskip('PIL.Image')
    from ginga.util import loader

    data = np.zeros((40, 50, 3), dtype=np.uint8)
    pil_image.fromarray(data).save(tmp_path / 'image.png')
    # decoded, so in memory
    image = loader.load_data(str(tmp_path / 'image.png'), logger=logger)
    assert image.get_memory_use() == data.nbytes


def test_table_memory_use():
    table = pytest.importorskip('astropy.table')
    from ginga.table.AstroTable import AstroTable

    tab = table.Table({'a': np.zeros(100), 'b': np.zeros(100, dtype=np.int32)})
    tab_obj = AstroTable(data_ap=tab, logger=logger)
    assert tab_obj.get_memory_use() == 100 * 8 + 100 * 4

    masked = table.Table({'a': np.zeros(100)}, masked=True)
    tab_obj = AstroTable(data_ap=masked, logger=logger)
    # the data and the mask
    assert tab_obj.get_memory_use() == 100 * 8 + 100
