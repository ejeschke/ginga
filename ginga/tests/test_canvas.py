"""
Tests of Ginga canvas objects.

"""
import pytest
import logging

import numpy as np

from ginga.pilw.ImageViewPil import CanvasView
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.AstroImage import AstroImage
from ginga.misc.Bunch import Bunch


class TestCanvas:

    def setup_class(self):
        self.logger = logging.getLogger("TestCanvas")
        self.viewer = CanvasView(logger=self.logger)
        self.dc = get_canvas_types()
        self.canvas = self.dc.DrawingCanvas()
        # NOTE: canvas needs to be added to a viewer otherwise lots
        # of operations do not work!
        # add our canvas to the viewer's default canvas
        self.viewer.get_canvas().add(self.canvas)

    def test_add_to_canvas(self):
        """Test adding an object to a canvas."""
        o = self.dc.Line(10, 10, -200, -300)
        self.canvas.add(o)
        assert o in self.canvas

    def test_delete_from_canvas(self):
        """Test deleting an object from a canvas."""
        o = self.dc.Line(10, 10, -200, -300)
        self.canvas.add(o)
        assert o in self.canvas
        self.canvas.delete_object(o)
        assert o not in self.canvas

    def test_delete_from_empty_canvas(self):
        """Test deleting an object that does not exist on a canvas."""
        o = self.dc.Line(10, 10, -200, -300)
        with pytest.raises(ValueError) as e:
            self.canvas.delete_object(o)

    def test_clear_canvas(self):
        """Test clearing a canvas."""
        o = self.dc.Line(10, 10, -200, -300)
        self.canvas.add(o)
        o2 = self.dc.Line(-10, -10, 200, 300)
        self.canvas.add(o2)
        self.canvas.delete_all_objects()
        assert o not in self.canvas
        assert o2 not in self.canvas

    def test_copy_simple(self):
        """Test copying a simple object on a canvas."""
        r = self.dc.Rectangle(10, 20, 110, 210)
        self.canvas.add(r)
        r2 = r.copy()
        assert isinstance(r2, self.dc.Rectangle)
        assert r2 is not r

    def test_copy_compound(self):
        """Test copying a compound object on a canvas."""
        a = self.dc.Annulus(100, 200, 10, width=5, atype='circle')
        self.canvas.add(a)
        a2 = a.copy()
        assert isinstance(a2, self.dc.Annulus)
        assert a2 is not a
        # check that children are copied as well, and not shared
        for o1, o2 in zip(a.get_objects(), a2.get_objects()):
            assert o1 is not o2

    def test_move_delta_pt(self):
        """Test moving an object by a delta."""
        o = self.dc.Box(50, 60, 100, 200)
        self.canvas.add(o)
        assert tuple(o.get_center_pt()) == (50, 60)
        o.move_delta_pt((-10, 15))
        assert tuple(o.get_center_pt()) == (40, 75)

    def _setup_color_test(self, obj):
        img = AstroImage(data_np=np.zeros((100, 100), dtype=int))
        self.viewer.set_image(img)
        self.canvas.add(obj)
        mask = img.get_shape_mask(obj)
        data = img.get_data()
        data[mask] = 1
        return np.sum(data)

    def test_color_object_circle(self):
        """Test coloring a circle."""
        res = self._setup_color_test(self.dc.Circle(49.5, 49.5, 12.0))
        assert res == 448

    def test_color_object_box(self):
        """Test coloring a box."""
        res = self._setup_color_test(self.dc.Box(49.5, 49.5, 12.0, 14.0))
        assert res == 672

    def test_color_object_ellipse(self):
        """Test coloring an ellipse."""
        res = self._setup_color_test(self.dc.Ellipse(49.5, 49.5, 12.0, 30.0))
        assert res == 1136

    def test_color_object_line(self):
        """Test coloring a line."""
        res = self._setup_color_test(self.dc.Line(10.0, 10.0, 88.0, 63.0))
        assert res == 196

    def _setup_cutout_test(self, obj):
        img = AstroImage(data_np=np.zeros((100, 100), dtype=int))
        self.viewer.set_image(img)
        self.canvas.add(obj)
        data = img.cutout_shape(obj)
        return data

    def test_cutout_object_circle(self):
        """Test cutting out a circle."""
        data = self._setup_cutout_test(self.dc.Circle(49.5, 49.5, 12.0))
        assert data.shape == (25, 25)
        assert np.ma.count_masked(data) == 177

    def test_cutout_object_box(self):
        """Test cutting out a box."""
        data = self._setup_cutout_test(self.dc.Box(49.5, 49.5, 12.0, 14.0))
        assert data.shape == (29, 25)
        assert np.ma.count_masked(data) == 53

    def test_cutout_object_ellipse(self):
        """Test cutting out an ellipse."""
        data = self._setup_cutout_test(self.dc.Ellipse(49.5, 49.5, 12.0, 30.0))
        assert data.shape == (61, 25)
        assert np.ma.count_masked(data) == 389


