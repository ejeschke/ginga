#
# basic.py -- classes for basic shapes drawn on ginga canvases.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import math
import warnings

import numpy as np

from ginga.canvas.CanvasObject import (CanvasObjectBase, _bool, _color,
                                       Point as XPoint, MovePoint, ScalePoint,
                                       EditPoint,
                                       register_canvas_types,
                                       colors_plus_none, coord_names,
                                       color_or_black)
from ginga import trcalc
from ginga.misc.ParamSet import Param
from ginga.util import bezier

from .mixins import (draw_offset, sky_points, float_points, angle_value,
                     OnePointMixin, TwoPointMixin, OnePointOneRadiusMixin,
                     OnePointTwoRadiusMixin, PolygonMixin)


#
#   ==== BASIC CLASSES FOR GRAPHICS OBJECTS ====
#
def circle_cpoints(cx, cy, cradius, cz, num_pts=360):
    """Points of a polygon approximating a circle in the plane Z=`cz`
    (for drawing a circle in 3D)."""
    theta = np.linspace(0.0, 2.0 * np.pi, num_pts, endpoint=False)
    return np.column_stack((cx + cradius * np.cos(theta),
                            cy + cradius * np.sin(theta),
                            np.full(num_pts, cz)))


class TextP(OnePointMixin, CanvasObjectBase):
    """Draws text on a DrawingCanvas.

    Parameters are:
    x, y: 0-based coordinates in the data space
    text: the text to draw
    Optional parameters for fontsize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of lower left of text"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of lower left of text"),
            Param(name='text', type=str, default='EDIT ME',
                  description="Text to display"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='fontsize', type=float, default=None,
                  min=2, max=144,
                  description="Font size of text (default: vary by scale)"),
            Param(name='fontsize_min', type=float, default=6.0,
                  min=2, max=144,
                  description="Minimum font size of text (if not fixed)"),
            Param(name='fontsize_max', type=float, default=None,
                  min=2, max=144,
                  description="Maximum font size of text (if not fixed)"),
            Param(name='fontscale', type=_bool,
                  default=False, valid=[False, True],
                  description="Scale font with scale of viewer"),
            Param(name='linewidth', type=int, default=0,
                  min=0, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of text"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of text"),
            Param(name='fill', type=_bool,
                  default=True, valid=[False, True],
                  description="Fill the background"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='bgcolor',
                  valid=colors_plus_none, type=_color, default='white',
                  description="Color of text background"),
            Param(name='bgalpha', type=float, default=0.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of text background"),
            Param(name='bordercolor',
                  valid=colors_plus_none, type=_color, default='black',
                  description="Color of text border"),
            Param(name='borderlinewidth', type=int, default=0,
                  min=0, max=20, widget='spinbutton', incr=1,
                  description="Width of border"),
            Param(name='borderpadding', type=int, default=4,
                  min=0, max=20, widget='spinbutton', incr=1,
                  description="Padding from text to border"),
            Param(name='borderalpha', type=float, default=0.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of text border"),
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation of text"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.start_x, cxt.start_y), **cxt.drawparams)

    def __init__(self, pt, text='EDIT ME',
                 font='Sans Serif', fontsize=None, fontscale=False,
                 fill=True, fontsize_min=6.0, fontsize_max=None,
                 color='yellow', alpha=1.0, fillcolor=None, fillalpha=1.0,
                 linewidth=0, rot_deg=0.0, bgcolor='white', bgalpha=0.0,
                 bordercolor='black', borderpadding=4,
                 borderlinewidth=0, borderalpha=0.0, showcap=False, **kwdargs):
        self.kind = 'text'
        points = float_points([pt], kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        super(TextP, self).__init__(points=points, color=color, alpha=alpha,
                                    fillcolor=fillcolor, fillalpha=fillalpha,
                                    fill=fill, font=font, fontsize=fontsize,
                                    fontscale=fontscale, linewidth=linewidth,
                                    fontsize_min=fontsize_min,
                                    fontsize_max=fontsize_max,
                                    text=text, rot_deg=rot_deg,
                                    bgcolor=bgcolor, bgalpha=bgalpha,
                                    bordercolor=bordercolor,
                                    borderpadding=borderpadding,
                                    borderlinewidth=borderlinewidth,
                                    borderalpha=borderalpha,
                                    showcap=showcap, **kwdargs)
        OnePointMixin.__init__(self)

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        elif i == 1:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.fontsize = detail.fontsize * scalef
        elif i == 2:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rot_deg = math.fmod(self.rot_deg + delta_deg, 360.0)
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def scale_by_factors(self, factors):
        fontsize = 10.0 if self.fontsize is None else self.fontsize
        self.fontsize = fontsize * factors[0]

    def rotate_by_deg(self, thetas):
        self.rot_deg += thetas[0]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        fontsize = self.fontsize
        if fontsize is None:
            fontsize = 10.0
        detail.fontsize = fontsize
        detail.rot_deg = self.rot_deg

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        return [move_pt,
                scale_pt,
                rotate_pt,
                ]

    def select_contains_pt(self, viewer, pt):
        x1, y1, x2, y2 = self._get_unrotated_text_llur(viewer)
        # rotate point back to non-rotated cartesian alignment for test
        x, y = trcalc.rotate_pt(pt[0], pt[1], -self.rot_deg,
                                xoff=x1, yoff=y1)

        return (min(x1, x2) <= x and x <= max(x1, x2) and
                min(y1, y2) <= y and y <= max(y1, y2))

    def _get_text_metrics(self, viewer):
        """Return (width, ascent, descent) of our text, in pixels.

        The text is anchored at its baseline, so it occupies `ascent` pixels
        above the anchor and `descent` pixels below it (see the note on the
        anchor convention in `ginga.canvas.render`).
        """
        cr = viewer.renderer.setup_cr(self)
        cr.set_font_from_shape(self)
        return cr.text_metrics(self.text)

    def _get_unrotated_text_llur(self, viewer):
        # convert coordinate to data point and then pixel pt
        x1, y1 = self.get_data_points()[0][:2]
        cx1, cy1 = viewer.tform['data_to_native'].to_((x1, y1))
        # width and height of text define bbox.  The anchor is on the
        # baseline, so the box reaches `descent` px past it on the near side
        # and `ascent` px on the far side.
        wd_px, ascent, descent = self._get_text_metrics(viewer)
        cx1, cy1 = cx1, cy1 + descent
        cx2, cy2 = cx1 + wd_px, cy1 - (ascent + descent)
        # convert back to data points and construct bbox
        x1, y1 = viewer.tform['data_to_native'].from_((cx1, cy1))
        x2, y2 = viewer.tform['data_to_native'].from_((cx2, cy2))
        x1, y1, x2, y2 = self.swapxy(x1, y1, x2, y2)
        return (x1, y1, x2, y2)

    def get_edit_llur(self, viewer):
        # the extent of the text as drawn in `viewer` (its size is in
        # pixels), rotated with it about the anchor
        x1, y1, x2, y2 = self._get_unrotated_text_llur(viewer)
        corners = np.array([(x1, y1), (x1, y2), (x2, y2), (x2, y1)])
        if self.rot_deg != 0.0:
            corners = trcalc.rotate_coord(corners, [self.rot_deg],
                                          self.get_center_pt())
        a, b = trcalc.get_bounds(corners)
        return (a[0], a[1], b[0], b[1])

    def get_llur(self):
        # without a viewer the size of the text isn't known: a nominal
        # box around the anchor (see get_edit_llur)
        x, y = self.get_data_points()[0][:2]
        r = 20
        (x1, y1), (x2, y2) = (x - r, y - r), (x + r, y + r)
        return self.swapxy(x1, y1, x2, y2)

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=False, fill=False, font=True)

        x, y = self.get_data_points()[0][:2]
        cx, cy = viewer.get_canvas_xy(x, y)

        # draw background/border
        if self.borderalpha + self.bgalpha > 0.0:
            # NOTE: the text is anchored on its *baseline*, so the box has
            # to be built from baseline-relative metrics.  Using the bare
            # text height (as if the anchor were the bottom of the text)
            # clips the descenders -- "g", "p", "y" -- and leaves a matching
            # gap at the top.  The ink bbox hugs the glyphs actually in this
            # string, which is what `borderpadding` promises: exactly that
            # many pixels between the text and the border on every side.
            x0, y0, x1, y1 = cr.text_ink_bbox(self.text)
            pad = self.borderpadding
            # The background/border is a fixed pixel-size box around the text.
            # Build it in *window* coordinates around the text's window anchor
            # and map to the renderer's native space via 'window_to_native'
            # (as the mode indicator and color bar do).  Building it directly
            # in native space (anchor + pixel offsets) makes the box scale with
            # zoom under a 3D camera, since native is then the scene space.
            wx, wy = viewer.tform['data_to_window'].to_(
                np.asarray([(x, y)], dtype=float))[0][:2]
            lft, rgt = wx + x0 - pad, wx + x1 + pad
            top, bot = wy + y0 - pad, wy + y1 + pad
            bbox = np.array([(lft, bot), (rgt, bot),
                             (rgt, top), (lft, top)])
            x_arr, y_arr = bbox.T
            xa, ya = trcalc.rotate_pt(x_arr, y_arr, -self.rot_deg,
                                      xoff=wx, yoff=wy)
            cpoints = viewer.tform['window_to_native'].to_(
                np.array((xa, ya)).T)
            cr.set_line(self.bordercolor, alpha=self.borderalpha,
                        linewidth=self.borderlinewidth)
            cr.set_fill(self.bgcolor, alpha=self.bgalpha)
            cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        cr.initialize_from_shape(self, line=True, fill=True, font=False)
        cr.draw_text(cx, cy, self.text, rot_deg=self.rot_deg,
                     font=cr.font, fill=cr.fill, line=cr.line)


class Text(TextP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.start_x, cxt.start_y, **cxt.drawparams)

    def __init__(self, x, y, text='EDIT ME',
                 font='Sans Serif', fontsize=None, fontscale=False,
                 fontsize_min=6.0, fontsize_max=None, fill=True,
                 color='yellow', alpha=1.0, fillcolor=None, fillalpha=1.0,
                 linewidth=0, rot_deg=0.0, bgcolor='white', bgalpha=0.0,
                 bordercolor='black', borderpadding=4,
                 borderlinewidth=0, borderalpha=0.0, showcap=False, **kwdargs):
        TextP.__init__(self, (x, y), text=text, color=color, alpha=alpha,
                       fill=fill, fillcolor=fillcolor, fillalpha=fillalpha,
                       font=font, fontsize=fontsize, fontscale=fontscale,
                       fontsize_min=fontsize_min, fontsize_max=fontsize_max,
                       linewidth=linewidth, rot_deg=rot_deg,
                       bgcolor=bgcolor, bgalpha=bgalpha,
                       bordercolor=bordercolor, borderpadding=borderpadding,
                       borderlinewidth=borderlinewidth,
                       borderalpha=borderalpha,
                       showcap=showcap, **kwdargs)


class Polygon(PolygonMixin, CanvasObjectBase):
    """Draws a polygon on a DrawingCanvas.
    Parameters are:
    List of (x, y) points in the polygon.  The last one is assumed to
    be connected to the first.
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            ## Param(name='points', type=list, default=[], argpos=0,
            ##       description="points making up polygon"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        points = list(cxt.points)
        points.append(XPoint(cxt.x, cxt.y))
        if len(points) < 3:
            # we need at least 3 points for a polygon, so
            # revert to a line if we haven't got enough
            klass = canvas.get_draw_class('line')
            return klass(cxt.start_x, cxt.start_y, cxt.x, cxt.y,
                         **cxt.drawparams)
        else:
            return cls(points, **cxt.drawparams)

    def __init__(self, points, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0,
                 fillalpha=1.0, **kwdargs):
        self.kind = 'polygon'

        points = sky_points(points, kwdargs)

        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, alpha=alpha,
                                  fill=fill, fillcolor=fillcolor,
                                  fillalpha=fillalpha, **kwdargs)
        PolygonMixin.__init__(self)

        assert len(points) > 2, ValueError("Polygons need at least 3 points")

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)

        cpoints = self.get_cpoints(viewer)

        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class Path(PolygonMixin, CanvasObjectBase):
    """Draws a path on a DrawingCanvas.
    Parameters are:
    List of (x, y) points in the polygon.
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            ## Param(name='points', type=list, default=[], argpos=0,
            ##       description="points making up polygon"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        points = list(cxt.points)
        points.append((cxt.x, cxt.y))
        return cls(points, **cxt.drawparams)

    def __init__(self, points, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 alpha=1.0, **kwdargs):
        self.kind = 'path'

        points = sky_points(points, kwdargs)

        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, alpha=alpha,
                                  **kwdargs)
        PolygonMixin.__init__(self)

    def contains_pts_path(self, points, path_points, radius=1.0):
        # This code is split out of contains_pts() so that it can
        # be called from BezierCurve with a different set of path
        # points.
        if len(points) == 0:
            return np.array([], dtype=bool)
        if len(path_points) == 0:
            return np.asarray([False] * len(points))
        p_start = path_points[0]
        points = np.asarray(points)
        contains = None
        for ppt in path_points[1:]:
            p_stop = ppt
            res = self.point_within_line(points, p_start, p_stop, radius)
            if contains is None:
                contains = res
            else:
                contains = np.logical_or(contains, res)
            p_start = p_stop
        return contains

    def contains_pts(self, points, radius=1.0):
        return self.contains_pts_path(points, self.points, radius=radius)

    def select_contains_path(self, viewer, path_points, pt):
        # This code is split out so that it can be called from
        # BezierCurve with a different set of points
        p_start = path_points[0]
        for point in path_points[1:]:
            p_stop = point
            if self.within_line(viewer, pt, p_start, p_stop, self.cap_radius):
                return True
            p_start = p_stop
        return False

    def select_contains_pt(self, viewer, pt):
        path_points = self.get_data_points()
        return self.select_contains_path(viewer, path_points, pt)

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer)

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True)
        cr.draw_path(cpoints, line=cr.line)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class FreePolygon(Polygon):

    @classmethod
    def idraw(cls, canvas, cxt):
        cxt.points.append((cxt.x, cxt.y))
        points = list(cxt.points)
        return cls(points, **cxt.drawparams)


class FreePath(Path):

    @classmethod
    def idraw(cls, canvas, cxt):
        cxt.points.append((cxt.x, cxt.y))
        points = list(cxt.points)
        return cls(points, **cxt.drawparams)


class BezierCurve(Path):
    """Draws a Bezier Curve on a DrawingCanvas.
    Parameters are:
    List of (x, y) points in the curve.
    Optional parameters for linesize, color, etc.

    TODO: need to implement contains_pt(), which means figuring out whether a
    point lies on a bezier curve.
        See http://polymathprogrammer.com/2012/04/03/does-point-lie-on-bezier-curve/
    """

    @classmethod
    def idraw(cls, canvas, cxt):
        points = list(cxt.points)
        points.append((cxt.x, cxt.y))
        return cls(points, **cxt.drawparams)

    def __init__(self, points, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 alpha=1.0, **kwdargs):
        self.kind = 'beziercurve'

        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, alpha=alpha,
                                  **kwdargs)
        PolygonMixin.__init__(self)

    def get_points_on_curve(self, image):
        # NOTE: image parameter not currently used but preserved for
        # future use
        points = list(self.get_data_points())
        if len(points) < 4:
            # we don't have enough points to make a bezier curve
            # so just return the points we have
            return points
        # use maximum dimension of image to estimate a reasonable number
        # of intermediate points
        #steps = max(*image.get_size())
        steps = bezier.bezier_steps
        return list(bezier.get_4pt_bezier(steps, points))

    def select_contains_pt(self, viewer, pt):
        image = viewer.get_image()
        path_points = self.get_points_on_curve(image)
        return self.select_contains_path(viewer, path_points, pt)

    # TODO: this probably belongs somewhere else
    def get_pixels_on_curve(self, image, getvalues=True):
        data = image.get_data()
        wd, ht = image.get_size()
        if getvalues:
            res = [data[int(y), int(x)]
                   if 0 <= x < wd and 0 <= y < ht else np.nan
                   for x, y in self.get_points_on_curve(image)]
        else:
            res = [(int(x), int(y))
                   if 0 <= x < wd and 0 <= y < ht else np.nan
                   for x, y in self.get_points_on_curve(image)]
        return res

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer)

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True)
        if len(cpoints) < 4:
            # until we have 4 points, we cannot draw a quadradic bezier curve
            cr.draw_path(cpoints, line=cr.line)
        else:
            if hasattr(cr, 'draw_bezier_curve'):
                cr.draw_bezier_curve(cpoints, line=cr.line)

            else:
                # No Bezier support in this backend, so calculate intermediate
                # points and draw a path
                #steps = max(*viewer.get_window_size())
                steps = bezier.bezier_steps
                ipoints = list(bezier.get_4pt_bezier(steps, cpoints))
                cr.draw_path(ipoints, line=cr.line)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class BoxP(OnePointTwoRadiusMixin, CanvasObjectBase):
    """Draws a box on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    xradius, yradius: radii based on the number of pixels in data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='xradius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="X radius of object"),
            Param(name='yradius', type=float, default=1.0, argpos=3,
                  min=0.0,
                  description="Y radius of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation about center of object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), (xradius, yradius),
                   **cxt.drawparams)

    def __init__(self, pt, radii, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        xradius, yradius = radii[:2]
        points = float_points([pt], kwdargs)
        xradius = angle_value(xradius, kwdargs)
        yradius = angle_value(yradius, kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  alpha=alpha, fillalpha=fillalpha,
                                  xradius=xradius, yradius=yradius,
                                  rot_deg=rot_deg,
                                  **kwdargs)
        OnePointTwoRadiusMixin.__init__(self)
        self.kind = 'box'

    def get_points(self, with_z=False):
        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (-self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (-self.xradius, self.yradius)),
                  )
        if with_z:
            # in the plane of the center, if it has a Z coordinate
            points = self.add_z(points, self.get_point_z())
        points = self.get_data_points(points=points)
        return points

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        points = self.get_points()
        if len(points) == 0:
            return np.asarray([False] * len(pts))
        x_arr, y_arr = np.asarray(pts).T

        x1, y1 = points[0]
        x2, y2 = points[2]

        # rotate points back to non-rotated cartesian alignment for test
        xd, yd = self.crdmap.to_data((self.x, self.y))
        xa, ya = trcalc.rotate_pt(x_arr, y_arr, -self.rot_deg,
                                  xoff=xd, yoff=yd)

        contains = np.logical_and(
            np.logical_and(min(x1, x2) <= xa, xa <= max(x1, x2)),
            np.logical_and(min(y1, y2) <= ya, ya <= max(y1, y2)))
        return contains

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer, points=self.get_points(with_z=True))

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class Box(BoxP):

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, xradius, yradius,
                   **cxt.drawparams)

    def __init__(self, x, y, xradius, yradius, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        BoxP.__init__(self, (x, y), (xradius, yradius), color=color,
                      linewidth=linewidth, showcap=showcap,
                      linestyle=linestyle,
                      fill=fill, fillcolor=fillcolor,
                      alpha=alpha, fillalpha=fillalpha,
                      rot_deg=rot_deg,
                      **kwdargs)


class SquareBoxP(OnePointOneRadiusMixin, CanvasObjectBase):
    """Draws a square box on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    radius: radius based on the number of pixels in data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='radius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="radius of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation about center of object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = max(np.abs(draw_offset(cxt)))
        return cls((cxt.start_x, cxt.start_y), radius, **cxt.drawparams)

    def __init__(self, pt, radius, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        points = float_points([pt], kwdargs)
        radius = angle_value(radius, kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  alpha=alpha, fillalpha=fillalpha,
                                  radius=radius, rot_deg=rot_deg,
                                  **kwdargs)
        OnePointOneRadiusMixin.__init__(self)
        self.kind = 'squarebox'

    def get_points(self, with_z=False):
        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (-self.radius, -self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius, -self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius, self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (-self.radius, self.radius)))
        if with_z:
            # in the plane of the center, if it has a Z coordinate
            points = self.add_z(points, self.get_point_z())
        points = self.get_data_points(points=points)
        return points

    def rotate_by_deg(self, thetas):
        new_rot = np.fmod(self.rot_deg + thetas[0], 360.0)
        self.rot_deg = new_rot
        return new_rot

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T

        points = self.get_points()
        if len(points) == 0:
            return np.asarray([False] * len(pts))
        x1, y1 = points[0]
        x2, y2 = points[2]

        # rotate point back to cartesian alignment for test
        xd, yd = self.crdmap.to_data((self.x, self.y))
        xa, ya = trcalc.rotate_pt(x_arr, y_arr, -self.rot_deg,
                                  xoff=xd, yoff=yd)

        contains = np.logical_and(
            np.logical_and(min(x1, x2) <= xa, xa <= max(x1, x2)),
            np.logical_and(min(y1, y2) <= ya, ya <= max(y1, y2)))
        return contains

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.set_point_by_index(i, pt)
        elif i == 1:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.radius = detail.radius * scalef
        elif i == 2:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rotate_by_deg([delta_deg])
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        points = self.get_data_points(points=(
            self.crdmap.offset_pt((self.x, self.y),
                                  (self.radius, self.radius)),
        ))
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        return [move_pt,
                ScalePoint(*points[0]),
                rotate_pt,
                ]

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer, points=self.get_points(with_z=True))

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class SquareBox(SquareBoxP):

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = max(np.abs(draw_offset(cxt)))
        return cls(cxt.start_x, cxt.start_y, radius, **cxt.drawparams)

    def __init__(self, x, y, radius, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        SquareBoxP.__init__(self, (x, y), radius, color=color,
                            linewidth=linewidth, showcap=showcap,
                            linestyle=linestyle,
                            fill=fill, fillcolor=fillcolor,
                            alpha=alpha, fillalpha=fillalpha,
                            rot_deg=rot_deg, **kwdargs)


class EllipseP(OnePointTwoRadiusMixin, CanvasObjectBase):
    """Draws an ellipse on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    xradius, yradius: radii based on the number of pixels in data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='xradius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="X radius of object"),
            Param(name='yradius', type=float, default=1.0, argpos=3,
                  min=0.0,
                  description="Y radius of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation about center of object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), (xradius, yradius),
                   **cxt.drawparams)

    def __init__(self, pt, radii, color='yellow',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        xradius, yradius = radii
        points = float_points([pt], kwdargs)
        xradius = angle_value(xradius, kwdargs)
        yradius = angle_value(yradius, kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  alpha=alpha, fillalpha=fillalpha,
                                  xradius=xradius, yradius=yradius,
                                  rot_deg=rot_deg, **kwdargs)
        OnePointTwoRadiusMixin.__init__(self)
        self.kind = 'ellipse'

    def get_points(self, with_z=False):
        points = ((self.x, self.y),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, 0)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (0, self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, self.yradius)),
                  )
        if with_z:
            # in the plane of the center, if it has a Z coordinate
            points = self.add_z(points, self.get_point_z())
        points = self.get_data_points(points=points)
        return points

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x_arr, y_arr = (x_arr.astype(float, copy=False),
                        y_arr.astype(float, copy=False))

        points = self.get_points()
        if len(points) == 0:
            return np.asarray([False] * len(pts))
        # rotate point back to cartesian alignment for test
        xd, yd = points[0]
        xa, ya = trcalc.rotate_pt(x_arr, y_arr, -self.rot_deg,
                                  xoff=xd, yoff=yd)

        # need to recalculate radius in case of wcs coords
        x2, y2 = points[3]
        xradius = max(x2, xd) - min(x2, xd)
        yradius = max(y2, yd) - min(y2, yd)

        # See http://math.stackexchange.com/questions/76457/check-if-a-point-is-within-an-ellipse
        res = (((xa - xd) ** 2) / xradius ** 2 +
               ((ya - yd) ** 2) / yradius ** 2)
        contains = (res <= 1.0)
        return contains

    def get_wdht(self):
        # See http://stackoverflow.com/questions/87734/how-do-you-calculate-the-axis-aligned-bounding-box-of-an-ellipse
        theta = np.radians(self.rot_deg)
        sin_theta = np.sin(theta)
        cos_theta = np.cos(theta)

        # need to recalculate radius in case of wcs coords
        points = self.get_points()
        x, y = points[0]
        xradius = abs(points[1][0] - x)
        yradius = abs(points[2][1] - y)

        a = xradius * cos_theta
        b = yradius * sin_theta
        c = xradius * sin_theta
        d = yradius * cos_theta
        wd = np.sqrt(a ** 2.0 + b ** 2.0) * 2.
        ht = np.sqrt(c ** 2.0 + d ** 2.0) * 2.

        return (points, (wd, ht))

    def get_llur(self):
        points, dims = self.get_wdht()
        x, y = points[0]
        wd, ht = dims

        x1, y1 = x - wd * 0.5, y + ht * 0.5
        x2, y2 = x1 + wd, y1 - ht
        return self.swapxy(x1, y1, x2, y2)

    def get_bezier_pts(self, points, rot_deg=None):
        x, y = points[0][:2]
        xradius = abs(points[1][0] - x)
        yradius = abs(points[2][1] - y)

        pts = np.asarray(bezier.get_bezier_ellipse(x, y, xradius, yradius))
        if rot_deg is not None:
            # specified a rotation for the points
            pts = trcalc.rotate_coord(pts, [rot_deg], (x, y))

        # in the plane of the center, if it has a Z coordinate
        if len(points[0]) > 2:
            pts = self.add_z(pts, points[0][2])
        return pts

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        # an ellipse in 3D is drawn as a polygon, which keeps the Z
        # coordinates
        is_3d = self.is_3d(viewer)

        if hasattr(cr, 'draw_ellipse') and not is_3d:
            # <- backend can draw rotated ellipses
            cpoints = self.get_cpoints(viewer,
                                       points=self.get_edit_points(viewer))
            cx, cy = cpoints[0]
            cxradius = abs(cpoints[1][0] - cx)
            cyradius = abs(cpoints[2][1] - cy)
            cr.draw_ellipse(cx, cy, cxradius, cyradius, self.rot_deg,
                            line=cr.line, fill=cr.fill)

        elif hasattr(cr, 'draw_ellipse_bezier') and not is_3d:
            # <- backend can draw Bezier curves
            points = self.get_bezier_pts(self.get_points(with_z=True))
            cp = self.get_cpoints(viewer, points=points)
            cr.draw_ellipse_bezier(cp, line=cr.line, fill=cr.fill)

        else:
            # <- backend can draw polygons
            points = self.get_bezier_pts(self.get_points(with_z=True))
            cp = self.get_cpoints(viewer, points=points)
            num_pts = bezier.bezier_steps
            cp = bezier.get_bezier(num_pts, cp)
            cr.draw_polygon(cp, line=cr.line, fill=cr.fill)

        if self.showcap:
            cpoints = self.get_cpoints(viewer)
            self.draw_caps(cr, self.cap, cpoints)


