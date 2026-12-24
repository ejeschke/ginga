"""Tests of canvas objects in 'sky' coordinates: points given as astropy
sky coordinates (e.g. a SkyCoord) in any frame, and sizes given as astropy
angles.
"""
import logging

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import (SkyCoord, Angle, Longitude, Latitude,
                                 ICRS, FK4, FK5, Galactic)
from astropy.io import fits
from astropy.wcs import WCS

from ginga.AstroImage import AstroImage
from ginga.canvas import coordmap
from ginga.canvas.types import basic as B
from ginga.canvas.types import astro as A
from ginga.canvas.types import mixins
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.canvas.types.layer import DrawingCanvas
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util.wcsmod import common

dc = get_canvas_types()

logger = logging.getLogger('test_canvas_sky')
logger.addHandler(logging.NullHandler())

# a position near the center of the images
CENTER = SkyCoord(150.01, 30.005, unit='deg', frame='icrs')

# images with a WCS in each of these frames, centered on CENTER
IMAGE_FRAMES = {
    'icrs': (('RA---TAN', 'DEC--TAN'), dict(RADESYS='ICRS'), ICRS()),
    'fk4': (('RA---TAN', 'DEC--TAN'), dict(RADESYS='FK4', EQUINOX=1950.),
            FK4(equinox='B1950')),
    'galactic': (('GLON-TAN', 'GLAT-TAN'), dict(), Galactic()),
}

# input frames for the coordinates
COORD_FRAMES = [ICRS(), FK5(equinox='J1975'), FK4(equinox='B1950'),
                Galactic()]


def make_viewer(image_frame='icrs'):
    ctypes, keys, frame = IMAGE_FRAMES[image_frame]
    center = CENTER.transform_to(frame)
    lon, lat = common.skycoord_to_lonlat(center, frame)
    hdr = fits.Header()
    hdr.update(CTYPE1=ctypes[0], CTYPE2=ctypes[1], CRVAL1=float(lon),
               CRVAL2=float(lat), CRPIX1=100.5, CRPIX2=100.5,
               CDELT1=-0.001, CDELT2=0.001, CUNIT1='deg', CUNIT2='deg',
               **keys)
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200), dtype=np.float32),
                                   header=hdr))
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    canvas = DrawingCanvas()
    canvas.set_surface(viewer)
    viewer.get_canvas().add(canvas)
    return viewer, canvas, WCS(hdr)


def to_pixel(coord, wcs):
    """The data coordinates (from 0) of sky coordinates, from astropy."""
    return np.column_stack(coord.to_pixel(wcs, origin=0))


def offset(coord, ra_arcsec, dec_arcsec):
    """`coord` offset by angles on the sky (east and north)."""
    return coord.spherical_offsets_by(ra_arcsec * u.arcsec,
                                      dec_arcsec * u.arcsec)


@pytest.mark.parametrize('frame, expected', [
    (None, ICRS()), ('icrs', ICRS()), ('FK5', FK5()), (Galactic, Galactic()),
    (FK4(equinox='B1900'), FK4(equinox='B1900')),
    (SkyCoord(1., 2., unit='deg', frame=FK5(equinox='J1975')),
     FK5(equinox='J1975')),
    (FK5(1. * u.deg, 2. * u.deg, equinox='J1975'), FK5(equinox='J1975'))])
def test_get_sky_frame(frame, expected):
    res = common.get_sky_frame(frame)
    assert not res.has_data, "the frame has no coordinates: %r" % (res,)
    assert res.is_equivalent_frame(expected), \
        "get_sky_frame(%r) is %r, not %r" % (frame, res, expected)


@pytest.mark.parametrize('frame, exc', [('nonesuch', ValueError),
                                        (42, TypeError)])
def test_get_sky_frame_errors(frame, exc):
    with pytest.raises(exc):
        common.get_sky_frame(frame)


@pytest.mark.parametrize('image_frame', list(IMAGE_FRAMES))
@pytest.mark.parametrize('coord_frame', COORD_FRAMES,
                         ids=lambda f: f.name)
def test_skycoord_is_placed_on_its_position(image_frame, coord_frame):
    # a coordinate in any frame is placed on the image (in any frame) where
    # astropy puts it
    viewer, canvas, wcs = make_viewer(image_frame)
    coord = offset(CENTER, 30., -20.).transform_to(coord_frame)
    obj = B.CircleP(coord, 0.002, coord='sky')
    canvas.add(obj)
    assert obj.coord == 'sky', "a SkyCoord puts the object in 'sky' coords"
    assert obj.crdmap.frame.is_equivalent_frame(coord_frame), \
        "the object keeps the frame of the SkyCoord: %r" % (obj.crdmap.frame,)
    res = obj.get_data_points()
    exp = to_pixel(coord, wcs)
    assert np.allclose(res, exp, rtol=0, atol=1e-6), \
        "a %s coordinate on a %s image is at %s, not %s" % (
            coord_frame.name, image_frame, res, exp)


