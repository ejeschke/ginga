#
# CvHelp.py -- help classes for the Cv drawing
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.

import math

import numpy as np
import cv2

from ginga.pilw import PilHelp


class CvContext:
    """Drawing operations on a numpy array.

    Text is drawn with Pillow, as the fonts of OpenCV are in an optional
    module that isn't in all of its packages.

    Parameters
    ----------
    canvas : ndarray
        The (height, width, 3) array of 8-bit colors to draw on
    """

    def __init__(self, canvas):
        self.canvas = canvas

    def set_canvas(self, canvas):
        self.canvas = canvas

    def _draw(self, paint, points, margin, draw_fn):
        """Draw something, blending it with what is beneath it.

        Parameters
        ----------
        paint : `~ginga.canvas.render.Line` or `~ginga.canvas.render.Fill`
            Has the color and alpha to draw with

        points : ndarray
            (N, 2) array of the points that the drawing extends to

        margin : int
            How far the drawing can extend beyond `points`, in pixels

        draw_fn : function
            Called with the color, to draw on the canvas
        """
        color, alpha = paint.render.color[:3], paint._color_4tup[3]
        if alpha <= 0.0:
            return
        if alpha >= 1.0:
            draw_fn(color)
            return

        # OpenCV replaces the pixels that it draws on: blend the part that
        # was drawn on with what was there before
        ht, wd = self.canvas.shape[:2]
        x1, y1 = np.clip(points.min(axis=0) - margin, 0, (wd, ht))
        x2, y2 = np.clip(points.max(axis=0) + margin + 1, 0, (wd, ht))
        if x1 >= x2 or y1 >= y2:
            return
        region = self.canvas[y1:y2, x1:x2]
        before = region.copy()
        draw_fn(color)
        region[...] = cv2.addWeighted(region, alpha, before, 1.0 - alpha, 0.0)

    def image(self, pt, rgb_arr):
        # TODO: is there a faster way to copy this array in?
        cx, cy = pt[:2]
        daht, dawd, depth = rgb_arr.shape

        self.canvas[cy:cy + daht, cx:cx + dawd, :] = rgb_arr

    def text(self, pt, text, font, paint, rot_deg=0.0):
        """Draw text.

        Parameters
        ----------
        pt : tuple of (x, y)
            The left end of the baseline of the text

        text : str
            The text to draw

        font : `~ginga.canvas.render.Font`
            The font to draw it in

        paint : `~ginga.canvas.render.Line` or `~ginga.canvas.render.Fill`
            Has the color and alpha to draw with, or None to draw nothing

        rot_deg : float
            The angle to rotate the text about `pt`, counter-clockwise
        """
        if font is None or paint is None or len(text) == 0:
            return
        x, y = int(round(pt[0])), int(round(pt[1]))

        # how much of each pixel is covered by the text
        tile, wd, ht, dx, dy = PilHelp.rasterize_text(text, font.render.font)
        cover = tile[..., 3]

        if rot_deg != 0.0:
            # (y increases downward)
            cos = math.cos(math.radians(rot_deg))
            sin = math.sin(math.radians(rot_deg))
            rot = np.array([[cos, sin], [-sin, cos]])
            corners = np.array([(dx, dy), (dx + wd, dy), (dx, dy + ht),
                                (dx + wd, dy + ht)]) @ rot.T
            x1, y1 = np.floor(corners.min(axis=0)).astype(int)
            x2, y2 = np.ceil(corners.max(axis=0)).astype(int) + 1
            shift = rot @ (dx, dy) - (x1, y1)
            cover = cv2.warpAffine(cover, np.column_stack([rot, shift]),
                                   (int(x2 - x1), int(y2 - y1)),
                                   flags=cv2.INTER_LINEAR)
            dx, dy = int(x1), int(y1)

        # the part of the text that is inside the canvas
        ht, wd = cover.shape
        x, y = x + dx, y + dy
        x1, y1 = max(x, 0), max(y, 0)
        x2 = min(x + wd, self.canvas.shape[1])
        y2 = min(y + ht, self.canvas.shape[0])
        if x1 >= x2 or y1 >= y2:
            return
        cover = cover[y1 - y:y2 - y, x1 - x:x2 - x, np.newaxis]
        alpha = cover * (paint._color_4tup[3] / 255.0)
        region = self.canvas[y1:y2, x1:x2]
        color = np.array(paint.render.color[:3])
        region[...] = np.rint(region * (1.0 - alpha) + color * alpha)

    def line(self, pt1, pt2, line):
        self.path([pt1, pt2], line)

    def circle(self, pt, radius, line, fill):
        center = (int(round(pt[0])), int(round(pt[1])))
        radius = int(radius)
        pts = np.array([center])
        if fill is not None:
            self._draw(fill, pts, radius + 1,
                       lambda color: cv2.circle(self.canvas, center, radius,
                                                color, -1))
        if line is not None and line.linewidth > 0:
            lwd = max(1, int(line.linewidth))
            self._draw(line, pts, radius + lwd + 1,
                       lambda color: cv2.circle(self.canvas, center, radius,
                                                color, lwd))

    def polygon(self, points, line, fill):
        if fill is not None:
            pts = self._get_pts(points)
            self._draw(fill, pts, 1,
                       lambda color: cv2.fillPoly(self.canvas, [pts], color))
        self.path(points, line, closed=True)

    def path(self, points, line, closed=False):
        if line is None or line.linewidth <= 0:
            return
        pts = self._get_pts(points)
        lwd = max(1, int(line.linewidth))
        self._draw(line, pts, lwd + 1,
                   lambda color: cv2.polylines(self.canvas, [pts], closed,
                                               color, lwd))

    def _get_pts(self, points):
        return np.rint(np.asarray(points)[:, :2]).astype(np.int32)


# END