def test_pil_draws_fractional_line_widths():
    """PIL only takes whole-pixel line widths; canvas objects with a
    float linewidth (as plots use) must still draw."""
    viewer = CanvasView(logger=logging.getLogger("TestCanvas"))
    # configure() (not just set_window_size()) so a redraw composites
    viewer.configure(100, 100)
    dc = get_canvas_types()
    canvas = viewer.get_canvas()
    for obj in (dc.Line(10, 10, 90, 90, color='red', linewidth=2.0),
                dc.Path([(10, 90), (50, 10), (90, 90)], color='green',
                        linewidth=1.6),
                dc.Circle(50, 50, 20, color='blue', linewidth=2.5),
                dc.Polygon([(20, 20), (80, 20), (50, 80)], color='yellow',
                           linewidth=1.5)):
        obj.coord = 'window'
        canvas.add(obj, redraw=False)
    viewer.redraw_now(whence=0)
    arr = viewer.renderer.get_surface_as_array('RGB')
    # the red line got drawn
    assert np.any(np.all(arr == (255, 0, 0), axis=-1))


class TestTextEdit:
    """The box and control points for editing a text fit the text as
    drawn, not the nominal box of Text.get_llur()."""

    def setup_method(self):
        self.viewer = CanvasView(logger=logging.getLogger("TestTextEdit"))
        self.viewer.configure(600, 400)
        self.viewer.set_pan(500.0, 500.0)
        self.dc = get_canvas_types()
        self.canvas = self.dc.DrawingCanvas()
        self.viewer.get_canvas().add(self.canvas)

    def _text(self, **kwargs):
        obj = self.dc.Text(400, 480, text='Ginga', fontsize=64, **kwargs)
        self.canvas.add(obj)
        return obj

    def test_edit_llur_fits_text(self):
        obj = self._text()
        wd, ascent, descent = obj._get_text_metrics(self.viewer)
        x1, y1, x2, y2 = obj.get_edit_llur(self.viewer)
        # at scale 1 a data unit is a pixel; the text extends right of
        # the anchor and from below its baseline (descent) to above it
        assert x1 == pytest.approx(400)
        assert x2 - x1 == pytest.approx(wd, abs=1)
        assert y2 - y1 == pytest.approx(ascent + descent, abs=1)
        assert y1 < 480 < y2
        # much bigger than the nominal box (40 x 40) of get_llur()
        assert x2 - x1 > 100
        assert obj.get_llur() == (380, 460, 420, 500)

    def test_edit_llur_rotated(self):
        obj = self._text()
        x1, y1, x2, y2 = obj.get_edit_llur(self.viewer)
        obj.rot_deg = 90.0
        rx1, ry1, rx2, ry2 = obj.get_edit_llur(self.viewer)
        # turned a quarter turn about the anchor: the width becomes the
        # height
        assert rx2 - rx1 == pytest.approx(y2 - y1, abs=1)
        assert ry2 - ry1 == pytest.approx(x2 - x1, abs=1)
        assert ry1 == pytest.approx(480, abs=1)

    def test_edit_points_outside_text(self):
        obj = self._text()
        x1, y1, x2, y2 = obj.get_edit_llur(self.viewer)
        move_pt, scale_pt, rotate_pt = obj.get_edit_points(self.viewer)
        assert tuple(move_pt) == (400, 480)
        # scale point off the lower left corner, rotate point off the
        # upper right one
        assert scale_pt[0] < x1 and scale_pt[1] < y1
        assert rotate_pt[0] > x2 and rotate_pt[1] > y2

    def _drag(self, obj, x, y, dx):
        # press, move and release in edit mode, with `obj` selected
        self.canvas.enable_edit(True)
        self.canvas.set_surface(self.viewer)
        self.canvas.set_draw_mode('edit')
        self.canvas.edit_select(obj)
        event = Bunch(modifiers=set())
        self.canvas.edit_start(self.canvas, event, x, y, self.viewer)
        self.canvas.edit_motion(self.canvas, event, x + dx, y, self.viewer)
        self.canvas.edit_stop(self.canvas, event, x + dx, y, self.viewer)

    def test_drag_on_text_moves_it(self):
        obj = self._text()
        # near the right end of the text, far outside get_llur()'s box
        self._drag(obj, 550, 500, 50)
        assert (obj.x, obj.y) == (450, 480)
        assert self.canvas.is_selected(obj)

    def test_click_off_text_does_not_move_it(self):
        obj = self._text()
        # left of the anchor: inside get_llur()'s box, but not the text
        self._drag(obj, 390, 470, 50)
        assert (obj.x, obj.y) == (400, 480)
        assert not self.canvas.is_selected(obj)

    def test_edit_llur_default(self):
        obj = self.dc.Box(500, 500, 100, 50)
        self.canvas.add(obj)
        assert obj.get_edit_llur(self.viewer) == obj.get_llur()


