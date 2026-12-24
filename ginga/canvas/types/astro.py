#
# astro.py -- classes for special astronomy shapes drawn on
#                   ginga canvases.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

import math
import weakref

import numpy as np

from ginga.canvas.CanvasObject import (CanvasObjectBase, _bool, _color,
                                       Point, MovePoint, ScalePoint,
                                       register_canvas_types, get_canvas_type,
                                       colors_plus_none, coord_names,
                                       color_or_black)
from ginga.misc.ParamSet import Param
from ginga.misc import Bunch
from ginga.locale.localize import _tr
from ginga.util import wcs, wcsmod

from .mixins import (draw_offset, sky_points, float_points, angle_value,
                     OnePointMixin, TwoPointMixin, OnePointOneRadiusMixin,
                     OnePointTwoRadiusMixin)
from .layer import CompoundObject

__all__ = ['Ruler', 'Compass', 'Crosshair', 'AnnulusMixin', 'Annulus',
           'Annulus2R', 'WCSAxes']


class RulerP(TwoPointMixin, CanvasObjectBase):
    """
    Draws a WCS ruler (like a right triangle) on a DrawingCanvas.
    Parameters are:
    x1, y1: 0-based coordinates of one end of the diagonal in the data space
    x2, y2: 0-based coordinates of the opposite end of the diagonal
    system: the coordinate system of the coordinates of the ends, and of
      the legs along longitude and latitude (e.g. 'icrs', 'galactic'), or
      None (the default) for that of the image's WCS
    legs: the directions of the legs (plumb lines): along the pixel axes
      ('pixel', the default), or along longitude and latitude ('wcs')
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
                  description="Style of outline (default: solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='lightgreen',
                  description="Color of outline"),
            Param(name='showplumb', type=_bool,
                  default=True, valid=[False, True],
                  description="Show plumb lines for the ruler"),
            Param(name='showends', type=_bool,
                  default=False, valid=[False, True],
                  description="Show begin and end values for the ruler"),
            Param(name='color2',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Second color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='units', type=str, default='arcmin',
                  valid=['arcmin', 'degrees', 'pixels'],
                  description="Units for text distance (default: arcmin)"),
            Param(name='system', type=str, default=None,
                  valid=[None] + list(wcsmod.coord_types),
                  description="Coordinate system of the ends and of the "
                  "legs along longitude and latitude (None: that of the "
                  "image)"),
            Param(name='legs', type=str, default='pixel',
                  valid=['pixel', 'wcs'],
                  description="Legs along the pixel axes (pixel) or along "
                  "longitude and latitude (wcs)"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='fontsize', type=float, default=None,
                  min=8, max=72,
                  description="Font size of text (default: vary by scale)"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.start_x, cxt.start_y), (cxt.x, cxt.y), **cxt.drawparams)

    def __init__(self, pt1, pt2, color='green', color2='skyblue',
                 alpha=1.0, linewidth=1, linestyle='solid',
                 showcap=True, showplumb=True, showends=False, units='arcmin',
                 font='Sans Serif', fontsize=None, system=None, legs='pixel',
                 **kwdargs):
        self.kind = 'ruler'
        points = float_points([pt1, pt2], kwdargs)
        CanvasObjectBase.__init__(self, color=color, color2=color2,
                                  alpha=alpha, units=units,
                                  system=system, legs=legs,
                                  showplumb=showplumb, showends=showends,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle, points=points,
                                  font=font, fontsize=fontsize,
                                  **kwdargs)
        TwoPointMixin.__init__(self)

    def get_points(self):
        points = [(self.x1, self.y1), (self.x2, self.y2)]
        points = self.get_data_points(points=points)
        return points

    def select_contains_pt(self, viewer, pt):
        points = self.get_points()
        return self.within_line(viewer, pt, points[0], points[1],
                                self.cap_radius)

    def get_arcmin(self, sep):
        sgn, deg, mn, sec = wcs.degToDms(sep)
        if deg != 0:
            txt = '%02d:%02d:%06.3f' % (deg, mn, sec)
        else:
            txt = '%02d:%06.3f' % (mn, sec)
        return txt

    def get_ruler_distances(self, viewer):
        mode = self.units.lower()
        # (drawn in the plane Z=0: any Z coordinates are left out)
        points = self.get_data_points()[:, :2]
        x1, y1 = points[0]
        x2, y2 = points[1]

        text = Bunch.Bunch(dict().fromkeys(['x', 'y', 'h', 'b', 'e'],
                                           'BAD WCS'))
        # (an object made before there were these has no attributes)
        system = getattr(self, 'system', None)
        legs = getattr(self, 'legs', 'pixel')
        image = viewer.get_image()
        res = wcs.get_ruler_distances(image, points[0], points[1],
                                      system=system, legs=legs)
        text.res = res
        try:
            if mode == 'arcmin':
                text.h = self.get_arcmin(res.dh_deg)
                text.x = self.get_arcmin(res.dx_deg)
                text.y = self.get_arcmin(res.dy_deg)
                if wcs.is_equatorial(res.system):
                    text.b = ("%s, %s" % (wcs.ra_deg_to_str(res.ra_org),
                                          wcs.dec_deg_to_str(res.dec_org)))
                    text.e = ("%s, %s" % (wcs.ra_deg_to_str(res.ra_dst),
                                          wcs.dec_deg_to_str(res.dec_dst)))
                else:
                    # (e.g. galactic: longitude in degrees, not hours)
                    text.b = ("%.6f, %+.6f" % (res.ra_org, res.dec_org))
                    text.e = ("%.6f, %+.6f" % (res.ra_dst, res.dec_dst))

            elif mode == 'degrees':
                text.h = ("%.8f" % res.dh_deg)
                text.x = ("%.8f" % res.dx_deg)
                text.y = ("%.8f" % res.dy_deg)
                text.b = ("%.3f, %.3f" % (res.ra_org, res.dec_org))
                text.e = ("%.3f, %.3f" % (res.ra_dst, res.dec_dst))

            else:
                text.x = ("%.3f" % abs(res.dx_pix))
                text.y = ("%.3f" % abs(res.dy_pix))
                text.h = ("%.3f" % res.dh_pix)
                text.b = ("%.3f, %.3f" % (res.x1, res.y1))
                text.e = ("%.3f, %.3f" % (res.x2, res.y2))

        except Exception as e:
            viewer.logger.debug("error measuring ruler: %s" % (str(e)))

        return text

    def draw(self, viewer):
        points = self.get_points()
        x1, y1 = points[0]
        x2, y2 = points[1]
        cx1, cy1 = viewer.get_canvas_xy(x1, y1)
        cx2, cy2 = viewer.get_canvas_xy(x2, y2)

        text = self.get_ruler_distances(viewer)

        cr = viewer.renderer.setup_cr(self)
        line = cr.set_line_from_shape(self)
        font = cr.set_font_from_shape(self)

        cr.draw_line(cx1, cy1, cx2, cy2, line=line)
        self.draw_arrowhead(cr, cx1, cy1, cx2, cy2)
        self.draw_arrowhead(cr, cx2, cy2, cx1, cy1)

        # calculate offsets and positions for drawing labels
        # try not to cover anything up
        xtwd, xtht = cr.text_extents(text.x, font=font)
        ytwd, ytht = cr.text_extents(text.y, font=font)
        htwd, htht = cr.text_extents(text.h, font=font)

        diag_xoffset = 0
        diag_yoffset = 0
        xplumb_yoffset = 0
        yplumb_xoffset = 0

        diag_yoffset = 14
        if abs(cy1 - cy2) < 5:
            show_angle = 0  # noqa
        elif cy1 < cy2:
            xplumb_yoffset = -4
        else:
            xplumb_yoffset = 14
            diag_yoffset = -4

        if abs(cx1 - cx2) < 5:
            diag_xoffset = -(4 + htwd)
            show_angle = 0  # noqa
        elif (cx1 < cx2):
            diag_xoffset = -(4 + htwd)
            yplumb_xoffset = 4
        else:
            diag_xoffset = 4
            yplumb_xoffset = -(4 + ytwd)

        xh = min(cx1, cx2)
        y = cy1 + xplumb_yoffset
        xh += (max(cx1, cx2) - xh) // 2
        yh = min(cy1, cy2)
        x = cx2 + yplumb_xoffset
        yh += (max(cy1, cy2) - yh) // 2

        fill = cr.set_fill(color_or_black(self.color), alpha=self.alpha)
        xd = xh + diag_xoffset
        yd = yh + diag_yoffset
        cr.draw_text(xd, yd, text.h, font=font, fill=fill)

        if self.showends:
            cr.draw_text(cx1 + 4, cy1 + xtht + 4, text.b, font=font, fill=fill)
            cr.draw_text(cx2 + 4, cy2 + xtht + 4, text.e, font=font, fill=fill)

        res = text.res
        if self.showplumb and res.legs == 'wcs':
            # the legs are along longitude and latitude: curves on the image
            color2 = self.color2 if self.color2 else self.color
            pline = cr.get_line(color2, alpha=self.alpha, linestyle='dash')
            fill = cr.get_fill(color_or_black(color2), alpha=self.alpha)

            # (the diagonal's middle, to put the labels on the outside)
            mx, my = (cx1 + cx2) * 0.5, (cy1 + cy2) * 0.5
            for leg, txt, (twd, tht) in ((res.xleg, text.x, (xtwd, xtht)),
                                         (res.yleg, text.y, (ytwd, ytht))):
                cpoints = [viewer.get_canvas_xy(lx, ly) for lx, ly in leg]
                cr.draw_path(cpoints, line=pline)

                # the label, just outside of the middle of the leg
                lx, ly = cpoints[len(cpoints) // 2]
                vx, vy = lx - mx, ly - my
                dist = math.hypot(vx, vy) or 1.0
                vx, vy = vx / dist, vy / dist
                tx = lx + vx * (4 + twd * 0.5) - twd * 0.5
                ty = ly + vy * (4 + tht * 0.5) + tht * 0.5
                cr.draw_text(tx, ty, txt, font=font, fill=fill)

            if self.showcap:
                # only cap is at intersection of the legs
                self.draw_caps(cr, self.cap,
                               (viewer.get_canvas_xy(res.heel_x,
                                                     res.heel_y), ))

        elif self.showplumb:
            # plumb lines are drawn in `color` if there is no `color2`
            color2 = self.color2 if self.color2 else self.color
            pline = cr.get_line(color2, alpha=self.alpha, linestyle='dash')
            fill = cr.get_fill(color_or_black(color2), alpha=self.alpha)

            # draw X plumb line
            cr.draw_line(cx1, cy1, cx2, cy1, line=pline)

            # draw Y plumb line
            cr.draw_line(cx2, cy1, cx2, cy2, line=pline)

            # draw X plum line label
            xh -= xtwd // 2
            cr.draw_text(xh, y, text.x, font=font, fill=fill)

            # draw Y plum line label
            cr.draw_text(x, yh, text.y, font=font, fill=fill)

            if self.showcap:
                # only cap is at intersection of plumb lines
                self.draw_caps(cr, self.cap, ((cx2, cy1), ))


class Ruler(RulerP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.start_x, cxt.start_y, cxt.x, cxt.y, **cxt.drawparams)

    def __init__(self, x1, y1, x2, y2, color='green', color2='skyblue',
                 alpha=1.0, linewidth=1, linestyle='solid',
                 showcap=True, showplumb=True, showends=False, units='arcmin',
                 font='Sans Serif', fontsize=None, system=None, legs='pixel',
                 **kwdargs):
        RulerP.__init__(self, (x1, y1), (x2, y2), color=color, color2=color2,
                        alpha=alpha, units=units,
                        showplumb=showplumb, showends=showends,
                        linewidth=linewidth, showcap=showcap,
                        linestyle=linestyle, font=font, fontsize=fontsize,
                        system=system, legs=legs, **kwdargs)


class CompassP(OnePointOneRadiusMixin, CanvasObjectBase):
    """
    Draws a WCS compass on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the coordinate space
    radius: radius of the compass arms, in coordinate units
    system: for a WCS compass, the coordinate system whose directions the
      arms show (e.g. 'icrs', 'galactic'), or None (the default) for that
      of the image's WCS; the arms are labeled N and E, b and l (galactic),
      or beta and lambda (ecliptic)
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
            Param(name='ctype', type=str, default='wcs',
                  valid=['pixel', 'wcs'],
                  description="Type of compass (wcs (N/E), or pixel (X/Y))"),
            Param(name='system', type=str, default=None,
                  valid=[None] + list(wcsmod.coord_types),
                  description="Coordinate system of a wcs compass "
                  "(None: that of the image)"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='skyblue',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='fontsize', type=float, default=None,
                  min=8, max=72,
                  description="Font size of text (default: vary by scale)"),
            Param(name='showcap', type=_bool,
                  default=False, valid=[False, True],
                  description="Show caps for this object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), radius, **cxt.drawparams)

    def __init__(self, pt, radius, ctype='wcs', color='skyblue',
                 linewidth=1, fontsize=None, font='Sans Serif',
                 alpha=1.0, linestyle='solid', showcap=True, system=None,
                 **kwdargs):
        self.kind = 'compass'
        points = float_points([pt], kwdargs)
        radius = angle_value(radius, kwdargs)
        CanvasObjectBase.__init__(self, ctype=ctype, color=color, alpha=alpha,
                                  system=system,
                                  linewidth=linewidth, showcap=showcap,
                                  linestyle=linestyle,
                                  points=points, radius=radius,
                                  font=font, fontsize=fontsize,
                                  **kwdargs)
        OnePointOneRadiusMixin.__init__(self)

    def get_edit_points(self, viewer):
        points = self.get_data_points(points=(
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y),
                                  (self.radius, self.radius)), ))
        x, y = points[0]
        x1, y1 = points[1]
        radius = math.sqrt((x1 - x) ** 2 + (y1 - y) ** 2)

        return [MovePoint(x, y),
                ScalePoint(x + radius, y + radius),
                ]

    def get_llur(self):
        points = self.get_data_points(points=(
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y),
                                  (self.radius, self.radius)), ))
        x, y = points[0]
        x1, y1 = points[1]
        radius = math.sqrt((x1 - x) ** 2 + (y1 - y) ** 2)

        x1, y1, x2, y2 = x - radius, y - radius, x + radius, y + radius
        return self.swapxy(x1, y1, x2, y2)

    def select_contains_pt(self, viewer, pt):
        p0 = self.crdmap.to_data((self.x, self.y))
        return self.within_radius(viewer, pt, p0, self.cap_radius)

    def draw(self, viewer):

        points = self.get_data_points(points=(
            (self.x, self.y),
            self.crdmap.offset_pt((self.x, self.y),
                                  (self.radius, self.radius)), ))
        x, y = points[0]
        x1, y1 = points[1]
        radius = math.sqrt((x1 - x) ** 2 + (y1 - y) ** 2)

        bad_arms = False

        if self.ctype == 'wcs':
            image = viewer.get_image()
            if image is None:
                return

            # (an object made before there was a system has no attribute)
            system = getattr(self, 'system', None)
            try:
                if system is None:
                    # the directions of the image's own coordinate system
                    x, y, xn, yn, xe, ye = wcs.calc_compass_radius(image,
                                                                   x, y,
                                                                   radius)
                else:
                    x, y, xn, yn, xe, ye = wcs.calc_compass_system(
                        image, x, y, radius, system)
            except Exception:
                bad_arms = True

        elif self.ctype == 'pixel':
            xn, yn, xe, ye = x, y + radius, x + radius, y

        cr = viewer.renderer.setup_cr(self)
        line = cr.set_line_from_shape(self)
        fill = cr.set_fill(color_or_black(self.color), alpha=self.alpha)
        font = cr.get_font_from_shape(self)

        if bad_arms:
            points = self.get_cpoints(viewer, points=[(x, y)])
            cx, cy = points[0]
            cr.draw_text(cx, cy, 'BAD WCS', font=font, fill=fill)
            return

        points = np.asarray([(x, y), (xn, yn), (xe, ye)])

        (cx1, cy1), (cx2, cy2), (cx3, cy3) = self.get_cpoints(viewer,
                                                              points=points)
        # draw North line and arrowhead
        cr.draw_line(cx1, cy1, cx2, cy2, line=line)
        self.draw_arrowhead(cr, cx1, cy1, cx2, cy2)

        # draw East line and arrowhead
        cr.draw_line(cx1, cy1, cx3, cy3, line=line)
        self.draw_arrowhead(cr, cx1, cy1, cx3, cy3)

        # draw "N" & "E" (or the labels of the coordinate system), or "X"
        # and "Y"
        if self.ctype == 'pixel':
            te, tn = 'X', 'Y'
        else:
            if system is None:
                system = getattr(image.wcs, 'coordsys', None)
            tn, te = wcs.compass_labels(system)
        cx, cy = self.get_textpos(cr, tn, font, cx1, cy1, cx2, cy2)
        cr.draw_text(cx, cy, tn, font=font, fill=fill)
        cx, cy = self.get_textpos(cr, te, font, cx1, cy1, cx3, cy3)
        cr.draw_text(cx, cy, te, font=font, fill=fill)

        if self.showcap:
            cr.set_line(color=self.color, linewidth=1)
            self.draw_caps(cr, self.cap, ((cx1, cy1), ))

    def get_textpos(self, cr, text, font, cx1, cy1, cx2, cy2):
        htwd, htht = cr.text_extents(text, font=font)
        diag_xoffset = 0
        diag_yoffset = 0
        xplumb_yoffset = 0
        yplumb_xoffset = 0

        diag_yoffset = 14
        if abs(cy1 - cy2) < 5:
            pass
        elif cy1 < cy2:
            xplumb_yoffset = -4
        else:
            xplumb_yoffset = 14
            diag_yoffset = -4

        if abs(cx1 - cx2) < 5:
            diag_xoffset = -(4 + htwd)
        elif (cx1 < cx2):
            diag_xoffset = -(4 + htwd)
            yplumb_xoffset = 4
        else:
            diag_xoffset = 4
            yplumb_xoffset = -(4 + 0)

        xh = min(cx1, cx2)
        y = cy1 + xplumb_yoffset  # noqa
        xh += (max(cx1, cx2) - xh) // 2
        yh = min(cy1, cy2)
        x = cx2 + yplumb_xoffset  # noqa
        yh += (max(cy1, cy2) - yh) // 2

        xd = xh + diag_xoffset
        yd = yh + diag_yoffset
        return (xd, yd)