@pytest.mark.parametrize('image_frame', ['icrs', 'galactic'])
def test_sky_mapper_round_trip(image_frame):
    viewer, canvas, wcs = make_viewer(image_frame)
    mapper = coordmap.SkyMapper(viewer, frame='fk5')
    data_pts = np.array([(10., 20.), (100., 100.), (150.5, 30.25)])
    sky_pts = mapper.data_to(data_pts)
    exp = SkyCoord.from_pixel(data_pts[:, 0], data_pts[:, 1], wcs,
                              origin=0).transform_to(FK5())
    assert np.allclose(sky_pts, np.column_stack((exp.ra.deg, exp.dec.deg)),
                       rtol=0, atol=1e-9), \
        "the mapper gives the sky coordinates of data points in its frame"
    assert np.allclose(mapper.to_data(sky_pts), data_pts, rtol=0,
                       atol=1e-6), \
        "and maps them back to the data points"
    assert np.allclose(mapper.to_data(sky_pts[1]), data_pts[1], rtol=0,
                       atol=1e-6), "a single point is mapped too"


def test_viewer_sky_mapper_is_icrs():
    viewer, canvas, wcs = make_viewer('galactic')
    mapper = viewer.get_coordmap('sky')
    assert isinstance(mapper, coordmap.SkyMapper), \
        "the viewer has a 'sky' coordinate mapper"
    assert mapper.frame.is_equivalent_frame(ICRS()), "which is in ICRS"
    obj = B.CircleP((CENTER.ra.deg, CENTER.dec.deg), 0.002, coord='sky')
    canvas.add(obj)
    assert obj.crdmap is mapper, \
        "an object in 'sky' coordinates without a frame uses it"
    assert np.allclose(obj.get_data_points(), to_pixel(CENTER, wcs),
                       rtol=0, atol=1e-6), "and is at its ICRS position"


def test_sky_frame_with_numbers():
    # numbers in 'sky' coordinates, in a frame named by sky_frame
    viewer, canvas, wcs = make_viewer('icrs')
    gal = offset(CENTER, 10., 10.).galactic
    obj = B.PointP((gal.l.deg, gal.b.deg), 0.001, coord='sky',
                   sky_frame='galactic')
    canvas.add(obj)
    assert np.allclose(obj.get_data_points(), to_pixel(gal, wcs), rtol=0,
                       atol=1e-6), \
        "the point is at its galactic position"


def p_objects(coords, coord2):
    """The P objects, each made with sky coordinates (and angles)."""
    radius = Angle('3 arcsec')
    radii = (3. * u.arcsec, 2. * u.arcsec)
    return {
        'text': B.TextP(coords, text='hi', coord='sky'),
        'box': B.BoxP(coords, radii, rot_deg=Angle('10d'), coord='sky'),
        'squarebox': B.SquareBoxP(coords, radius, coord='sky'),
        'ellipse': B.EllipseP(coords, radii, rot_deg=10. * u.deg, coord='sky'),
        'triangle': B.TriangleP(coords, radii, coord='sky'),
        'circle': B.CircleP(coords, radius, coord='sky'),
        'point': B.PointP(coords, radius, coord='sky'),
        'rectangle': B.RectangleP(coords, coord2, coord='sky'),
        'square': B.SquareP(coords, coord2, coord='sky'),
        'line': B.LineP(coords, coord2, coord='sky'),
        'righttriangle': B.RightTriangleP(coords, coord2, coord='sky'),
        'ruler': A.RulerP(coords, coord2, coord='sky'),
        'compass': A.CompassP(coords, radius, coord='sky'),
        'crosshair': A.CrosshairP(coords, coord='sky'),
        'annulus': A.AnnulusP(coords, radius, width=1. * u.arcsec, coord='sky'),
        'annulus2r': A.Annulus2RP(coords, radii, xwidth=1. * u.arcsec, coord='sky'),
    }