# shapes given points with a Z coordinate, (2D, 3D) pairs
def _shapes_2d_3d(z):
    import ginga.canvas.types.basic as B
    import ginga.canvas.types.astro as A
    P2 = [(-60, -40), (-20, 60), (40, 50), (60, -30)]
    P3 = [(x, y, z) for x, y in P2]
    return {
        'polygon': (B.Polygon(P2), B.Polygon(P3)),
        'path': (B.Path(P2), B.Path(P3)),
        'beziercurve': (B.BezierCurve(P2), B.BezierCurve(P3)),
        'line': (B.LineP((-50, 0), (50, 10), arrow='both'),
                 B.LineP((-50, 0, z), (50, 10, z), arrow='both')),
        'rectangle': (B.RectangleP((-50, -30), (50, 30)),
                      B.RectangleP((-50, -30, z), (50, 30, z))),
        'righttriangle': (B.RightTriangleP((-50, -30), (50, 30)),
                          B.RightTriangleP((-50, -30, z), (50, 30, z))),
        'circle': (B.CircleP((0, 0), 40), B.CircleP((0, 0, z), 40)),
        'ellipse': (B.EllipseP((0, 0), (40, 20), rot_deg=30),
                    B.EllipseP((0, 0, z), (40, 20), rot_deg=30)),
        'box': (B.BoxP((0, 0), (40, 20), rot_deg=20),
                B.BoxP((0, 0, z), (40, 20), rot_deg=20)),
        'squarebox': (B.SquareBoxP((0, 0), 40), B.SquareBoxP((0, 0, z), 40)),
        'triangle': (B.TriangleP((0, 0), (20, 30)),
                     B.TriangleP((0, 0, z), (20, 30))),
        'point': (B.PointP((0, 0), 20, style='plus'),
                  B.PointP((0, 0, z), 20, style='plus')),
        'point_circle': (B.PointP((0, 0), 20, style='circle'),
                         B.PointP((0, 0, z), 20, style='circle')),
        'point_square': (B.PointP((0, 0), 20, style='square'),
                         B.PointP((0, 0, z), 20, style='square')),
        'text': (B.TextP((-30, 0), text='Hi', fontsize=20),
                 B.TextP((-30, 0, z), text='Hi', fontsize=20)),
        'ruler': (A.RulerP((-50, -50), (50, 50), units='pixels'),
                  A.RulerP((-50, -50, z), (50, 50, z), units='pixels')),
        'crosshair': (A.CrosshairP((0, 0)), A.CrosshairP((0, 0, z))),
        'annulus': (A.AnnulusP((0, 0), 30, width=10),
                    A.AnnulusP((0, 0, z), 30, width=10)),
    }


@pytest.mark.parametrize('kind', sorted(_shapes_2d_3d(50.0).keys()))
def test_shape_with_z_draws_as_without_in_2d(kind):
    """A 2D renderer ignores Z coordinates: a shape whose points have one
    draws (without error) exactly as the same shape without."""
    viewer = CanvasView(logger=logging.getLogger("TestCanvas3D"))
    viewer.configure(160, 160)
    canvas = viewer.get_canvas()
    errors = []
    viewer.logger.error = lambda *args, **kwargs: errors.append(args)
    arrs = []
    for obj in _shapes_2d_3d(50.0)[kind]:
        obj.color = 'yellow'
        canvas.delete_all_objects()
        canvas.add(obj)
        viewer.redraw_now(whence=0)
        arrs.append(viewer.renderer.get_surface_as_array('RGB').copy())
    assert errors == []
    assert np.any(arrs[0] > 0)
    assert np.array_equal(arrs[0], arrs[1])


@pytest.mark.parametrize('kind', ['line', 'rectangle', 'righttriangle', 'box',
                                  'squarebox', 'triangle', 'ellipse'])