class Compass(CompassP):

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, radius, **cxt.drawparams)

    def __init__(self, x, y, radius, ctype='wcs', color='skyblue',
                 linewidth=1, fontsize=None, font='Sans Serif',
                 alpha=1.0, linestyle='solid', showcap=True, system=None,
                 **kwdargs):
        CompassP.__init__(self, (x, y), radius, ctype=ctype, color=color,
                          alpha=alpha, linewidth=linewidth, showcap=showcap,
                          linestyle=linestyle, font=font, fontsize=fontsize,
                          system=system, **kwdargs)


class CrosshairP(OnePointMixin, CanvasObjectBase):
    """
    Draws a crosshair on a DrawingCanvas.
    Parameters are:
    x, y: 0-based coordinates of the center in the data space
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
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='solid',
                  valid=['solid', 'dash'],
                  description="Style of outline (default solid)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='green',
                  description="Color of outline"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of outline"),
            Param(name='text', type=str, default=None,
                  description="Text annotation"),
            Param(name='textcolor',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of text annotation"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='fontsize', type=float, default=None,
                  min=8, max=72,
                  description="Font size of text (default: vary by scale)"),
            Param(name='fontscale', type=_bool,
                  default=True, valid=[False, True],
                  description="Scale font with scale of viewer"),
            Param(name='format', type=str, default='xy',
                  valid=['xy', 'value', 'coords'],
                  description="Format for text annotation (default: xy)"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls((cxt.x, cxt.y), **cxt.drawparams)

    def __init__(self, pt, color='green',
                 linewidth=1, alpha=1.0, linestyle='solid',
                 text=None, textcolor='yellow',
                 fontsize=10.0, font='Sans Serif', fontscale=True,
                 format='xy', **kwdargs):
        self.kind = 'crosshair'
        points = float_points([pt], kwdargs)
        CanvasObjectBase.__init__(self, color=color, alpha=alpha,
                                  linewidth=linewidth, linestyle=linestyle,
                                  text=text, textcolor=textcolor,
                                  fontsize=fontsize, font=font,
                                  fontscale=fontscale,
                                  points=points, format=format, **kwdargs)
        OnePointMixin.__init__(self)

        self.fontsize_min = 8.0
        self.fontsize_max = 14.0

    def select_contains_pt(self, viewer, pt):
        p0 = self.crdmap.to_data((self.x, self.y))
        return self.within_radius(viewer, pt, p0, self.cap_radius)

    def get_line_points(self, viewer):
        """
        Get the ends of the lines of the crosshair, in data coordinates: a
        line through its point along each of the X and Y axes of its
        coordinates (e.g. along the RA and Dec at the point, in 'wcs' or
        'sky' coordinates), across the area of the viewer that is drawn.

        Returns
        -------
        pts : `~numpy.ndarray`
            The ends of the X line and of the Y line.
        """
        pt = (self.x, self.y)
        x0, y0 = np.asarray(self.crdmap.to_data(pt), dtype=float)[:2]

        # the directions of the axes of the object's coordinates at its
        # point, from a step of about a data pixel in them
        # NOTE: lines along the axes, rather than between the extremes of
        # the coordinates in the window, also go through the point when the
        # coordinates are curved or wrap around (e.g. RA through 0)
        try:
            step = self.crdmap.data_to((x0 + 1.0, y0 + 1.0))
            step = np.hypot(*self.crdmap.calc_offset(pt, step))
            dirs = []
            for off in ((step, 0.0), (0.0, step)):
                pt2 = self.crdmap.to_data(self.crdmap.offset_pt(pt, off))
                dirs.append(np.subtract(pt2[:2], (x0, y0)))

        except Exception:
            dirs = []

        # the lines reach beyond the farthest corner of the area drawn
        corners = np.asarray(viewer.get_draw_bbox(), dtype=float)
        length = np.max(np.hypot(corners[:, 0] - x0, corners[:, 1] - y0))

        pts = []
        for i, axis in enumerate(((1.0, 0.0), (0.0, 1.0))):
            d = dirs[i] if len(dirs) == 2 else np.asarray(axis)
            norm = np.hypot(*d)
            if not np.isfinite(norm) or norm == 0:
                # (e.g. coordinates without offsets, or off the WCS)
                d, norm = np.asarray(axis), 1.0
            d = np.multiply(d, length / norm)
            pts.extend([(x0 - d[0], y0 - d[1]), (x0 + d[0], y0 + d[1])])
        return np.asarray(pts)

    def draw(self, viewer):
        pts = self.get_line_points(viewer)
        cpoints = self.get_cpoints(viewer, points=pts)
        hx1, hy1 = cpoints[0]
        hx2, hy2 = cpoints[1]
        vx1, vy1 = cpoints[2]
        vx2, vy2 = cpoints[3]
        cpoints = self.get_cpoints(viewer)
        cx, cy = cpoints[0][:2]

        if self.text is None:
            if self.format == 'xy':
                text = "X:%f, Y:%f" % (self.x, self.y)

            else:
                image = viewer.get_vip()
                # (the readout is of the data point, in any coordinates)
                data_x, data_y = self.crdmap.to_data((self.x, self.y))[:2]
                info = image.info_xy(data_x, data_y, viewer.get_settings())
                if self.format == 'coords':
                    if 'ra_lbl' not in info:
                        text = 'No WCS'
                    else:
                        text = "%s:%s, %s:%s" % (info.ra_lbl, info.ra_txt,
                                                 info.dec_lbl, info.dec_txt)
                else:
                    if info.value is None:
                        text = "V: None"
                    elif np.isscalar(info.value) or len(info.value) <= 1:
                        text = "V: %f" % (info.value)
                    else:
                        values = ', '.join(["%d" % info.value[i]
                                           for i in range(len(info.value))])
                        text = "V: [%s]" % (str(values))
        else:
            text = self.text

        cr = viewer.renderer.setup_cr(self)
        font = cr.get_font_from_shape(self)
        line = cr.set_line_from_shape(self)

        # draw horizontal line
        cr.draw_line(hx1, hy1, hx2, hy2, line=line)

        # draw vertical line
        cr.draw_line(vx1, vy1, vx2, vy2, line=line)

        # draw background for text readability.  NOTE: text is anchored on
        # its baseline, so the box is sized from the font's ascent/descent
        # and the baseline placed inside it -- measuring only the text height
        # and drawing the baseline on the box's bottom edge (as this did
        # formerly) leaves every descender hanging outside the box.  The font
        # metrics are used rather than the ink bbox so the box does not
        # change height as the readout's digits change.
        txtwd, ascent, descent = cr.text_metrics(text, font=font)
        xpad, ypad = 3, 2
        bx, by = cx + 8, cy + 4
        box_wd, box_ht = txtwd + 2 * xpad, ascent + descent + 2 * ypad
        cr.set_fill('black', alpha=0.70)
        cr.draw_polygon([(bx, by), (bx, by + box_ht),
                         (bx + box_wd, by + box_ht),
                         (bx + box_wd, by)],
                        fill=cr.fill)

        # draw text
        cr.set_fill(color_or_black(self.textcolor), alpha=self.alpha)
        cr.draw_text(bx + xpad, by + ypad + ascent, text, font=font,
                     fill=cr.fill)


class Crosshair(CrosshairP):

    @classmethod
    def idraw(cls, canvas, cxt):
        return cls(cxt.x, cxt.y, **cxt.drawparams)

    def __init__(self, x, y, color='green',
                 linewidth=1, alpha=1.0, linestyle='solid',
                 text=None, textcolor='yellow',
                 fontsize=10.0, font='Sans Serif', fontscale=True,
                 format='xy', **kwdargs):
        CrosshairP.__init__(self, (x, y), color=color, alpha=alpha,
                            linewidth=linewidth, linestyle=linestyle,
                            text=text, textcolor=textcolor,
                            fontsize=fontsize, font=font,
                            fontscale=fontscale,
                            format=format, **kwdargs)


class AnnulusMixin:

    def contains_pt(self, pt):
        """Containment test."""
        obj1, obj2 = self.objects
        return obj2.contains_pt(pt) and np.logical_not(obj1.contains_pt(pt))

    def contains_pts(self, pts):
        """Containment test on arrays."""
        if len(pts) == 0:
            return np.array([], dtype=bool)
        obj1, obj2 = self.objects
        arg1 = obj2.contains_pts(pts)
        arg2 = np.logical_not(obj1.contains_pts(pts))
        return np.logical_and(arg1, arg2)

    def get_llur(self):
        """Bounded by outer object."""
        obj2 = self.objects[1]
        return obj2.get_llur()

    def select_contains_pt(self, viewer, pt):
        obj2 = self.objects[1]
        return obj2.select_contains_pt(viewer, pt)


class AnnulusP(AnnulusMixin, OnePointOneRadiusMixin, CompoundObject):
    """
    Special compound object to handle annulus shape that
    consists of two objects with the same centroid.

    Examples
    --------
    >>> tag = canvas.add(Annulus(100, 200, 10, width=5, atype='circle'))
    >>> obj = canvas.get_object_by_tag(tag)
    >>> arr_masked = image.cutout_shape(obj)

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
                  description="Inner radius of annulus"),
            Param(name='width', type=float, default=None,
                  min=0.0,
                  description="Width of annulus"),
            Param(name='atype', type=str, default='circle',
                  valid=['circle', 'squarebox'],
                  description="Type of annulus"),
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
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), radius,
                   **cxt.drawparams)

    def __init__(self, pt, radius, width=None,
                 atype='circle', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 **kwdargs):
        pt = sky_points([pt], kwdargs)[0]
        radius = angle_value(radius, kwdargs)
        width = angle_value(width, kwdargs)
        if width is None:
            # default width is 15% of radius
            width = 0.15 * radius
        oradius = radius + width

        if oradius < radius:
            raise ValueError('Outer boundary < inner boundary')

        coord = kwdargs.get('coord', None)
        sky_frame = kwdargs.get('sky_frame', None)

        klass = get_canvas_type(atype)
        obj1 = klass(pt[0], pt[1], radius, color=color,
                     linewidth=linewidth,
                     linestyle=linestyle, alpha=alpha,
                     coord=coord, sky_frame=sky_frame)
        obj1.editable = False

        obj2 = klass(pt[0], pt[1], oradius, color=color,
                     linewidth=linewidth,
                     linestyle=linestyle, alpha=alpha,
                     coord=coord, sky_frame=sky_frame)
        obj2.editable = False

        points = np.asarray([pt], dtype=float)

        CompoundObject.__init__(self, obj1, obj2,
                                points=points, radius=radius,
                                width=width, color=color,
                                linewidth=linewidth, linestyle=linestyle,
                                alpha=alpha, **kwdargs)
        OnePointOneRadiusMixin.__init__(self)

        self.editable = True
        self.opaque = True
        self.atype = atype
        self.kind = 'annulus'

    def get_edit_points(self, viewer):
        points = ((self.x, self.y),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius, 0)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius + self.width, 0)),
                  )
        points = self.get_data_points(points=points)
        return [MovePoint(*points[0]),
                ScalePoint(*points[1]),
                Point(*points[2])]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.radius = self.radius
        detail.width = self.width

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            # move control point
            self.move_to_pt(pt)
        else:
            if i == 1:
                scalef = self.calc_scale_from_pt(pt, detail)
                # inner obj radius control pt
                self.radius = detail.radius * scalef
            elif i == 2:
                scalef = self.calc_scale_from_pt(pt, detail)
                width = detail.width * scalef
                # outer obj radius control pt--calculate new width
                assert width > 0, ValueError("Must have a positive width")
                self.width = width
            else:
                raise ValueError("No point corresponding to index %d" % (i))

        self.sync_state()

    def sync_state(self):
        """Called to synchronize state (e.g. when parameters have changed).
        """
        oradius = self.radius + self.width
        if oradius < self.radius:
            raise ValueError('Outer boundary < inner boundary')

        d = dict(points=self.points, radius=self.radius, color=self.color,
                 linewidth=self.linewidth, linestyle=self.linestyle,
                 alpha=self.alpha, coord=self.coord, crdmap=self.crdmap,
                 sky_frame=self.sky_frame)

        # update inner object
        self.objects[0].__dict__.update(d)

        # update outer object
        d['radius'] = oradius
        self.objects[1].__dict__.update(d)

    def move_to_pt(self, dst_pt):
        super(AnnulusP, self).move_to_pt(dst_pt)

        self.set_data_points([dst_pt])