@pytest.mark.parametrize('kind', list(p_objects(CENTER, CENTER)))
def test_p_object_with_skycoords(kind):
    # each P object takes sky coordinates for its points, and angles for its
    # sizes, and is in 'sky' coordinates in their frame
    viewer, canvas, wcs = make_viewer('icrs')
    coord = offset(CENTER, 10., 5.).galactic
    coord2 = offset(CENTER, -15., 20.).galactic
    obj = p_objects(coord, coord2)[kind]
    canvas.add(obj)
    assert obj.coord == 'sky', "the %s is in 'sky' coordinates" % (kind)
    assert obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "in the frame of its points"
    npts = len(obj.points)
    exp = to_pixel(SkyCoord([coord, coord2][:npts]), wcs)
    res = obj.get_data_points()
    assert np.allclose(res, exp, rtol=0, atol=1e-6), \
        "the %s has its points at %s, not %s" % (kind, res, exp)
    for name in ('radius', 'xradius', 'width', 'xwidth'):
        if hasattr(obj, name):
            val = getattr(obj, name)
            assert not isinstance(val, u.Quantity), \
                "the %s's %s is a number (in degrees): %r" % (kind, name, val)
    if hasattr(obj, 'rot_deg'):
        assert not isinstance(obj.rot_deg, u.Quantity), \
            "the %s's rotation is a number of degrees" % (kind)
    if kind == 'circle':
        assert obj.radius == pytest.approx(3. / 3600), \
            "an Angle radius is in degrees: %s" % (obj.radius)
    if kind in ('box', 'ellipse'):
        assert (obj.xradius, obj.yradius) == pytest.approx(
            (3. / 3600, 2. / 3600)), "radii in arcsec are in degrees"
        assert obj.rot_deg == pytest.approx(10.), \
            "an angle rotation is in degrees"
    # the object can be drawn
    viewer.redraw_now(whence=0)


@pytest.mark.parametrize('kind', ['annulus', 'annulus2r'])
def test_compound_objects_parts_keep_the_frame(kind):
    viewer, canvas, wcs = make_viewer('icrs')
    coord = offset(CENTER, 10., 5.).galactic
    obj = p_objects(coord, coord)[kind]
    canvas.add(obj)
    for part in obj.objects:
        assert part.coord == 'sky' and \
            part.crdmap.frame.is_equivalent_frame(Galactic()), \
            "the parts of the %s are in its 'sky' frame" % (kind)
        assert np.allclose(part.get_data_points()[0], to_pixel(coord, wcs),
                           rtol=0, atol=1e-6), \
            "and are centered on its position"


@pytest.mark.parametrize('cls', [B.Polygon, B.Path])
def test_polygon_path_with_array_skycoord(cls):
    viewer, canvas, wcs = make_viewer('galactic')
    coords = SkyCoord([150.0, 150.02, 150.01], [30.0, 30.0, 30.02],
                      unit='deg', frame=FK5(equinox='J2000'))
    obj = cls(coords, coord='sky')
    canvas.add(obj)
    assert obj.coord == 'sky' and \
        obj.crdmap.frame.is_equivalent_frame(FK5()), \
        "a %s from an array SkyCoord is in 'sky' coordinates in its " \
        "frame" % (cls.__name__)
    res = obj.get_data_points()
    assert np.allclose(res, to_pixel(coords, wcs), rtol=0, atol=1e-6), \
        "with its vertices at their positions: %s" % (res,)

    # a list of scalar SkyCoords works too
    obj = cls(list(coords), coord='sky')
    canvas.add(obj)
    assert np.allclose(obj.get_data_points(), to_pixel(coords, wcs),
                       rtol=0, atol=1e-6), \
        "a %s from a list of SkyCoords has its vertices at their " \
        "positions" % (cls.__name__)


def test_points_in_different_frames_go_to_the_first_frame():
    viewer, canvas, wcs = make_viewer('icrs')
    c1 = offset(CENTER, 10., 0.).galactic
    c2 = offset(CENTER, -10., 10.)
    obj = B.LineP(c1, c2, coord='sky')
    canvas.add(obj)
    assert obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "the object is in the frame of its first point"
    assert np.allclose(obj.get_data_points(),
                       to_pixel(SkyCoord([c1.icrs, c2]), wcs), rtol=0,
                       atol=1e-6), "and its points are at their positions"


def test_sky_frame_keyword_transforms_the_points():
    viewer, canvas, wcs = make_viewer('icrs')
    coord = offset(CENTER, 10., 0.)
    obj = B.CircleP(coord, 0.001, coord='sky', sky_frame='galactic')
    canvas.add(obj)
    assert obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "the object is in the frame given by sky_frame"
    assert np.allclose(obj.points[0], (coord.galactic.l.deg,
                                       coord.galactic.b.deg), rtol=0,
                       atol=1e-10), "its point is in that frame"