class Ellipse(EllipseP):

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, xradius, yradius,
                   **cxt.drawparams)

    def __init__(self, x, y, xradius, yradius, color='yellow',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        EllipseP.__init__(self, (x, y), (xradius, yradius), color=color,
                          linewidth=linewidth, showcap=showcap,
                          linestyle=linestyle,
                          fill=fill, fillcolor=fillcolor,
                          alpha=alpha, fillalpha=fillalpha,
                          rot_deg=rot_deg, **kwdargs)


class TriangleP(OnePointTwoRadiusMixin, CanvasObjectBase):
    """Draws a triangle on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    xradius, yradius: radii based on the number of pixels in data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='xradius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="X radius of object"),
            Param(name='yradius', type=float, default=1.0, argpos=3,
                  min=0.0,
                  description="Y radius of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation about center of object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), (xradius, yradius),
                   **cxt.drawparams)

    def __init__(self, pt, radii, color='pink',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        self.kind = 'triangle'
        xradius, yradius = radii[:2]
        points = float_points([pt], kwdargs)
        xradius = angle_value(xradius, kwdargs)
        yradius = angle_value(yradius, kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, alpha=alpha,
                                  fill=fill, fillcolor=fillcolor,
                                  fillalpha=fillalpha,
                                  xradius=xradius, yradius=yradius,
                                  rot_deg=rot_deg, **kwdargs)
        OnePointTwoRadiusMixin.__init__(self)

    def get_points(self, with_z=False):
        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (-2 * self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (2 * self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (0, self.yradius)),
                  )
        if with_z:
            # in the plane of the center, if it has a Z coordinate
            points = self.add_z(points, self.get_point_z())
        points = self.get_data_points(points=points)
        return points

    def get_llur(self):
        xd, yd = self.crdmap.to_data((self.x, self.y))
        points = np.asarray(self.get_points(), dtype=float)

        mpts = trcalc.rotate_coord(points, [self.rot_deg], [xd, yd])
        t_ = mpts.T

        x1, y1 = t_[0].min(), t_[1].min()
        x2, y2 = t_[0].max(), t_[1].max()
        return (x1, y1, x2, y2)

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x_arr, y_arr = (x_arr.astype(float, copy=False),
                        y_arr.astype(float, copy=False))
        # is this the same as self.x, self.y ?
        xd, yd = self.get_center_pt()
        # rotate point back to cartesian alignment for test
        xa, ya = trcalc.rotate_pt(x_arr, y_arr, -self.rot_deg,
                                  xoff=xd, yoff=yd)

        (x1, y1), (x2, y2), (x3, y3) = self.get_points()

        # barycentric coordinate test
        denominator = float((y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3))
        a = ((y2 - y3) * (xa - x3) + (x3 - x2) * (ya - y3)) / denominator
        b = ((y3 - y1) * (xa - x3) + (x1 - x3) * (ya - y3)) / denominator
        c = 1.0 - a - b

        #tf = (0.0 <= a <= 1.0 and 0.0 <= b <= 1.0 and 0.0 <= c <= 1.0)
        contains = np.logical_and(
            np.logical_and(0.0 <= a, a <= 1.0),
            np.logical_and(np.logical_and(0.0 <= b, b <= 1.0),
                           np.logical_and(0.0 <= c, c <= 1.0)))
        return contains

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer, points=self.get_points(with_z=True))

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class Triangle(TriangleP):

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, xradius, yradius,
                   **cxt.drawparams)

    def __init__(self, x, y, xradius, yradius, color='pink',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 rot_deg=0.0, **kwdargs):
        TriangleP.__init__(self, (x, y), (xradius, yradius), color=color,
                           linewidth=linewidth, showcap=showcap,
                           linestyle=linestyle, alpha=alpha,
                           fill=fill, fillcolor=fillcolor,
                           fillalpha=fillalpha,
                           rot_deg=rot_deg, **kwdargs)


class CircleP(OnePointOneRadiusMixin, CanvasObjectBase):
    """Draws a circle on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    radius: radius based on the number of pixels in data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='radius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="Radius of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), radius, **cxt.drawparams)

    def __init__(self, pt, radius, color='yellow',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 **kwdargs):
        points = float_points([pt], kwdargs)
        radius = angle_value(radius, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  alpha=alpha, fillalpha=fillalpha,
                                  radius=radius, **kwdargs)
        OnePointOneRadiusMixin.__init__(self)
        self.kind = 'circle'

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x_arr, y_arr = (x_arr.astype(float, copy=False),
                        y_arr.astype(float, copy=False))

        xd, yd = self.crdmap.to_data((self.x, self.y))

        # need to recalculate radius in case of wcs coords
        points = self.get_data_points(points=(
            self.crdmap.offset_pt((self.x, self.y), (self.radius, 0)),
            self.crdmap.offset_pt((self.x, self.y), (0, self.radius)),
        ))
        (x2, y2), (x3, y3) = points
        xradius = max(x2, xd) - min(x2, xd)
        yradius = max(y3, yd) - min(y3, yd)

        # See http://math.stackexchange.com/questions/76457/check-if-a-point-is-within-an-ellipse
        res = (((x_arr - xd) ** 2) / xradius ** 2 +
               ((y_arr - yd) ** 2) / yradius ** 2)
        contains = (res <= 1.0)
        return contains

    def get_edit_points(self, viewer):
        points = self.get_data_points(points=(
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y), (self.radius, 0)),
        ))
        return [MovePoint(*points[0]),
                ScalePoint(*points[1]),
                ]

    def get_llur(self):
        points = self.get_data_points(points=(
            self.crdmap.offset_pt((self.x, self.y),
                                  (-self.radius, -self.radius)),
            self.crdmap.offset_pt((self.x, self.y),
                                  (self.radius, self.radius)),
        ))
        (x1, y1), (x2, y2) = points
        return self.swapxy(x1, y1, x2, y2)

    def draw(self, viewer):
        z = self.get_point_z() if self.is_3d(viewer) else None
        points = self.get_data_points(points=self.add_z((
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y), (0, self.radius)),
        ), z))
        cpoints = self.get_cpoints(viewer, points=points)
        cx, cy, cradius = self.calc_radius(viewer,
                                           cpoints[0][:2], cpoints[1][:2])
        # in 3D, drawn in the plane of its center
        cz = None if z is None else cpoints[0][2]
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        if cz is None:
            cr.draw_circle(cx, cy, cradius, line=cr.line, fill=cr.fill)
        else:
            # as a polygon, which keeps the Z coordinate
            cr.draw_polygon(circle_cpoints(cx, cy, cradius, cz),
                            line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, ((cx, cy), ))


