"""Tests that an object drawn interactively in 'wcs' coordinates has the
size of the drag, as one drawn in 'data' coordinates has (issue #291).

An object's radii in 'wcs' coordinates are tangent plane offsets (angles on
the sky), but they were taken as the differences of the RA and Dec of the
drag, so that an object was wider in RA than the drag by 1/cos(dec).
"""
import logging

import numpy as np
import pytest
from astropy.io import fits

from ginga.AstroImage import AstroImage
from ginga.canvas.types.layer import DrawingCanvas
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import wcs

logger = logging.getLogger('test_canvas_wcs_draw')
logger.addHandler(logging.NullHandler())

# the objects whose size is taken from the drag
SIZED_KINDS = ['circle', 'annulus', 'annulus2r', 'ellipse', 'box',
               'squarebox', 'triangle', 'point', 'square', 'compass']


def make_viewer(dec):
    hdr = fits.Header()
    hdr.update(CTYPE1='RA---TAN', CTYPE2='DEC--TAN', CRVAL1=150.,
               CRVAL2=dec, CRPIX1=100.5, CRPIX2=100.5, CDELT1=-0.001,
               CDELT2=0.001, CUNIT1='deg', CUNIT2='deg', RADESYS='ICRS')
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200), dtype=np.float32),
                                   header=hdr))
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    canvas = DrawingCanvas()
    canvas.enable_draw(True)
    canvas.set_surface(viewer)
    viewer.get_canvas().add(canvas)
    return viewer, canvas


def draw(viewer, canvas, kind, coord, start, end):
    """Draw an object of `kind` in `coord` coordinates as a drag from data
    point `start` to `end` does, and return its edit points (in data
    coordinates), relative to the start."""
    canvas.delete_all_objects()
    canvas.set_drawtype(kind, color='cyan', coord=coord)
    canvas.draw_start(canvas, None, start[0], start[1], viewer)
    canvas.draw_motion(canvas, None, (start[0] + end[0]) / 2,
                       (start[1] + end[1]) / 2, viewer)
    canvas.draw_stop(canvas, None, end[0], end[1], viewer)
    objs = canvas.get_objects()
    assert len(objs) == 1, "a %s is drawn in %s coordinates" % (kind, coord)
    obj = objs[0]
    assert obj.coord == coord, "the %s is in %s coordinates" % (kind, coord)
    return np.asarray(obj.get_edit_points(viewer), dtype=float) - start


@pytest.mark.parametrize('ra, dec, xoff, yoff', [
    (150., 20., 0.01, -0.02), (150., 60., -0.03, 0.01),
    (150., 89.9, 0.05, 0.05), (359.99, 0., 0.03, 0.), (0.01, -45., -0.03, 0.02),
    (10., 30., 2., 3.)])
def test_calc_offset_radec_inverts_add_offset_radec(ra, dec, xoff, yoff):
    ra2, dec2 = wcs.add_offset_radec(ra, dec, xoff, yoff)
    res = wcs.calc_offset_radec(ra, dec, ra2, dec2)
    assert np.allclose(res, (xoff, yoff), rtol=0, atol=1e-9), \
        "calc_offset_radec() gives back the offsets that add_offset_radec() " \
        "was given: %s != %s" % (res, (xoff, yoff))


@pytest.mark.parametrize('dec', [0., 30., 60., 85.])
@pytest.mark.parametrize('kind', SIZED_KINDS)
def test_wcs_object_has_the_size_of_the_drag(kind, dec):
    viewer, canvas = make_viewer(dec)
    start, end = (100., 100.), (115., 110.)
    data_pts = draw(viewer, canvas, kind, 'data', start, end)
    wcs_pts = draw(viewer, canvas, kind, 'wcs', start, end)
    # (RA increases to the left in the image, so an offset in RA is drawn
    # to the left: compare the sizes)
    assert np.allclose(np.abs(wcs_pts), np.abs(data_pts), rtol=0,
                       atol=0.05), \
        "a %s drawn in wcs coordinates at dec %s has the size of the drag, " \
        "as in data coordinates:\n%s\n!=\n%s" % (kind, dec, wcs_pts,
                                                 data_pts)


@pytest.mark.parametrize('dec', [0., 60.])
@pytest.mark.parametrize('kind', ['circle', 'annulus', 'annulus2r',
                                  'ellipse', 'box', 'squarebox'])
def test_convert_mapper_keeps_the_size(kind, dec):
    # converting an object between 'data' and 'wcs' coordinates (as the
    # Drawing plugin does when its coord parameter is changed) keeps its
    # size
    viewer, canvas = make_viewer(dec)
    start, end = (100., 100.), (115., 110.)
    data_pts = draw(viewer, canvas, kind, 'data', start, end)
    obj = canvas.get_objects()[0]
    obj.convert_mapper(viewer.get_coordmap('wcs'))
    wcs_pts = np.asarray(obj.get_edit_points(viewer), dtype=float) - start
    assert np.allclose(np.abs(wcs_pts), np.abs(data_pts), rtol=0,
                       atol=0.05), \
        "a %s converted to wcs coordinates at dec %s keeps its size:\n%s" \
        "\n!=\n%s" % (kind, dec, wcs_pts, data_pts)
    obj.convert_mapper(viewer.get_coordmap('data'))
    back_pts = np.asarray(obj.get_edit_points(viewer), dtype=float) - start
    assert np.allclose(back_pts, data_pts, rtol=0, atol=0.05), \
        "converted back to data coordinates, the %s is as drawn:\n%s\n!=\n%s" \
        % (kind, back_pts, data_pts)