@pytest.mark.parametrize('make, msg', [
    # astropy values need coord='sky' (or 'wcs', for angles)
    (lambda: B.CircleP(CENTER, 0.001), "are for an object in coord='sky'"),
    (lambda: B.CircleP(CENTER, 0.001, coord='data'),
     "are for an object in coord='sky'"),
    (lambda: B.LineP(CENTER, CENTER), "are for an object in coord='sky'"),
    (lambda: dc.Circle(Angle('10h'), Angle('30d'), 0.001),
     "are for an object in coord='sky'"),
    (lambda: B.CircleP((Angle('10h'), Angle('30d')), 0.001,
                       coord='cartesian'), "are for an object in coord='sky'"),
    # sky coordinates are not in the frame of the image
    (lambda: B.CircleP(CENTER, 0.001, coord='wcs'), "are in coord='sky'"),
    (lambda: B.LineP(CENTER, (1., 2.), coord='sky'), "mix"),
    (lambda: B.LineP(CENTER, (Angle('10h'), Angle('30d')), coord='sky'),
     "mix"),
    (lambda: B.CircleP((Angle('10h'), 30.), 0.001, coord='sky'),
     "Both coordinates"),
    (lambda: B.CircleP((Angle('10h'), 30. * u.m), 0.001, coord='sky'),
     "Not an angle"),
    (lambda: B.CircleP(CENTER, 3. * u.m, coord='sky'), "Not an angle")])
def test_errors(make, msg):
    with pytest.raises(ValueError, match=msg):
        make()


def test_angle_size_in_wcs_coords():
    # an angular size works for an object in 'wcs' coordinates too
    obj = B.CircleP((150., 30.), Angle('36 arcsec'), coord='wcs')
    assert obj.radius == pytest.approx(0.01), \
        "the radius is in degrees: %s" % (obj.radius,)


def test_get_skycoords():
    viewer, canvas, wcs = make_viewer('icrs')
    coord = offset(CENTER, 10., 5.).transform_to(FK4(equinox='B1950'))
    coord2 = offset(CENTER, -15., 20.).transform_to(FK4(equinox='B1950'))
    obj = B.LineP(coord, coord2, coord='sky')
    canvas.add(obj)
    res = obj.get_skycoords()
    assert res.is_equivalent_frame(FK4(equinox='B1950')), \
        "the sky coordinates of a 'sky' object are in its frame"
    assert np.allclose(res.separation(SkyCoord([coord, coord2])).arcsec, 0.,
                       rtol=0, atol=1e-8), "and are its points"
    res = obj.get_skycoords(frame='galactic')
    assert res.is_equivalent_frame(Galactic()), "or in the frame asked for"
    exp = SkyCoord([coord, coord2]).galactic
    assert np.allclose(res.separation(exp).arcsec, 0., rtol=0, atol=1e-6), \
        "at the same positions"

    # an object in data coordinates
    obj = B.LineP((10., 20.), (150., 120.))
    canvas.add(obj)
    res = obj.get_skycoords()
    exp = SkyCoord.from_pixel([10., 150.], [20., 120.], wcs, origin=0)
    assert np.allclose(res.separation(exp).arcsec, 0., rtol=0, atol=1e-6), \
        "the sky coordinates of an object in data coordinates are those of " \
        "its points on the image"


def test_move_keeps_the_frame():
    viewer, canvas, wcs = make_viewer('icrs')
    coord = offset(CENTER, 10., 5.).galactic
    obj = B.CircleP(coord, Angle('5 arcsec'), coord='sky')
    canvas.add(obj)
    start = obj.get_data_points()[0]
    obj.move_delta_pt((5., -3.))
    assert np.allclose(obj.get_data_points()[0], start + (5., -3.), rtol=0,
                       atol=1e-6), "the object moves by the pixel offset"
    assert obj.coord == 'sky' and \
        obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "and stays in its 'sky' coordinates"


@pytest.mark.parametrize('kind', ['circle', 'box'])
def test_convert_mapper_to_and_from_sky(kind):
    # (in a frame aligned with the image, so that the edit points of the
    # radii are along the same axes)
    viewer, canvas, wcs = make_viewer('icrs')
    if kind == 'circle':
        obj = B.CircleP((100., 100.), 10.)
    else:
        obj = B.BoxP((100., 100.), (10., 5.))
    canvas.add(obj)
    edit_pts = np.asarray(obj.get_edit_points(viewer), dtype=float)
    mapper = coordmap.SkyMapper(viewer, frame='fk5')
    obj.convert_mapper(mapper)
    assert obj.sky_frame is mapper.frame, \
        "converted to a sky mapper, the object has its frame"
    res = np.asarray(obj.get_edit_points(viewer), dtype=float)
    assert np.allclose(np.abs(res - res[0]), np.abs(edit_pts - edit_pts[0]),
                       rtol=0, atol=0.01) and \
        np.allclose(res[0], edit_pts[0], rtol=0, atol=1e-6), \
        "the %s is where it was and keeps its size:\n%s\n!=\n%s" % (
            kind, res, edit_pts)
    obj.convert_mapper(viewer.get_coordmap('data'))
    res = np.asarray(obj.get_edit_points(viewer), dtype=float)
    assert np.allclose(res, edit_pts, rtol=0, atol=0.01), \
        "converted back to data coordinates, it is as it was"