def test_shape_points_for_drawing_have_z(kind):
    obj2, obj3 = _shapes_2d_3d(50.0)[kind]
    viewer = CanvasView(logger=logging.getLogger("TestCanvas3D"))
    viewer.get_canvas().add(obj3)
    # get_points() itself stays 2D (for containment tests etc.); the
    # points for drawing have the Z coordinate
    assert np.asarray(obj3.get_points()).shape[1] == 2
    pts = np.asarray(obj3.get_points(with_z=True))
    assert pts.shape[1] == 3
    assert np.all(pts[:, 2] == 50.0)


def test_rectangle_z_follows_x():
    import ginga.canvas.types.basic as B
    obj = B.RectangleP((-50, -30, 10.0), (50, 30, 90.0))
    viewer = CanvasView(logger=logging.getLogger("TestCanvas3D"))
    viewer.get_canvas().add(obj)
    pts = np.asarray(obj.get_points(with_z=True))
    # corners at x1 have z1, those at x2 have z2
    assert list(pts[:, 2]) == [10.0, 90.0, 90.0, 10.0]
    assert list(pts[:, 0]) == [-50, 50, 50, -50]


class TestSquare:
    """Square takes x1, y1, x2, y2 (like Rectangle); SquareP takes the
    corners as (x, y) tuples (like RectangleP)."""

    def setup_method(self):
        import ginga.canvas.types.basic as B
        self.B = B

    def test_square_takes_coordinates(self):
        obj = self.B.Square(10, 20, 60, 70, color='cyan', fill=True)
        assert (obj.x1, obj.y1, obj.x2, obj.y2) == (10, 20, 60, 70)
        assert obj.color == 'cyan' and obj.fill
        assert obj.kind == 'rectangle'

    def test_squarep_takes_points(self):
        obj = self.B.SquareP((10, 20), (60, 70))
        assert (obj.x1, obj.y1, obj.x2, obj.y2) == (10, 20, 60, 70)
        assert not isinstance(obj, self.B.Square)
        assert isinstance(obj, self.B.RectangleP)

    def test_square_points_is_deprecated(self):
        with pytest.warns(DeprecationWarning, match="Square.pt1, pt2."):
            obj = self.B.Square((10, 20), (60, 70), color='cyan')
        assert (obj.x1, obj.y1, obj.x2, obj.y2) == (10, 20, 60, 70)
        assert obj.color == 'cyan'

    def test_square_missing_corner(self):
        with pytest.raises(TypeError):
            self.B.Square(10, 20, 60)

    def test_square_is_registered(self):
        dc = get_canvas_types()
        assert dc.Square is self.B.Square
        assert dc['square'] is self.B.Square

    @pytest.mark.parametrize('cls_name', ['Square', 'SquareP'])
    def test_square_idraw_keeps_it_square(self, cls_name):
        cls = getattr(self.B, cls_name)
        cxt = Bunch(start_x=100.0, start_y=100.0, x=140.0, y=30.0,
                    drawparams=dict(color='cyan'))
        obj = cls.idraw(None, cxt)
        assert type(obj) is cls
        assert (obj.x1, obj.y1) == (100.0, 100.0)
        # the larger of the two sides, in the direction drawn
        assert (obj.x2, obj.y2) == (170.0, 30.0)
        assert obj.color == 'cyan'