class Annulus(AnnulusP):

    @classmethod
    def idraw(cls, canvas, cxt):
        radius = np.hypot(*draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, radius,
                   **cxt.drawparams)

    def __init__(self, x, y, radius, width=None,
                 atype='circle', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 **kwdargs):
        AnnulusP.__init__(self, (x, y), radius, width=width, atype=atype,
                          color=color, linewidth=linewidth,
                          linestyle=linestyle, alpha=alpha, **kwdargs)


class Annulus2RP(AnnulusMixin, OnePointTwoRadiusMixin, CompoundObject):
    """
    Special compound object to handle annulus shape that
    consists of two objects, (one center point, plus two radii).

    Examples
    --------
    >>> tag = canvas.add(Annulus2R(100, 200, 10, 20, width=5, atype='box'))
    >>> obj = canvas.get_object_by_tag(tag)
    >>> arr_masked = image.cutout_shape(obj)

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
                  description="Inner X radius of annulus"),
            Param(name='yradius', type=float, default=1.0, argpos=2,
                  min=0.0,
                  description="Inner Y radius of annulus"),
            Param(name='xwidth', type=float, default=None,
                  min=0.0,
                  description="Width in X of annulus"),
            Param(name='ywidth', type=float, default=None,
                  min=0.0,
                  description="Width in Y of annulus"),
            Param(name='atype', type=str, default='ellipse',
                  valid=['ellipse', 'box'],
                  description="Type of annulus"),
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
            Param(name='rot_deg', type=float, default=0.0,
                  min=-359.999, max=359.999, widget='spinfloat', incr=1.0,
                  description="Rotation about center of object"),
        ]

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls((cxt.start_x, cxt.start_y), (xradius, yradius),
                   **cxt.drawparams)

    def __init__(self, pt, radii, xwidth=None,
                 ywidth=None, atype='ellipse', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 rot_deg=0.0, **kwdargs):
        pt = sky_points([pt], kwdargs)[0]
        radii = [angle_value(radius, kwdargs) for radius in radii]
        xradius, yradius = radii
        xwidth = angle_value(xwidth, kwdargs)
        ywidth = angle_value(ywidth, kwdargs)
        rot_deg = angle_value(rot_deg, kwdargs)
        if xwidth is None:
            # default X width is 15% of X radius
            xwidth = 0.15 * xradius
        if ywidth is None:
            # default Y width is X width
            ywidth = xwidth
        oxradius = xradius + xwidth
        oyradius = yradius + ywidth

        if oxradius < xradius or oyradius < yradius:
            raise ValueError('Outer boundary < inner boundary')

        coord = kwdargs.get('coord', None)
        sky_frame = kwdargs.get('sky_frame', None)

        klass = get_canvas_type(atype)
        obj1 = klass(pt[0], pt[1], radii[0], radii[1], color=color,
                     linewidth=linewidth,
                     linestyle=linestyle, alpha=alpha,
                     coord=coord, sky_frame=sky_frame, rot_deg=rot_deg)
        obj1.editable = False

        obj2 = klass(pt[0], pt[1], oxradius, oyradius, color=color,
                     linewidth=linewidth,
                     linestyle=linestyle, alpha=alpha,
                     coord=coord, sky_frame=sky_frame, rot_deg=rot_deg)
        obj2.editable = False

        points = np.asarray([pt], dtype=float)

        CompoundObject.__init__(self, obj1, obj2,
                                points=points, xradius=xradius, yradius=yradius,
                                xwidth=xwidth, ywidth=ywidth, color=color,
                                linewidth=linewidth, linestyle=linestyle,
                                alpha=alpha, rot_deg=rot_deg, **kwdargs)
        OnePointTwoRadiusMixin.__init__(self)

        self.editable = True
        self.opaque = True
        self.atype = atype
        self.kind = 'annulus2r'

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)

        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, 0)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (0, self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius + self.xwidth, 0)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (0, self.yradius + self.ywidth)),
                  )
        points = self.get_data_points(points=points)
        return [move_pt,    # location
                Point(*points[0]),  # adj inner X radius
                Point(*points[1]),  # adj inner Y radius
                Point(*points[2]),  # adj X width
                Point(*points[3]),  # adj Y width
                scale_pt,
                rotate_pt,
                ]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.xradius = self.xradius
        detail.yradius = self.yradius
        detail.xwidth = self.xwidth
        detail.ywidth = self.ywidth

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        elif i == 1:
            # Adjust inner X radius
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            self.xradius = detail.xradius * scale_x
            #scalef = self.calc_scale_from_pt(pt, detail)
            # inner obj radius control pt
            #self.xradius = detail.xradius * scalef
        elif i == 2:
            # Adjust inner Y radius
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            self.yradius = detail.yradius * scale_y
            #scalef = self.calc_scale_from_pt(pt, detail)
            #self.yradius = detail.yradius * scalef
        elif i == 3:
            # Adjust X width
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            xwidth = detail.xwidth * scale_x
            # outer obj radius control pt--calculate new width
            assert xwidth > 0, ValueError("Must have a positive width")
            self.xwidth = xwidth
        elif i == 4:
            # Adjust Y width
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            ywidth = detail.ywidth * scale_y
            # outer obj radius control pt--calculate new width
            assert ywidth > 0, ValueError("Must have a positive width")
            self.ywidth = ywidth
        elif i == 5:
            # Adjust overall scale
            scalef = self.calc_scale_from_pt(pt, detail)
            self.xradius = detail.xradius * scalef
            self.yradius = detail.yradius * scalef
        elif i == 6:
            # Adjust rotation
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rotate_by_deg([delta_deg])
        else:
            raise ValueError("No point corresponding to index %d" % (i))

        self.sync_state()

    def sync_state(self):
        """Called to synchronize state (e.g. when parameters have changed).
        """
        oxradius = self.xradius + self.xwidth
        oyradius = self.yradius + self.ywidth
        if oxradius < self.xradius or oyradius < self.yradius:
            raise ValueError('Outer boundary < inner boundary')

        d = dict(points=self.points, xradius=self.xradius,
                 yradius=self.yradius, color=self.color,
                 linewidth=self.linewidth, linestyle=self.linestyle,
                 alpha=self.alpha, rot_deg=self.rot_deg,
                 coord=self.coord, crdmap=self.crdmap,
                 sky_frame=self.sky_frame)

        # update inner object
        self.objects[0].__dict__.update(d)

        # update outer object
        d['xradius'] = oxradius
        d['yradius'] = oyradius
        self.objects[1].__dict__.update(d)

    def move_to_pt(self, dst_pt):
        super(Annulus2RP, self).move_to_pt(dst_pt)

        self.set_data_points([dst_pt])


class Annulus2R(Annulus2RP):

    @classmethod
    def idraw(cls, canvas, cxt):
        xradius, yradius = np.abs(draw_offset(cxt))
        return cls(cxt.start_x, cxt.start_y, xradius, yradius,
                   **cxt.drawparams)

    def __init__(self, x, y, xradius, yradius, xwidth=None,
                 ywidth=None, atype='ellipse', color='yellow',
                 linewidth=1, linestyle='solid', alpha=1.0,
                 rot_deg=0.0, **kwdargs):
        Annulus2RP.__init__(self, (x, y), (xradius, yradius),
                            xwidth=xwidth, ywidth=ywidth, atype=atype,
                            color=color, linewidth=linewidth,
                            linestyle=linestyle, alpha=alpha,
                            rot_deg=rot_deg, **kwdargs)


class WCSAxes(CompoundObject):
    """
    Special compound object to draw WCS axes: a grid of lines of constant
    longitude and latitude, with labels.

    Parameters are:
    system: the coordinate system of the grid (e.g. 'icrs', 'galactic'), or
      None (the default) for the one chosen for the viewer (its
      ``wcs_coords`` setting, which the ``Preferences`` plugin sets for a
      channel; 'icrs' if it has none)
    format: the format of the labels, 'sexagesimal' or 'degrees', or None
      (the default) for the one chosen for the viewer (its ``wcs_display``
      setting; 'sexagesimal' if it has none)
    Optional parameters for linesize, color, etc.

    NOTE: unlike the ``system`` of a `Ruler` or a `Compass`, where None
    means the coordinate system of the image, None here means the one chosen
    for the viewer, so that the grid matches the cursor readout.

    If the image has no WCS with sky coordinates, "NO WCS" is shown in the
    middle of the viewer instead of the grid, and "BAD WCS" if its WCS fails
    to convert the coordinates, as in the cursor readout (which a viewer
    outside of the reference viewer may not have).

    A grid is kept for each viewer that the object is drawn in (e.g. a
    channel's viewer and the viewer of the ``Pan`` plugin, which share a
    canvas), as each has its own view and may have its own settings.
    """
    @classmethod
    def get_params_metadata(cls):
        return [
            Param(name='system', type=str, default=None,
                  valid=[None] + list(wcsmod.coord_types),
                  description="Coordinate system of the grid (None: the "
                  "one chosen for the viewer)"),
            Param(name='format', type=str, default=None,
                  valid=[None, 'sexagesimal', 'degrees'],
                  description="Format of the labels (None: the one chosen "
                  "for the viewer)"),
            Param(name='linewidth', type=int, default=1,
                  min=1, max=20, widget='spinbutton', incr=1,
                  description="Width of outline"),
            Param(name='linestyle', type=str, default='dash',
                  valid=['solid', 'dash'],
                  description="Style of outline (default dash)"),
            Param(name='color',
                  valid=colors_plus_none, type=_color, default='yellow',
                  description="Color of grid and text"),
            Param(name='alpha', type=float, default=1.0,
                  min=0.0, max=1.0, widget='spinfloat', incr=0.05,
                  description="Opacity of grid and text"),
            Param(name='font', type=str, default='Sans Serif',
                  description="Font family for text"),
            Param(name='fontsize', type=float, default=8.0,
                  min=8, max=72,
                  description="Font size of text (default: 8)"),
        ]

    def __init__(self, color='cyan',
                 linewidth=1, linestyle='dash', alpha=1.0,
                 font='Sans Serif', fontsize=8, system=None, format=None,
                 **kwdargs):

        # these could become supplied optional parameters, if desired
        self.show_label = True
        self.num_ra = 10
        self.num_dec = 10
        self._pix_res = 10
        self.txt_off = 4
        self.ra_angle = None
        self.dec_angle = None
        # for keeping track of changes to image and orientation
        self._cur_rot = None
        self._cur_swap = None
        self._cur_limits = ((0.0, 0.0), (0.0, 0.0))
        self._cur_images = set([])
        # the coordinate system and format that the grid was made for
        self._cur_system_format = None
        # the grid made for each viewer (see draw()), and the viewer that
        # the grid in self.objects is for
        self._grids = weakref.WeakKeyDictionary()
        self._cur_viewer = None

        CompoundObject.__init__(self,
                                color=color, alpha=alpha,
                                linewidth=linewidth, linestyle=linestyle,
                                font=font, fontsize=fontsize, system=system,
                                format=format, **kwdargs)

        self.editable = False
        self.pickable = False
        self.opaque = True
        self.kind = 'wcsaxes'

    def get_system_and_format(self, viewer):
        """
        Get the coordinate system and the format of the labels of the grid
        for `viewer`.

        Parameters
        ----------
        viewer : `~ginga.ImageView.ImageViewBase`
            The viewer that the axes are drawn in.

        Returns
        -------
        system, format : str
            ``system`` and ``format``, or the ``wcs_coords`` and
            ``wcs_display`` settings of `viewer` for those that are None.
        """
        settings = viewer.get_settings()
        # (an object made before there were these has no attributes)
        system = getattr(self, 'system', None)
        if system is None:
            system = settings.get('wcs_coords', None) or 'icrs'
        format = getattr(self, 'format', None)
        if format is None:
            format = settings.get('wcs_display', None) or 'sexagesimal'
        return system, format

    def _calc_axes(self, viewer, images, rot_deg, swapxy, limits,
                   system_format):
        self.logger.debug("recalculating axes...")
        self._cur_images = images
        self._cur_rot = rot_deg
        self._cur_swap = swapxy
        self._cur_limits = limits
        self._cur_system_format = system_format
        system, format = system_format

        image = viewer.get_image()
        if image is None:
            return []
        if (not image.has_valid_wcs() or
                getattr(image.wcs, 'coordsys', None) in ('raw', 'pixel',
                                                         'spectral')):
            self.logger.debug(
                'WCSAxes can only be displayed for image with valid WCS')
            return self._message(viewer, _tr("NO WCS"))

        x1, y1 = limits[0][:2]
        x2, y2 = limits[1][:2]
        min_imsize = min(x2 - x1, y2 - y1)
        if min_imsize <= 0:
            self.logger.debug('Cannot draw WCSAxes on image with 0 dim')
            return []

        # The range of the grid in its coordinate system, from points along
        # the edges of the view (the extremes need not be at its corners)
        boundary = _view_boundary(x1, y1, x2, y2)
        ctr = ((x1 + x2) * 0.5, (y1 + y2) * 0.5)
        try:
            lon, lat = wcs.sky_coords(image, np.vstack((boundary, [ctr])),
                                      system=system)
        except Exception as e:
            self.logger.warning('WCSAxes failed: {}'.format(str(e)))
            return self._message(viewer, _tr("BAD WCS"))
        on_sky = np.isfinite(lon) & np.isfinite(lat)
        if not np.any(on_sky):
            self.logger.warning('WCSAxes failed: the view is not on the sky')
            return []

        # unwrap the longitudes about that of the center (or of a point on
        # the sky), so that a view across longitude 0/360 has one range
        ref = lon[-1] if on_sky[-1] else lon[on_sky][0]
        lon = ref + (lon - ref + 180.0) % 360.0 - 180.0

        # a pole is in the view if the longitude winds once around it along
        # the edges of the view
        pole = 0
        if np.all(on_sky[:-1]):
            loop = np.append(lon[:-1], lon[0])
            winding = np.sum((np.diff(loop) + 180.0) % 360.0 - 180.0)
            if abs(winding) > 180.0:
                pole = 1 if np.mean(lat[:-1]) > 0 else -1

        lon, lat = lon[on_sky], lat[on_sky]
        if pole == 0:
            lon_min, lon_max = lon.min(), lon.max()
            lat_min, lat_max = lat.min(), lat.max()
        else:
            # all longitudes, from the edge nearest the equator to the pole
            lon_min, lon_max = 0.0, 360.0
            lat_min, lat_max = ((lat.min(), 90.0) if pole > 0 else
                                (-90.0, lat.max()))
        lon_size = lon_max - lon_min
        lat_size = lat_max - lat_min
        if lon_size <= 0 or lat_size <= 0:
            self.logger.debug('WCSAxes: the view has no extent on the sky')
            return []

        # Calculate positions of the lines of constant longitude and
        # latitude, at round steps (in hours, degrees and minutes and
        # seconds, or decimal degrees, as they are labeled)
        lon_kind = ('decimal' if format == 'degrees' else
                    'hms' if wcs.is_equatorial(system) else 'dms')
        lat_kind = 'decimal' if format == 'degrees' else 'dms'
        d_lon = _round_step(lon_size / (self.num_ra + 1), lon_kind)
        d_lat = _round_step(lat_size / (self.num_dec + 1), lat_kind)
        lon_arr = _steps_within(lon_min, lon_max, d_lon,
                                closed=(pole == 0))
        lat_arr = _steps_within(lat_min, lat_max, d_lat, closed=True)
        # (no line of latitude at a pole, which is a point)
        lat_arr = lat_arr[np.abs(lat_arr) < 90.0 - d_lat * 1e-6]

        # longitude/latitude step size for each vector
        d_lon_step = lon_size * self._pix_res / min_imsize
        d_lat_step = lat_size * self._pix_res / min_imsize
        if pole != 0:
            # (the lines of latitude are circles about the pole, which
            # look round with a point every 3 degrees)
            d_lon_step = min(d_lon_step, 3.0)
        # (lines of longitude stop a few pixels short of a pole, where the
        # longitude is not defined, and the data points can't be found)
        lat_lo = lat_min if pole >= 0 else -90.0 + d_lat_step * 0.5
        lat_hi = lat_max if pole <= 0 else 90.0 - d_lat_step * 0.5

        # where the search for the points of the lines starts
        guess = [((x1 + x2) * 0.5, (y1 + y2) * 0.5)]

        # Create Path objects
        objs = []
        num_failed = 0

        for cur_lon in lon_arr:
            lats = np.append(np.arange(lat_lo, lat_hi, d_lat_step), lat_hi)
            lbl = _lon_label(cur_lon, lon_kind, d_lon)
            res = self._get_path(viewer, image, np.full(len(lats), cur_lon),
                                 lats, system, guess, lbl, 1)
            if res is None:
                num_failed += 1
            else:
                objs += res
        for cur_lat in lat_arr:
            lons = np.append(np.arange(lon_min, lon_max, d_lon_step), lon_max)
            lbl = _lat_label(cur_lat, lat_kind, d_lat)
            res = self._get_path(viewer, image, lons,
                                 np.full(len(lons), cur_lat), system, guess,
                                 lbl, 0)
            if res is None:
                num_failed += 1
            else:
                objs += res

        if len(objs) == 0 and num_failed > 0:
            # the WCS failed for every line
            return self._message(viewer, _tr("BAD WCS"))
        return objs

    def _message(self, viewer, text):
        """Make the objects that show `text` (e.g. "BAD WCS") in the middle
        of `viewer`, in place of the grid."""
        from ginga.canvas.types.basic import Text

        fontsize = max(self.fontsize or 0, 14)
        text_obj = Text(0, 0, text=text, font=self.font, fontsize=fontsize,
                        color=self.color, alpha=self.alpha,
                        fillalpha=self.alpha, coord='window')
        text_obj.crdaxis = None
        # this is necessary because we are not actually adding to a canvas
        text_obj.crdmap = viewer.get_coordmap('window')
        # (the text is anchored at the left of its baseline)
        cr = viewer.renderer.setup_cr(text_obj)
        cr.set_font_from_shape(text_obj)
        wd_px, ascent, descent = cr.text_metrics(text)
        win_wd, win_ht = viewer.get_window_size()
        text_obj.x = (win_wd - wd_px) * 0.5
        text_obj.y = (win_ht + ascent - descent) * 0.5
        return [text_obj]

    def _get_path(self, viewer, image, lons, lats, system, guess, lbl, axis):
        from ginga.canvas.types.basic import Path, Text

        try:
            pts = wcs.sky_to_data(image, lons, lats, system=system,
                                  guess=guess)
        except Exception as e:
            # (None: the WCS failed for this line)
            self.logger.warning('WCSAxes failed: {}'.format(str(e)))
            return None

        (x1, y1), (x2, y2) = viewer.get_limits()
        # Don't draw outside image area: the line is drawn as the runs of
        # its points that are in the view (a line can leave the view and
        # come back, e.g. a circle of latitude about a pole)
        mask = ((pts[:, 0] >= x1) & (pts[:, 0] <= x2) &
                (pts[:, 1] >= y1) & (pts[:, 1] <= y2))
        idxs = np.flatnonzero(mask)
        runs = [run for run in np.split(idxs, np.flatnonzero(np.diff(idxs) > 1) + 1)
                if len(run) >= 2]

        if len(runs) == 0:
            self.logger.debug(
                'All WCSAxes coords ({}) out of bound in {}x{} '
                'image'.format(lbl, image.width, image.height))
            return []

        path_objs = []
        for run in runs:
            path_obj = Path(
                points=pts[run], coords='data', linewidth=self.linewidth,
                linestyle=self.linestyle, color=self.color,
                alpha=self.alpha)
            # this is necessary because we are not actually adding to a
            # canvas
            path_obj.crdmap = viewer.get_coordmap('data')
            path_objs.append(path_obj)
        # the label goes on the longest run
        pts = pts[max(runs, key=len)]

        if self.show_label:
            # Calculate label orientation and position: 45% of the way
            # along the points of the line, in the direction of the line
            # there (a line need not be straight, e.g. a circle of latitude
            # about a pole, whose ends meet)
            k = int(len(pts) * 0.45)
            (xa, ya), (xb, yb) = pts[max(k - 1, 0)], pts[min(k + 1, len(pts) - 1)]
            dx = xb - xa
            dy = yb - ya
            if dx == 0:
                # a vertical line (e.g. a line of constant longitude at a
                # round value, in an image aligned with the sky)
                m = math.inf
            else:
                m = dy / dx

            x, y = pts[k]
            if abs(m) < 1:  # x axis varying
                y += self.txt_off
            else:  # y axis varying
                x += self.txt_off

            if axis == 0:  # DEC
                user_angle = self.dec_angle
                default_rot = 0
            else:  # RA
                user_angle = self.ra_angle
                default_rot = 90

            if user_angle is None:
                try:
                    rot = math.atan(m) * 180 / math.pi
                except ValueError:
                    rot = default_rot
                rot = self._cur_rot + rot
            else:
                rot = user_angle

            if self._cur_swap:
                # axes are swapped
                rot -= 90

            text_obj = Text(x, y, text=lbl, font=self.font,
                            fontsize=self.fontsize, color=self.color,
                            alpha=self.alpha, fillalpha=self.alpha,
                            rot_deg=rot, coord='data')
            text_obj.crdaxis = axis
            # this is necessary because we are not actually adding to a canvas
            text_obj.crdmap = viewer.get_coordmap('data')

            return path_objs + [text_obj]

        else:
            return path_objs

    def clear_grids(self):
        """
        Forget the grids made for the viewers (e.g. so as not to hold on to
        their images); they are made again when the object is drawn.
        """
        self._grids.clear()
        self._cur_viewer = None
        self._cur_images = set([])
        self.objects = []

    def _all_objects(self):
        """The objects of the grids of all of the viewers."""
        objs = {id(obj): obj for obj in self.objects}
        for grid in list(self._grids.values()):
            objs.update({id(obj): obj for obj in grid['objects']})
        return list(objs.values())

    def sync_state(self):
        for obj in self._all_objects():
            if obj.kind == 'text':
                # (the message shown in place of the grid, e.g. "BAD WCS",
                # is not a label, so it isn't hidden with them)
                if self.show_label or obj.crdaxis is None:
                    obj.alpha = self.alpha
                    obj.fillalpha = self.alpha
                    obj.color = self.color
                    obj.fillcolor = self.color
                    if obj.crdaxis is not None:
                        # (the message keeps the font that it is centered
                        # for)
                        obj.font = self.font
                        obj.fontsize = self.fontsize
                    if obj.crdaxis == 0 and self.dec_angle is not None:
                        obj.rot_deg = self.dec_angle
                    elif obj.crdaxis == 1 and self.ra_angle is not None:
                        obj.rot_deg = self.ra_angle
                else:
                    # hide both the outline and the fill
                    obj.alpha = 0.0
                    obj.fillalpha = 0.0

            else:  # path
                obj.alpha = self.alpha
                obj.color = self.color
                obj.linewidth = self.linewidth
                obj.linestyle = self.linestyle

    def draw(self, viewer):
        # the grid made for this viewer, if any (a canvas can be shared by
        # viewers, e.g. a channel's and the Pan plugin's); the grid of the
        # viewer drawn last is the one in self.objects
        cur_viewer = None if self._cur_viewer is None else self._cur_viewer()
        if cur_viewer is not viewer:
            grid = self._grids.get(viewer, None)
            if grid is None:
                self._cur_images = set([])
                self._cur_rot = None
                self._cur_swap = None
                self._cur_limits = ((0.0, 0.0), (0.0, 0.0))
                self._cur_system_format = None
                self.objects = []
            else:
                self._cur_images = grid['images']
                self._cur_rot = grid['rot']
                self._cur_swap = grid['swap']
                self._cur_limits = grid['limits']
                self._cur_system_format = grid['system_format']
                self.objects = grid['objects']

        # see if we need to recalculate our grid
        canvas = viewer.get_canvas()
        vip = viewer.get_vip()
        cvs_imgs = vip.get_images([], canvas)
        images = set([cvs_img.get_image() for cvs_img in cvs_imgs])
        diff = images.difference(self._cur_images)
        update = len(diff) > 0

        cur_swap = viewer.get_transforms()[2]
        if cur_swap != self._cur_swap:
            # axes have been swapped
            update = True

        cur_rot = viewer.get_rotation()
        if cur_rot != self._cur_rot and self.show_label:
            # rotation has changed
            # TODO: for a rotation or swap axes change, it would be
            # sufficient to simply calculate the new rotation angles
            # and update all the text objects in self.objects
            update = True

        cur_limits = viewer.get_limits()
        if not np.all(np.isclose(cur_limits, self._cur_limits)):
            # limits have changed
            update = True

        if len(self.objects) == 0:
            # initial time
            update = True

        system_format = self.get_system_and_format(viewer)
        if system_format != self._cur_system_format:
            # the coordinate system or format has changed (e.g. in the
            # settings of the viewer)
            update = True

        if update:
            # only expensive recalculation of grid if needed
            self.ra_angle = None
            self.dec_angle = None
            self.objects = self._calc_axes(viewer, images, cur_rot, cur_swap,
                                           cur_limits, system_format)

        # (kept with any change made to self.objects since it was made)
        self._grids[viewer] = dict(
            images=self._cur_images, rot=self._cur_rot, swap=self._cur_swap,
            limits=self._cur_limits, system_format=self._cur_system_format,
            objects=self.objects)
        self._cur_viewer = weakref.ref(viewer)

        super(WCSAxes, self).draw(viewer)


def _view_boundary(x1, y1, x2, y2, num=20):
    """Points (N, 2) in order around the edges of the view with corners
    (`x1`, `y1`) and (`x2`, `y2`), `num` along each edge."""
    t = np.linspace(0.0, 1.0, num, endpoint=False)
    xs = np.concatenate((x1 + (x2 - x1) * t, np.full(num, x2),
                         x2 - (x2 - x1) * t, np.full(num, x1)))
    ys = np.concatenate((np.full(num, y1), y1 + (y2 - y1) * t,
                         np.full(num, y2), y2 - (y2 - y1) * t))
    return np.column_stack((xs, ys))


def _round_step(step_deg, kind):
    """The round step (in degrees) nearest above `step_deg` between the
    lines of a `WCSAxes` grid, for labels of `kind`: 'hms' (hours, minutes
    and seconds of time), 'dms' (degrees, minutes and seconds of arc) or
    'decimal' (decimal degrees)."""
    if kind == 'decimal':
        steps = [m * 10.0 ** e for e in range(-7, 1) for m in (1, 2, 5)]
        steps += [10, 15, 20, 30, 45, 90]
    else:
        # in seconds of time or of arc
        secs = [m * 10.0 ** e for e in range(-4, 0) for m in (1, 2, 5)]
        secs += [1, 2, 5, 10, 15, 20, 30, 60, 120, 300, 600, 900, 1200, 1800,
                 3600, 7200]
        if kind == 'hms':
            secs += [10800, 14400, 21600]
            steps = [sec * 15.0 / 3600.0 for sec in secs]
        else:
            secs += [18000, 36000, 54000, 72000, 108000, 162000, 324000]
            steps = [sec / 3600.0 for sec in secs]
    for step in steps:
        if step >= step_deg * (1.0 - 1e-9):
            return step
    return steps[-1]


def _steps_within(lo, hi, step, closed=True):
    """The multiples of `step` from `lo` to `hi` (including `hi` if
    `closed`)."""
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    if not closed and np.isclose(last * step, hi):
        last -= 1
    return np.arange(first, last + 1) * step


def _sexagesimal(value, step_sec, num_digits, wrap=None, signed=False):
    """Format `value` (in hours or degrees) as "D:MM[:SS[.s]]", with the
    precision of a step of `step_sec` seconds, `num_digits` digits for D,
    D taken modulo `wrap` (if given), and a sign if `signed`."""
    num_decimals = (0 if step_sec >= 1.0 else
                    int(math.ceil(-math.log10(step_sec) - 1e-9)))
    with_secs = not np.isclose(step_sec % 60.0, 0.0, atol=1e-9)
    unit = 10 ** num_decimals
    total = int(round(abs(value) * 3600.0 * unit))
    secs, total = total % (60 * unit), total // (60 * unit)
    mins, degs = total % 60, total // 60
    if wrap is not None:
        degs %= wrap
    sign = ('-' if value < 0 else '+') if signed else ''
    txt = '%s%0*d:%02d' % (sign, num_digits, degs, mins)
    if with_secs:
        if num_decimals == 0:
            txt += ':%02d' % (secs)
        else:
            txt += ':%0*.*f' % (3 + num_decimals, num_decimals, secs / unit)
    return txt


def _num_decimals(step_deg):
    """The number of decimals that labels `step_deg` (decimal degrees)
    apart need."""
    return max(0, int(math.ceil(-math.log10(step_deg) - 1e-9)))


def _lon_label(lon_deg, kind, step_deg):
    """The label of a line of constant longitude `lon_deg` of the grid of a
    `WCSAxes`, of `kind` 'hms' (in hours, for an equatorial system),
    'dms' or 'decimal' (see `_round_step`); the lines are `step_deg`
    apart."""
    lon_deg = lon_deg % 360.0
    if kind == 'decimal':
        num_decimals = _num_decimals(step_deg)
        txt = '%.*f' % (num_decimals, lon_deg)
        if float(txt) >= 360.0:
            # (e.g. 359.999 rounded up)
            txt = '%.*f' % (num_decimals, 0.0)
        return txt
    if kind == 'hms':
        return _sexagesimal(lon_deg / 15.0, step_deg * 3600.0 / 15.0, 2,
                            wrap=24)
    return _sexagesimal(lon_deg, step_deg * 3600.0, 3, wrap=360)


def _lat_label(lat_deg, kind, step_deg):
    """The label of a line of constant latitude `lat_deg` of the grid of a
    `WCSAxes`, of `kind` 'dms' or 'decimal'; the lines are `step_deg`
    apart."""
    if kind == 'decimal':
        return '%+.*f' % (_num_decimals(step_deg), lat_deg)
    return _sexagesimal(lat_deg, step_deg * 3600.0, 2, signed=True)


register_canvas_types(dict(ruler=Ruler, compass=Compass,
                           crosshair=Crosshair, annulus=Annulus,
                           annulus2r=Annulus2R, wcsaxes=WCSAxes))

# END