def test_interactive_draw_in_sky_coords():
    viewer, canvas, wcs = make_viewer('galactic')
    canvas.enable_draw(True)
    canvas.set_drawtype('circle', color='cyan', coord='sky')
    canvas.draw_start(canvas, None, 100., 100., viewer)
    canvas.draw_motion(canvas, None, 105., 100., viewer)
    canvas.draw_stop(canvas, None, 110., 100., viewer)
    obj = canvas.get_objects()[0]
    assert obj.coord == 'sky', "the circle is drawn in 'sky' coordinates"
    assert np.allclose(obj.get_data_points()[0], (100., 100.), rtol=0,
                       atol=1e-6), "centered where the drag starts"
    assert obj.radius == pytest.approx(10 * 0.001, rel=1e-3), \
        "with a radius of the drag on the sky: %s" % (obj.radius,)


def test_non_astropy_wcs_raises():
    wcs = common.BaseWCS(logger)
    with pytest.raises(common.WCSError, match="astropy"):
        wcs.skycoord_to_datapt(CENTER)
    with pytest.raises(common.WCSError, match="astropy"):
        wcs.datapt_to_skycoord([(0., 0.)])


def test_convert_mapper_to_another_frame_keeps_the_circle():
    # in a frame rotated against the image (Galactic on an ICRS image), the
    # circle keeps its center and radius (the edit point of its radius is
    # along the Galactic longitude)
    viewer, canvas, wcs = make_viewer('icrs')
    obj = B.CircleP((100., 100.), 10.)
    canvas.add(obj)
    obj.convert_mapper(coordmap.SkyMapper(viewer, frame='galactic'))
    assert obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "the circle is in Galactic coordinates"
    ctr, edge = np.asarray(obj.get_edit_points(viewer), dtype=float)
    assert np.allclose(ctr, (100., 100.), rtol=0, atol=1e-6), \
        "with the same center: %s" % (ctr,)
    assert np.hypot(*(edge - ctr)) == pytest.approx(10., abs=0.01), \
        "and radius: %s" % (np.hypot(*(edge - ctr)),)


@pytest.mark.parametrize('image_frame', ['icrs', 'galactic'])
def test_sky_region_is_placed_in_its_frame(image_frame):
    # a region in sky coordinates is placed where it is, whatever the frames
    # of the region and of the image are (they were taken to be the same)
    regions = pytest.importorskip('regions')
    from ginga.util import ap_region
    viewer, canvas, wcs = make_viewer(image_frame)
    center = offset(CENTER, 20., -10.).galactic
    r = regions.CircleSkyRegion(center=center, radius=5. * u.arcsec)
    obj = ap_region.astropy_region_to_ginga_canvas_object(r)
    canvas.add(obj)
    assert obj.coord == 'sky' and \
        obj.crdmap.frame.is_equivalent_frame(Galactic()), \
        "the circle is in 'sky' coordinates in the frame of the region"
    exp = r.to_pixel(wcs)
    res = obj.get_data_points()[0]
    assert np.allclose(res, (exp.center.x, exp.center.y), rtol=0,
                       atol=1e-6), \
        "it is at the position of the region: %s != %s" % (
            res, (exp.center.x, exp.center.y))
    assert obj.radius == pytest.approx(5. / 3600), \
        "with its radius in degrees"

    # exported in another frame, the region is at the same position
    r2 = ap_region.ginga_canvas_object_to_astropy_region(obj, frame='icrs')
    assert isinstance(r2, regions.CircleSkyRegion), "the region is in sky"
    assert r2.center.is_equivalent_frame(ICRS()), "in the frame asked for"
    assert r2.center.separation(center.icrs).arcsec == pytest.approx(
        0., abs=1e-6), "at its position"
    assert r2.radius.to_value(u.arcsec) == pytest.approx(5.), \
        "with its radius"


def test_sky_polygon_line_regions_keep_the_frame():
    regions = pytest.importorskip('regions')
    from ginga.util import ap_region
    viewer, canvas, wcs = make_viewer('icrs')
    verts = SkyCoord([150.0, 150.02, 150.01], [30.0, 30.0, 30.02],
                     unit='deg', frame=FK4(equinox='B1950'))
    for r in (regions.PolygonSkyRegion(vertices=verts),
              regions.LineSkyRegion(start=verts[0], end=verts[1].galactic)):
        obj = ap_region.astropy_region_to_ginga_canvas_object(r)
        canvas.add(obj)
        assert obj.crdmap.frame.is_equivalent_frame(FK4(equinox='B1950')), \
            "the %s is in the frame of the region (of its first point)" % (
                obj.kind)
        exp = to_pixel(SkyCoord(verts[:len(obj.points)]), wcs)
        assert np.allclose(obj.get_data_points(), exp, rtol=0, atol=1e-6), \
            "and its points are at their positions"