class Circle(CircleP):

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, radius, **cxt.drawparams)

    def __init__(self, x, y, radius, color='yellow',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 **kwdargs):
        CircleP.__init__(self, (x, y), radius, color=color,
                         linewidth=linewidth, showcap=showcap,
                         linestyle=linestyle,
                         fill=fill, fillcolor=fillcolor,
                         alpha=alpha, fillalpha=fillalpha,
                         **kwdargs)


class PointP(OnePointOneRadiusMixin, CanvasObjectBase):
    """Draws a point on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
    radius: radius based on the number of pixels in data space
    Optional parameters for linesize, color, style, etc.
    Currently the only styles are 'cross' and 'plus'.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x', type=float, default=0.0, argpos=0,
                  description="X coordinate of center of object"),
            Param(name='y', type=float, default=0.0, argpos=1,
                  description="Y coordinate of center of object"),
            Param(name='radius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="Radius of object"),
            Param(name='style', type=str, default='cross',
                  valid=['cross', 'plus', 'circle', 'square', 'diamond',
                         'hexagon', 'downtriangle', 'uptriangle'],
                  description="Style of point (default 'cross')"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = max(np.abs(draw_offset(cxt)))
        return cls((cxt.start_x, cxt.start_y), radius, **cxt.drawparams)

    def __init__(self, pt, radius, style='cross', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0, showcap=False,
                 **kwdargs):
        self.kind = 'point'
        points = float_points([pt], kwdargs)
        radius = angle_value(radius, kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, alpha=alpha,
                                  linestyle=linestyle, radius=radius,
                                  showcap=showcap, style=style,
                                  **kwdargs)
        OnePointOneRadiusMixin.__init__(self)

    def contains_pts(self, pts, radius=1.0):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        points = np.asarray(pts)
        pt = self.crdmap.to_data((self.x, self.y))
        contains = self.point_within_radius(points, pt, radius)
        return contains

    def select_contains_pt(self, viewer, pt):
        p0 = self.get_data_points()[0]
        scale = viewer.get_scale_max()
        return self.within_radius(viewer, pt, p0, self.radius * scale)

    def get_edit_points(self, viewer):
        points = self.get_data_points(points=[(self.x, self.y)])
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        return [MovePoint(*points[0]), scale_pt]

    def draw(self, viewer):
        z = self.get_point_z() if self.is_3d(viewer) else None
        points = self.get_data_points(points=self.add_z((
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y), (0, self.radius)),
        ), z))
        cpoints = self.get_cpoints(viewer, points=points)
        cx, cy, cradius = self.calc_radius(viewer,
                                           cpoints[0][:2], cpoints[1][:2])
        # in 3D, drawn in the plane of its center
        cz = None if z is None else cpoints[0][2]

        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)

        cx1, cy1 = cx - cradius, cy - cradius
        cx2, cy2 = cx + cradius, cy + cradius

        # in 3D, lines and circles are drawn as paths and polygons, which
        # keep the Z coordinate
        def draw_line(cx1, cy1, cx2, cy2):
            if cz is None:
                cr.draw_line(cx1, cy1, cx2, cy2, line=cr.line)
            else:
                cr.draw_path(self.add_z(((cx1, cy1), (cx2, cy2)), cz),
                             line=cr.line)

        def draw_polygon(cpts):
            cr.draw_polygon(self.add_z(cpts, cz), line=cr.line, fill=cr.fill)

        if self.style == 'cross':
            draw_line(cx1, cy1, cx2, cy2)
            draw_line(cx1, cy2, cx2, cy1)

        elif self.style == 'plus':
            draw_line(cx1, cy, cx2, cy)
            draw_line(cx, cy1, cx, cy2)

        elif self.style == 'circle':
            if cz is None:
                cr.draw_circle(cx, cy, cradius, line=cr.line, fill=cr.fill)
            else:
                draw_polygon(circle_cpoints(cx, cy, cradius, cz))

        elif self.style == 'square':
            draw_polygon([(cx1, cy1), (cx2, cy1), (cx2, cy2), (cx1, cy2)])

        elif self.style == 'diamond':
            draw_polygon([(cx, cy1), ((cx + cx2) * 0.5, cy),
                          (cx, cy2), ((cx1 + cx) * 0.5, cy)])

        elif self.style == 'hexagon':
            draw_polygon([(cx1, cy), ((cx1 + cx) * 0.5, cy2),
                          ((cx + cx2) * 0.5, cy2), (cx2, cy),
                          ((cx + cx2) * 0.5, cy1), ((cx1 + cx) * 0.5, cy1)])

        elif self.style == 'downtriangle':
            draw_polygon([(cx1, cy1), (cx2, cy1), (cx, cy2)])

        elif self.style == 'uptriangle':
            draw_polygon([(cx1, cy2), (cx2, cy2), (cx, cy1)])

        else:
            raise ValueError("Don't understand draw style '{}' of point".format(self.style))

        if self.showcap:
            self.draw_caps(cr, self.cap, ((cx, cy), ))


class Point(PointP):

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = max(np.abs(draw_offset(cxt)))
        return cls(cxt.start_x, cxt.start_y, radius, **cxt.drawparams)

    def __init__(self, x, y, radius, style='cross', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0, showcap=False,
                 **kwdargs):
        PointP.__init__(self, (x, y), radius, color=color,
                        linewidth=linewidth, alpha=alpha,
                        linestyle=linestyle, showcap=showcap, style=style,
                        **kwdargs)


class RectangleP(TwoPointMixin, CanvasObjectBase):
    """Draws a rectangle on a DrawingCanvas.
    Parameters are:
    x1, y1: 0-based coordinates of one corner in the data space
    x2, y2: 0-based coordinates of the opposing corner in the data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x1', type=float, default=0.0, argpos=0,
                  description="First X coordinate of object"),
            Param(name='y1', type=float, default=0.0, argpos=1,
                  description="First Y coordinate of object"),
            Param(name='x2', type=float, default=0.0, argpos=2,
                  description="Second X coordinate of object"),
            Param(name='y2', type=float, default=0.0, argpos=3,
                  description="Second Y coordinate of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='drawdims', type=_bool,
                  default=False, valid=[False, True],
                  description="Annotate with dimensions of object"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.start_x, cxt.start_y), (cxt.x, cxt.y), **cxt.drawparams)

    def __init__(self, pt1, pt2, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0,
                 drawdims=False, font='Sans Serif', fillalpha=1.0,
                 **kwdargs):
        self.kind = 'rectangle'
        points = float_points([pt1, pt2], kwdargs)

        CanvasObjectBase.__init__(self, points=points, color=color,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  alpha=alpha, fillalpha=fillalpha,
                                  drawdims=drawdims, font=font,
                                  **kwdargs)
        TwoPointMixin.__init__(self)

    def get_points(self, with_z=False):
        points = [(self.x1, self.y1), (self.x2, self.y1),
                  (self.x2, self.y2), (self.x1, self.y2)]
        # with Z coordinates, the corners at x1 have that of the first
        # point and those at x2 that of the second
        z1, z2 = self.get_point_z(0), self.get_point_z(1)
        if with_z and z1 is not None:
            points = self.add_z(points, (z1, z2, z2, z1))
        points = self.get_data_points(points=points)
        return points

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x1, y1, x2, y2 = self.get_llur()

        contains = np.logical_and(
            np.logical_and(x1 <= x_arr, x_arr <= x2),
            np.logical_and(y1 <= y_arr, y_arr <= y2))
        return contains

    # TO BE DEPRECATED?
    def move_point(self):
        return self.get_center_pt()

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)

        cpoints = self.get_cpoints(viewer, points=self.get_points(with_z=True))
        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.drawdims:
            fontsize = self.scale_font(viewer)
            cr.set_font(self.font, fontsize)
            cr.set_fill(color_or_black(self.color), alpha=self.alpha)

            # draw label on X dimension
            x, y = (self.x1 + self.x2) * 0.5, self.y2
            pts = self.get_data_points(points=[(x, y)])
            cpts = self.get_cpoints(viewer, points=pts)
            cx, cy = cpts[0][:2]
            cr.draw_text(cx, cy, "%f" % abs(self.x2 - self.x1),
                         font=cr.font, fill=cr.fill)

            # draw label on Y dimension
            x, y = self.x2, (self.y1 + self.y2) * 0.5
            pts = self.get_data_points(points=[(x, y)])
            cpts = self.get_cpoints(viewer, points=pts)
            cx, cy = cpts[0][:2]
            cr.draw_text(cx, cy, "%f" % abs(self.y2 - self.y1),
                         font=cr.font, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class Rectangle(RectangleP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.start_x, cxt.start_y, cxt.x, cxt.y, **cxt.drawparams)

    def __init__(self, x1, y1, x2, y2, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0,
                 drawdims=False, font='Sans Serif', fillalpha=1.0,
                 **kwdargs):
        RectangleP.__init__(self, (x1, y1), (x2, y2), color=color,
                            linewidth=linewidth, showcap=showcap,
                            linestyle=linestyle,
                            fill=fill, fillcolor=fillcolor,
                            alpha=alpha, fillalpha=fillalpha,
                            drawdims=drawdims, font=font,
                            **kwdargs)


class SquareP(RectangleP):
    """Draws a square on a DrawingCanvas.
    Parameters are:
    pt1: 0-based coordinates of one corner in the data space
    pt2: 0-based coordinates of the opposing corner in the data space
    Optional parameters for linesize, color, etc. (as for a rectangle)

    When drawn interactively, the second corner is kept on a diagonal of
    the first.  Once drawn, it is a rectangle (its ``kind`` is
    ``'rectangle'``), and is edited like one.
    """

    @classmethod
    def square_corners(cls, cxt):
        """The corners of a square drawn from the start of the drawing
        context `cxt` to its current position."""
        off_x, off_y = draw_offset(cxt)
        length = max(abs(off_x), abs(off_y))
        start = (cxt.start_x, cxt.start_y)
        offset = (np.sign(off_x) * length, np.sign(off_y) * length)
        crdmap = cxt.get('crdmap', None)
        if crdmap is None:
            return (start, tuple(np.add(start, offset)))
        return (start, tuple(crdmap.offset_pt(start, offset)))

    @classmethod
    def idraw(cls, canvas, cxt):
        pt1, pt2 = cls.square_corners(cxt)
        return cls(pt1, pt2, **cxt.drawparams)


class Square(SquareP):

    @classmethod
    def idraw(cls, canvas, cxt):
        (x1, y1), (x2, y2) = cls.square_corners(cxt)
        return cls(x1, y1, x2, y2, **cxt.drawparams)

    def __init__(self, x1, y1, x2=None, y2=None, color='red',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0,
                 drawdims=False, font='Sans Serif', fillalpha=1.0,
                 **kwdargs):
        if x2 is None and y2 is None and np.ndim(x1) == 1 and np.ndim(y1) == 1:
            # deprecated form: Square(pt1, pt2), with the corners as
            # (x, y) tuples; use SquareP for that
            warnings.warn("Square(pt1, pt2) is deprecated: use "
                          "Square(x1, y1, x2, y2), or SquareP(pt1, pt2)",
                          DeprecationWarning, stacklevel=2)
            pt1, pt2 = x1, y1
        elif x2 is None or y2 is None:
            raise TypeError("Square() needs the coordinates of two corners: "
                            "x1, y1, x2, y2")
        else:
            pt1, pt2 = (x1, y1), (x2, y2)
        SquareP.__init__(self, pt1, pt2, color=color,
                         linewidth=linewidth, showcap=showcap,
                         linestyle=linestyle,
                         fill=fill, fillcolor=fillcolor,
                         alpha=alpha, fillalpha=fillalpha,
                         drawdims=drawdims, font=font,
                         **kwdargs)


class LineP(TwoPointMixin, CanvasObjectBase):
    """Draws a line on a DrawingCanvas.
    Parameters are:
    x1, y1: 0-based coordinates of one end in the data space
    x2, y2: 0-based coordinates of the opposing end in the data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x1', type=float, default=0.0, argpos=0,
                  description="First X coordinate of object"),
            Param(name='y1', type=float, default=0.0, argpos=1,
                  description="First Y coordinate of object"),
            Param(name='x2', type=float, default=0.0, argpos=2,
                  description="Second X coordinate of object"),
            Param(name='y2', type=float, default=0.0, argpos=3,
                  description="Second Y coordinate of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='arrow', type=str, default='none',
                  valid=['start', 'end', 'both', 'none'],
                  description="Arrows at ends (default: none)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.start_x, cxt.start_y), (cxt.x, cxt.y), **cxt.drawparams)

    def __init__(self, pt1, pt2, color='red',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 arrow=None, showcap=False, **kwdargs):
        self.kind = 'line'
        points = float_points([pt1, pt2], kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color, alpha=alpha,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, arrow=arrow,
                                  **kwdargs)
        TwoPointMixin.__init__(self)

    def get_points(self, with_z=False):
        points = [(self.x1, self.y1), (self.x2, self.y2)]
        z1, z2 = self.get_point_z(0), self.get_point_z(1)
        if with_z and z1 is not None:
            points = self.add_z(points, (z1, z2))
        points = self.get_data_points(points=points)
        return points

    def contains_pts(self, pts, radius=1.0):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        points = self.get_points()
        if len(points) == 0:
            return np.asarray([False] * len(pts))
        contains = self.point_within_line(pts, points[0], points[1],
                                          radius)
        return contains

    def select_contains_pt(self, viewer, pt):
        points = self.get_points()
        return self.within_line(viewer, pt, points[0], points[1],
                                self.cap_radius)

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True)

        cz1 = cz2 = None
        if not self.is_3d(viewer):
            points = self.get_points()
            x1, y1 = points[0][:2]
            x2, y2 = points[1][:2]
            cx1, cy1 = viewer.get_canvas_xy(x1, y1)
            cx2, cy2 = viewer.get_canvas_xy(x2, y2)
            cr.draw_line(cx1, cy1, cx2, cy2, line=cr.line)
        else:
            # a line in 3D: drawn as a path, which keeps the Z coordinates
            cpoints = self.get_cpoints(viewer,
                                       points=self.get_points(with_z=True))
            (cx1, cy1, cz1), (cx2, cy2, cz2) = cpoints[0][:3], cpoints[1][:3]
            cr.draw_path(cpoints, line=cr.line)

        if self.arrow == 'end':
            self.draw_arrowhead(cr, cx1, cy1, cx2, cy2, z=cz2)
            caps = [(cx1, cy1)]
        elif self.arrow == 'start':
            self.draw_arrowhead(cr, cx2, cy2, cx1, cy1, z=cz1)
            caps = [(cx2, cy2)]
        elif self.arrow == 'both':
            self.draw_arrowhead(cr, cx2, cy2, cx1, cy1, z=cz1)
            self.draw_arrowhead(cr, cx1, cy1, cx2, cy2, z=cz2)
            caps = []
        else:
            caps = [(cx1, cy1), (cx2, cy2)]

        if self.showcap:
            self.draw_caps(cr, self.cap, caps)


class Line(LineP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.start_x, cxt.start_y, cxt.x, cxt.y, **cxt.drawparams)

    def __init__(self, x1, y1, x2, y2, color='red',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 arrow=None, showcap=False, **kwdargs):
        LineP.__init__(self, (x1, y1), (x2, y2), color=color, alpha=alpha,
                       linewidth=linewidth, showcap=showcap,
                       linestyle=linestyle, arrow=arrow,
                       **kwdargs)


class RightTriangleP(TwoPointMixin, CanvasObjectBase):
    """Draws a right triangle on a DrawingCanvas.
    Parameters are:
    x1, y1: 0-based coordinates of one end of the diagonal in the data space
    x2, y2: 0-based coordinates of the opposite end of the diagonal
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x1', type=float, default=0.0, argpos=0,
                  description="First X coordinate of object"),
            Param(name='y1', type=float, default=0.0, argpos=1,
                  description="First Y coordinate of object"),
            Param(name='x2', type=float, default=0.0, argpos=2,
                  description="Second X coordinate of object"),
            Param(name='y2', type=float, default=0.0, argpos=3,
                  description="Second Y coordinate of object"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fill', type=_bool,
                  default=False, valid=[False, True],
                  description="Fill the interior"),
            Param(name='fillcolor', default=None,
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.start_x, cxt.start_y), (cxt.x, cxt.y), **cxt.drawparams)

    def __init__(self, pt1, pt2, color='pink',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 **kwdargs):
        self.kind = 'righttriangle'
        points = float_points([pt1, pt2], kwdargs)
        CanvasObjectBase.__init__(self, points=points, color=color, alpha=alpha,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  fill=fill, fillcolor=fillcolor,
                                  fillalpha=fillalpha,
                                  **kwdargs)
        TwoPointMixin.__init__(self)

    def get_points(self, with_z=False):
        points = [(self.x1, self.y1), (self.x2, self.y2),
                  (self.x2, self.y1)]
        # with Z coordinates, the corner at x2 has that of the second point
        z1, z2 = self.get_point_z(0), self.get_point_z(1)
        if with_z and z1 is not None:
            points = self.add_z(points, (z1, z2, z2))
        points = self.get_data_points(points=points)
        return points

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x_arr, y_arr = (x_arr.astype(float, copy=False),
                        y_arr.astype(float, copy=False))
        points = self.get_points()
        x1, y1 = points[0]
        x2, y2 = points[1]
        x3, y3 = points[2]

        # barycentric coordinate test
        denominator = float((y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3))
        a = ((y2 - y3) * (x_arr - x3) + (x3 - x2) * (y_arr - y3)) / denominator
        b = ((y3 - y1) * (x_arr - x3) + (x1 - x3) * (y_arr - y3)) / denominator
        c = 1.0 - a - b

        #tf = (0.0 <= a <= 1.0 and 0.0 <= b <= 1.0 and 0.0 <= c <= 1.0)
        contains = np.logical_and(
            np.logical_and(0.0 <= a, a <= 1.0),
            np.logical_and(np.logical_and(0.0 <= b, b <= 1.0),
                           np.logical_and(0.0 <= c, c <= 1.0)))
        return contains

    def draw(self, viewer):
        cpoints = self.get_cpoints(viewer, points=self.get_points(with_z=True))
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)
        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.showcap:
            self.draw_caps(cr, self.cap, cpoints)