class TestDrawColors:
    """What color objects are drawn in, depending on `color`, `fill` and
    `fillcolor`."""

    def setup_method(self):
        import ginga.canvas.types.basic as B
        import ginga.canvas.types.astro as A
        self.B, self.A = B, A
        self.errors = []
        self.viewer = CanvasView(logger=logging.getLogger("TestDrawColors"))
        self.viewer.logger.error = lambda *args, **kw: self.errors.append(args)
        self.viewer.configure(260, 200)
        self.viewer.set_bg(0.0, 0.6, 0.0)

    def colors(self, obj):
        """Draw only `obj`; returns the (undiluted) colors drawn."""
        canvas = self.viewer.get_canvas()
        canvas.delete_all_objects()
        canvas.add(obj)
        self.viewer.redraw_now(whence=0)
        assert self.errors == []
        arr = self.viewer.renderer.get_surface_as_array('RGB')
        names = dict(red=(255, 0, 0), cyan=(0, 255, 255), black=(0, 0, 0),
                     white=(255, 255, 255))
        return {name for name, rgb in names.items()
                if np.any(np.all(arr == rgb, axis=-1))}

    def text(self, **kwargs):
        return self.B.Text(-110, -20, text='HHH', fontsize=50, **kwargs)

    def test_text_is_filled_with_color(self):
        obj = self.text(color='red')
        assert obj.fill and obj.fillcolor is None
        assert self.colors(obj) == {'red'}

    def test_text_fill_follows_color(self):
        obj = self.text(color='red')
        obj.color = 'cyan'
        assert self.colors(obj) == {'cyan'}

    def test_text_fillcolor(self):
        obj = self.text(color='cyan', fillcolor='red')
        assert self.colors(obj) == {'red'}
        obj.linewidth = 3
        assert self.colors(obj) == {'red', 'cyan'}

    @pytest.mark.parametrize('rot_deg', [0.0, 90.0])
    def test_text_not_filled(self, rot_deg):
        # this renderer can't draw only an outline: it draws the text solid,
        # in the color of the outline
        obj = self.text(color='red', fill=False, linewidth=2, rot_deg=rot_deg)
        assert self.colors(obj) == {'red'}
        # no fill and no outline
        obj.linewidth = 0
        assert self.colors(obj) == set()

    def test_shape_fill_is_separate(self):
        Rectangle = self.B.Rectangle
        pts = (-50, -30, 50, 30)
        obj = Rectangle(*pts, color='red', fillcolor='cyan')
        assert not obj.fill
        assert self.colors(obj) == {'red'}
        obj.fill = True
        assert self.colors(obj) == {'red', 'cyan'}

    def test_color_none_is_black(self):
        B, A = self.B, self.A
        pts = (-50, -30, 50, 30)
        for obj in (self.text(color=None),
                    B.Rectangle(*pts, color=None),
                    B.Rectangle(*pts, color=None, fill=True),
                    B.Rectangle(*pts, color=None, drawdims=True),
                    B.Rectangle(*pts, color=None, showcap=True),
                    B.Line(*pts, color=None, arrow='both'),
                    A.Ruler(*pts, color=None, color2=None, units='pixels'),
                    A.Compass(0, 0, 50, color=None, ctype='pixel')):
            assert self.colors(obj) == {'black'}, obj.kind

    def test_ruler_without_color2(self):
        obj = self.A.Ruler(-50, -30, 50, 30, color='red', color2=None,
                           units='pixels')
        assert self.colors(obj) == {'red'}


def test_get_text_paint():
    """Which of a fill and a line a renderer that can draw text in only one
    color uses."""
    viewer = CanvasView(logger=logging.getLogger("TestDrawColors"))
    viewer.configure(20, 20)
    cr = viewer.renderer.setup_cr(None)
    fill, line = cr.get_fill('red'), cr.get_line('cyan', linewidth=1)
    assert cr.get_text_paint(fill, line) is fill
    assert cr.get_text_paint(None, line) is line
    assert cr.get_text_paint(cr.get_fill(None), line) is line
    assert cr.get_text_paint(None, cr.get_line('cyan', linewidth=0)) is None
    assert cr.get_text_paint(None, None) is None


def test_wcsaxes_hide_labels():
    """Hiding the labels of a WCS grid leaves only its lines, and the
    opacity of the grid applies to its labels."""
    import ginga.canvas.types.astro as A
    viewer = CanvasView(logger=logging.getLogger("TestWCSAxes"))
    viewer.configure(400, 400)
    viewer.set_bg(0, 0, 0)
    img = AstroImage(logger=viewer.logger)
    img.set_data(np.zeros((400, 400)))
    img.update_keywords(dict(
        NAXIS=2, NAXIS1=400, NAXIS2=400, CTYPE1='RA---TAN', CTYPE2='DEC--TAN',
        CRVAL1=150.0, CRVAL2=20.0, CRPIX1=200.0, CRPIX2=200.0,
        CD1_1=-1e-3, CD1_2=0.0, CD2_1=0.0, CD2_2=1e-3,
        CUNIT1='deg', CUNIT2='deg', RADESYS='ICRS', EQUINOX=2000.0))
    viewer.set_image(img)
    viewer.cut_levels(0, 1)
    axes = A.WCSAxes(color='cyan', fontsize=12, alpha=0.5)
    viewer.get_canvas().add(axes)

    def draw():
        viewer.redraw_now(whence=0)
        return viewer.renderer.get_surface_as_array('RGB').copy()

    shown = draw()
    labels = [obj for obj in axes.objects if obj.kind == 'text']
    assert len(labels) > 0
    assert all(obj.alpha == obj.fillalpha == 0.5 for obj in labels)

    axes.show_label = False
    axes.sync_state()
    hidden = draw()
    assert not np.array_equal(hidden, shown)

    axes.show_label = True
    axes.sync_state()
    assert np.array_equal(draw(), shown)

    # hiding them is the same as not having them
    axes.objects = [obj for obj in axes.objects if obj.kind != 'text']
    assert np.array_equal(draw(), hidden)