def test_skycoord_on_a_cube():
    # an image with a third (spectral) world axis
    hdr = fits.Header()
    hdr.update(CTYPE1='RA---TAN', CTYPE2='DEC--TAN', CTYPE3='FREQ',
               CRVAL1=150., CRVAL2=30., CRVAL3=1.4e9, CRPIX1=50.5,
               CRPIX2=50.5, CRPIX3=1., CDELT1=-0.001, CDELT2=0.001,
               CDELT3=1e6, CUNIT1='deg', CUNIT2='deg', CUNIT3='Hz')
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(np.zeros((4, 100, 100), dtype=np.float32),
                                   header=hdr), naxispath=[2])
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    canvas = DrawingCanvas()
    canvas.set_surface(viewer)
    viewer.get_canvas().add(canvas)
    coord = SkyCoord(150.01, 30.02, unit='deg').galactic
    obj = B.PointP(coord, Angle('2 arcsec'), coord='sky')
    canvas.add(obj)
    exp = to_pixel(coord, WCS(hdr).celestial)
    assert np.allclose(obj.get_data_points(), exp, rtol=0, atol=1e-6), \
        "a SkyCoord is at its position on a plane of a cube"
    res = obj.get_skycoords(frame='icrs')
    assert res[0].separation(coord.icrs).arcsec == pytest.approx(0., abs=1e-6), \
        "and its sky coordinates come back"


@pytest.mark.parametrize('coord', [None, 'data', 'cartesian'])
def test_numbers_are_not_checked(coord):
    # the points of an object that is not in 'sky' or 'wcs' coordinates are
    # used as they are given: there are no checks of them for astropy values
    pts = [(float(i), float(i % 7)) for i in range(100)]
    kwdargs = dict(coord=coord)
    assert mixins.sky_points(pts, kwdargs) is pts, \
        "the points are returned as they are"
    assert kwdargs == dict(coord=coord), "and the arguments are unchanged"
    val = 3. * u.arcsec
    assert mixins.angle_value(val, kwdargs) is val, \
        "a size is returned as it is too"


def test_polygon_from_numbers_takes_no_time():
    # (a check of each point for astropy values took most of the time that
    # making a polygon from a list of many points took)
    import timeit
    pts = [(float(i), float(i % 7)) for i in range(10000)]
    t = min(timeit.repeat(lambda: B.Polygon(pts), number=10, repeat=3)) / 10
    assert t < 0.0005, \
        "a polygon is made from a list of 10000 points in less than 0.5 ms " \
        "(it took %.3f ms)" % (t * 1e3)


def test_plain_classes_with_angles():
    # the classes that take separate X and Y take angles in 'sky'
    # coordinates (in ICRS, or sky_frame) and in 'wcs' coordinates (in the
    # frame of the image)
    viewer, canvas, wcs = make_viewer('fk4')
    star = offset(CENTER, 10., 5.)
    obj = dc.Circle(Angle(star.ra.to_string(unit=u.hourangle), u.hourangle),
                    Angle(star.dec.to_string(unit=u.deg), u.deg),
                    Angle('5 arcsec'), coord='sky')
    canvas.add(obj)
    assert obj.coord == 'sky' and \
        obj.crdmap.frame.is_equivalent_frame(ICRS()), \
        "a circle from angles is in 'sky' coordinates in ICRS"
    assert np.allclose(obj.get_data_points(), to_pixel(star, wcs), rtol=0,
                       atol=1e-3), "at its position on an FK4 image"
    assert obj.radius == pytest.approx(5. / 3600), "with its radius"

    gal = star.galactic
    obj = dc.Point(Longitude(gal.l), Latitude(gal.b), 2 * u.arcsec,
                   coord='sky', sky_frame='galactic')
    canvas.add(obj)
    assert np.allclose(obj.get_data_points(), to_pixel(star, wcs), rtol=0,
                       atol=1e-6), "angles in another frame given by sky_frame"

    fk4 = star.transform_to(FK4(equinox='B1950'))
    obj = dc.Line(fk4.ra, fk4.dec, fk4.ra + 0.01 * u.deg, fk4.dec,
                  coord='wcs')
    canvas.add(obj)
    assert obj.coord == 'wcs', "angles in 'wcs' coordinates stay in them"
    assert np.allclose(obj.get_data_points()[0], to_pixel(star, wcs)[0],
                       rtol=0, atol=1e-6), \
        "in the frame of the image (FK4)"

    verts = [(150. * u.deg, 30. * u.deg), (Angle('10h00m07.2s'), 30. * u.deg),
             (150.02 * u.deg, Angle('30d01m12s'))]
    obj = dc.Polygon(verts, coord='sky')
    canvas.add(obj)
    exp = to_pixel(SkyCoord([150., 150.03, 150.02], [30., 30., 30.02],
                            unit='deg'), wcs)
    assert np.allclose(obj.get_data_points(), exp, rtol=0, atol=1e-6), \
        "a polygon from a list of angle pairs has its vertices at them"
    viewer.redraw_now(whence=0)