class RightTriangle(RightTriangleP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.start_x, cxt.start_y, cxt.x, cxt.y, **cxt.drawparams)

    def __init__(self, x1, y1, x2, y2, color='pink',
                 linewidth=1, linestyle='solid', showcap=False,
                 fill=False, fillcolor=None, alpha=1.0, fillalpha=1.0,
                 **kwdargs):
        RightTriangleP.__init__(self, (x1, y1), (x2, y2), color=color,
                                alpha=alpha, linewidth=linewidth,
                                showcap=showcap, linestyle=linestyle,
                                fill=fill, fillcolor=fillcolor,
                                fillalpha=fillalpha, **kwdargs)


class XRange(RectangleP):
    """Draws an xrange on a DrawingCanvas.
    Parameters are:
    x1: start X coordinate in the data space
    x2: end X coordinate in the data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='x1', type=float, default=0.0, argpos=0,
                  description="First X coordinate of object"),
            Param(name='x2', type=float, default=0.0, argpos=1,
                  description="Second X coordinate of object"),
            Param(name='linewidth', type=int, default=0,
                  min=0, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fillcolor', default='aquamarine',
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=0.5,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='drawdims', type=_bool,
                  default=False, valid=[False, True],
                  description="Annotate with dimensions of object"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        # Need to set Y coordinates to get accurate drawing in WCS coords
        xrng = cls(cxt.start_x, cxt.x, **cxt.drawparams)
        xrng.y1, xrng.y2 = cxt.start_y, cxt.y
        return xrng

    def __init__(self, x1, x2, color='yellow',
                 linewidth=0, linestyle='solid', showcap=False,
                 fillcolor='aquamarine', alpha=1.0,
                 drawdims=False, font='Sans Serif', fillalpha=0.5,
                 **kwdargs):
        RectangleP.__init__(self, (x1, 0), (x2, 0), color=color,
                            linewidth=linewidth,
                            linestyle=linestyle,
                            fill=True, fillcolor=fillcolor,
                            alpha=alpha, fillalpha=fillalpha,
                            drawdims=drawdims, font=font,
                            **kwdargs)
        self.kind = 'xrange'

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x1, y1, x2, y2 = self.get_llur()

        contains = np.logical_and(x1 <= x_arr, x_arr <= x2)
        return contains

    def get_edit_points(self, viewer):
        tup = viewer.get_data_rect()
        pts = self.crdmap.data_to([(tup[0], tup[1]), (tup[2], tup[3])])
        dy = (pts[0][1] + pts[1][1]) * 0.5
        pts = self.get_data_points(points=[((self.x1 + self.x2) * 0.5, dy),
                                           (self.x1, dy), (self.x2, dy)])
        return [MovePoint(*pts[0]),
                EditPoint(*pts[1]),
                EditPoint(*pts[2])]

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)

        # factor in reaches of y1, y2 in data coords
        draw_pts = viewer.get_draw_bbox()
        pts = np.asarray(self.crdmap.data_to(draw_pts))
        ys = pts.T[1]
        y1, y2 = ys.min(), ys.max()
        pts = [(self.x1, y1), (self.x2, y1), (self.x2, y2), (self.x1, y2)]

        pts = self.get_data_points(points=pts)
        cpoints = self.get_cpoints(viewer, points=pts)

        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.drawdims:
            fontsize = self.scale_font(viewer)
            cr.set_font(self.font, fontsize)
            cr.set_fill(color_or_black(self.color), alpha=self.alpha)

            x, y = (self.x1 + self.x2) * 0.5, (y1 + y2) * 0.5
            pts = self.get_data_points(points=[(x, y)])
            cpts = self.get_cpoints(viewer, points=pts)
            cx, cy = cpts[0][:2]
            cr.draw_text(cx, cy, "%f:%f" % (self.x1, self.x2),
                         font=cr.font, fill=cr.fill)


class YRange(RectangleP):
    """Draws a yrange on a DrawingCanvas.
    Parameters are:
    y1: start Y coordinate in the data space
    y2: end Y coordinate in the data space
    Optional parameters for linesize, color, etc.
    """

    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='coord', type=str, default='data',
                  valid=coord_names,
                  description="Set type of coordinates"),
            Param(name='y1', type=float, default=0.0, argpos=0,
                  description="First Y coordinate of object"),
            Param(name='y2', type=float, default=0.0, argpos=1,
                  description="Second Y coordinate of object"),
            Param(name='linewidth', type=int, default=0,
                  min=0, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='fillcolor', default='aquamarine',
                  valid=colors_plus_none, type=_color,
                  description="Color of fill"),
            Param(name='fillalpha', type=float, default=0.5,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of fill"),
            Param(name='drawdims', type=_bool,
                  default=False, valid=[False, True],
                  description="Annotate with dimensions of object"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        # Need to set Y coordinates to get accurate drawing in WCS coords
        yrng = cls(cxt.start_y, cxt.y, **cxt.drawparams)
        yrng.x1, yrng.x2 = cxt.start_x, cxt.x
        return yrng

    def __init__(self, y1, y2, color='yellow',
                 linewidth=0, linestyle='solid', showcap=False,
                 fill=True, fillcolor='aquamarine', alpha=1.0,
                 drawdims=False, font='Sans Serif', fillalpha=0.5,
                 **kwdargs):
        RectangleP.__init__(self, (0, y1), (0, y2),
                            color=color, linewidth=linewidth,
                            linestyle=linestyle,
                            fill=True, fillcolor=fillcolor,
                            alpha=alpha, fillalpha=fillalpha,
                            drawdims=drawdims, font=font,
                            **kwdargs)
        self.kind = 'yrange'

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        x_arr, y_arr = np.asarray(pts).T
        x1, y1, x2, y2 = self.get_llur()

        contains = np.logical_and(y1 <= y_arr, y_arr <= y2)
        return contains

    def get_edit_points(self, viewer):
        tup = viewer.get_data_rect()
        pts = self.crdmap.data_to([(tup[0], tup[1]), (tup[2], tup[3])])
        dx = (pts[0][0] + pts[1][0]) * 0.5
        pts = self.get_data_points(points=[(dx, (self.y1 + self.y2) * 0.5),
                                           (dx, self.y1), (dx, self.y2)])
        return [MovePoint(*pts[0]),
                EditPoint(*pts[1]),
                EditPoint(*pts[2])]

    def draw(self, viewer):
        cr = viewer.renderer.setup_cr(self)
        cr.initialize_from_shape(self, line=True, fill=True)

        # factor in reaches of x1, x2 in data coords
        draw_pts = viewer.get_draw_bbox()
        pts = np.asarray(self.crdmap.data_to(draw_pts))
        xs = pts.T[0]
        x1, x2 = xs.min(), xs.max()
        pts = [(x1, self.y1), (x2, self.y1), (x2, self.y2), (x1, self.y2)]

        pts = self.get_data_points(points=pts)
        cpoints = self.get_cpoints(viewer, points=pts)

        cr.draw_polygon(cpoints, line=cr.line, fill=cr.fill)

        if self.drawdims:
            fontsize = self.scale_font(viewer)
            cr.set_font(self.font, fontsize)
            cr.set_fill(color_or_black(self.color), alpha=self.alpha)

            x, y = (x1 + x2) * 0.5, (self.y1 + self.y2) * 0.5
            pts = self.get_data_points(points=[(x, y)])
            cpts = self.get_cpoints(viewer, points=pts)
            cx, cy = cpts[0][:2]
            cr.draw_text(cx, cy, "%f:%f" % (self.y1, self.y2),
                         font=cr.font, fill=cr.fill)


register_canvas_types(
    dict(text=Text, rectangle=Rectangle, circle=Circle,
         line=Line, point=Point, polygon=Polygon,
         freepolygon=FreePolygon, path=Path, freepath=FreePath,
         righttriangle=RightTriangle, triangle=Triangle,
         ellipse=Ellipse, square=Square, beziercurve=BezierCurve,
         box=Box, squarebox=SquareBox, xrange=XRange, yrange=YRange))

#END