def image_corner_args(kind, star):
    """The point and keyword arguments of an image object in sky or wcs
    coordinates (an FK4 image's), with its corner at `star`."""
    gal = star.galactic
    fk4 = star.transform_to(FK4(equinox='B1950'))
    return {
        'skycoord': (gal, dict(coord='sky')),
        'angles': ((star.ra, star.dec), dict(coord='sky')),
        'numbers': ((gal.l.deg, gal.b.deg),
                    dict(coord='sky', sky_frame='galactic')),
        'wcs angles': ((fk4.ra, fk4.dec), dict(coord='wcs')),
    }[kind]


@pytest.mark.parametrize('kind', ['skycoord', 'angles', 'numbers',
                                  'wcs angles'])
@pytest.mark.parametrize('cls', ['image', 'normimage'])
def test_image_corner_in_sky_coords(cls, kind):
    # the corner of an image object is placed in 'sky' or 'wcs'
    # coordinates; its size is in data pixels (it is not reprojected)
    from ginga.canvas.types.image import ImageP, NormImageP
    from ginga.RGBImage import RGBImage
    viewer, canvas, wcs = make_viewer('fk4')
    star = offset(CENTER, -20., 10.)
    pt, kwdargs = image_corner_args(kind, star)
    if cls == 'image':
        red = np.zeros((10, 10, 3), dtype=np.uint8)
        red[..., 0] = 250
        obj = ImageP(pt, RGBImage(data_np=red), scale_x=2., scale_y=2.,
                     **kwdargs)
    else:
        img = AstroImage(data_np=np.full((10, 10), 1000.), logger=logger)
        obj = NormImageP(pt, img, scale_x=2., scale_y=2., **kwdargs)
    canvas.add(obj)
    assert obj.coord == kwdargs['coord'], \
        "the %s is in %s coordinates" % (cls, kwdargs['coord'])
    x1, y1, x2, y2 = obj.get_llur()
    corner = to_pixel(star, wcs)[0] - 0.5
    assert np.allclose((x1, y1), corner, rtol=0, atol=1e-6), \
        "its corner is at the position: %s != %s" % ((x1, y1), corner)
    assert (x2 - x1, y2 - y1) == pytest.approx((20., 20.)), \
        "and it is 10 by 10 pixels scaled by 2 in data pixels"

    if cls == 'image':
        # the image is drawn there
        viewer.redraw_now(whence=0)
        arr = viewer.getwin_array(order='RGB')
        cx, cy = viewer.get_canvas_xy((x1 + x2) * 0.5, (y1 + y2) * 0.5)
        assert tuple(arr[int(cy), int(cx)]) == (250, 0, 0), \
            "the image is drawn at its position"
        cx, cy = viewer.get_canvas_xy(x1 - 3., y1 - 3.)
        assert tuple(arr[int(cy), int(cx)]) == (0, 0, 0), \
            "and not outside of it"


def test_image_with_skycoord_needs_sky_coords():
    from ginga.canvas.types.image import ImageP
    from ginga.RGBImage import RGBImage
    img = RGBImage(data_np=np.zeros((10, 10, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="are for an object in coord='sky'"):
        ImageP(CENTER, img)


def make_rotated_viewer(ra, dec, rot):
    """A viewer of an ICRS image centered on (ra, dec), whose WCS is rotated
    by `rot` degrees."""
    c, s = np.cos(np.radians(rot)), np.sin(np.radians(rot))
    hdr = fits.Header()
    hdr.update(CTYPE1='RA---TAN', CTYPE2='DEC--TAN', CRVAL1=ra, CRVAL2=dec,
               CRPIX1=100.5, CRPIX2=100.5, CD1_1=-0.001 * c, CD1_2=0.001 * s,
               CD2_1=0.001 * s, CD2_2=0.001 * c, RADESYS='ICRS')
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(
        np.arange(40000, dtype=np.float32).reshape(200, 200), header=hdr))
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    canvas = DrawingCanvas()
    canvas.set_surface(viewer)
    viewer.get_canvas().add(canvas)
    return viewer, canvas, WCS(hdr)


def drawn(viewer, obj, method):
    """The calls of renderer method `method` (e.g. 'draw_text') made in
    drawing `obj`."""
    cr_class = type(viewer.renderer.setup_cr(obj))
    calls = []
    orig = getattr(cr_class, method)
    setattr(cr_class, method,
            lambda self, *args, **kwdargs: calls.append(args))
    try:
        obj.draw(viewer)
    finally:
        setattr(cr_class, method, orig)
    return calls


@pytest.mark.parametrize('fmt', ['coords', 'value'])
@pytest.mark.parametrize('coord', ['wcs', 'sky'])
def test_crosshair_readout(coord, fmt):
    # the readout of a crosshair is of its point, in any coordinates (it
    # took its coordinates to be data coordinates)
    viewer, canvas, wcs = make_rotated_viewer(150., 60., 20.)
    data_pt = (60., 140.)
    sky = SkyCoord.from_pixel(*data_pt, wcs, origin=0)
    exp_obj = A.CrosshairP(data_pt, format=fmt)
    obj = A.CrosshairP((sky.ra.deg, sky.dec.deg), format=fmt, coord=coord)
    canvas.add(exp_obj)
    canvas.add(obj)
    exp = [args[2] for args in drawn(viewer, exp_obj, 'draw_text')]
    res = [args[2] for args in drawn(viewer, obj, 'draw_text')]
    assert res == exp, \
        "a crosshair in %s coordinates reads out its point: %s != %s" % (
            coord, res, exp)


def line_check(viewer, line, center):
    """The distance of `center` (canvas pixels) from `line`, and its
    length."""
    x1, y1, x2, y2 = np.asarray(line, dtype=float)[:4]
    cx, cy = center
    length = np.hypot(x2 - x1, y2 - y1)
    dist = abs((x2 - x1) * (y1 - cy) - (x1 - cx) * (y2 - y1)) / length
    return dist, length


@pytest.mark.parametrize('ra, rot', [(150., 0.), (0.01, 0.), (0.01, 30.),
                                     (359.99, -40.)])
def test_crosshair_lines(ra, rot):
    # the lines of a crosshair in 'sky' coordinates go through its point,
    # along the RA and Dec there, across the window, also when the RAs in
    # the window wrap around through 0 (they were drawn between the lowest
    # and highest RA in the window, which then were both in it)
    viewer, canvas, wcs = make_rotated_viewer(ra, 30., rot)
    data_pt = (90., 110.)
    sky = SkyCoord.from_pixel(*data_pt, wcs, origin=0)
    obj = A.CrosshairP(sky, coord='sky', text='x')
    canvas.add(obj)
    lines = [args[:4] for args in drawn(viewer, obj, 'draw_line')]
    assert len(lines) == 2, "the crosshair draws two lines"
    center = viewer.get_canvas_xy(*data_pt)
    wd, ht = viewer.get_window_size()
    for line in lines:
        dist, length = line_check(viewer, line, center)
        assert dist < 1.0, \
            "each line goes through the point: %s from %s" % (line, center)
        assert length > np.hypot(wd, ht), \
            "and across the window: %s" % (line,)
    # along the RA and Dec at the point (in data coordinates)
    ends = obj.get_line_points(viewer)
    for (x1, y1), (x2, y2), off in ((ends[0], ends[1], (1., 0.)),
                                    (ends[2], ends[3], (0., 1.))):
        sky2 = sky.spherical_offsets_by(off[0] * u.arcsec, off[1] * u.arcsec)
        dx, dy = np.subtract(sky2.to_pixel(wcs, origin=0), data_pt)
        exp = np.degrees(np.arctan2(dy, dx)) % 180.
        res = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180.
        assert min(abs(res - exp), 180. - abs(res - exp)) < 0.01, \
            "the line is along the %s: %.3f != %.3f" % (
                'RA' if off[0] else 'Dec', res, exp)


def test_crosshair_lines_in_data_coords():
    viewer, canvas, wcs = make_rotated_viewer(150., 30., 30.)
    obj = A.CrosshairP((90., 110.), text='x')
    canvas.add(obj)
    (hx1, hy1, hx2, hy2), (vx1, vy1, vx2, vy2) = [
        args[:4] for args in drawn(viewer, obj, 'draw_line')]
    cx, cy = viewer.get_canvas_xy(90., 110.)
    assert hy1 == hy2 == pytest.approx(cy, abs=1) and \
        vx1 == vx2 == pytest.approx(cx, abs=1), \
        "in data coordinates, the lines are horizontal and vertical " \
        "through the point"


def test_annulus_rings_keep_the_frame():
    viewer, canvas, wcs = make_viewer('icrs')
    obj = A.AnnulusP(offset(CENTER, 10., 5.).galactic, 5 * u.arcsec,
                     width=2 * u.arcsec, coord='sky')
    canvas.add(obj)
    obj.convert_mapper(coordmap.SkyMapper(viewer, 'fk5'))
    obj.sync_state()
    exp = obj.get_skycoords()[0]
    for ring in obj.objects:
        assert common.get_sky_frame(ring.sky_frame).is_equivalent_frame(
            FK5()), "the rings have the frame of the annulus: %r" % (
                ring.sky_frame,)
        res = ring.get_skycoords()[0]
        assert res.is_equivalent_frame(FK5()) and \
            res.separation(exp).arcsec == pytest.approx(0., abs=1e-8), \
            "and its sky coordinates"
