#
# Plotable.py -- Abstraction of generic plot data.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import warnings

import numpy as np

from ginga.BaseImage import ViewerObjectBase, Header
from ginga.canvas.CanvasObject import get_canvas_types


class Plotable(ViewerObjectBase):
    """Abstraction of a plot data.

    .. note:: This module is NOT thread-safe!

    """
    log_area = 'data.plot'

    # class variables for WCS can be set
    wcsClass = None
    ioClass = None

    @classmethod
    def set_wcsClass(cls, klass):
        cls.wcsClass = klass

    @classmethod
    def set_ioClass(cls, klass):
        cls.ioClass = klass

    def __init__(self, data_np=None, metadata=None, logger=None, name=None,
                 wcsclass=wcsClass, ioclass=ioClass):

        ViewerObjectBase.__init__(self, logger=logger, metadata=metadata,
                                  name=name)

        self.wcs = None
        self.io = None

        self.dc = get_canvas_types()
        self.canvas = self.dc.Canvas()
        self.set_defaults(title=None, grid=False, legend=False, clr_bg='white',
                          x_axis_label=None, y_axis_label=None,
                          x_axis_scale='linear', y_axis_scale='linear')
        self.rgb_order = 'RGBA'

        if data_np is not None:
            self.plot_line(data_np)

    def get_size(self):
        return (self.columns, self.rows)

    def get_canvas(self):
        return self.canvas

    def get_header(self, create=True, include_primary_header=None):
        # By convention, the header is stored in a dictionary
        # under the metadata keyword 'header'
        if 'header' not in self:
            if not create:
                # TODO: change to ValueError("No header found")
                raise KeyError('header')

            hdr = Header()
            self.set(header=hdr)
        else:
            hdr = self['header']

        return hdr

    def has_primary_header(self):
        return False

    def set_titles(self, title=None, x_axis=None, y_axis=None):
        if x_axis is not None:
            self.set(x_axis_label=x_axis)
        if y_axis is not None:
            self.set(y_axis_label=y_axis)
        if title is not None:
            self.set(title=title)

    def set_grid(self, tf):
        self.set(grid=tf)

    def set_legend(self, tf):
        self.set(legend=tf)

    def set_bg(self, color):
        self.set(clr_bg=color)

    def set_axes_scale(self, x_axis=None, y_axis=None):
        kwargs = dict()
        if x_axis is not None:
            kwargs['x_axis_scale'] = x_axis
        if y_axis is not None:
            kwargs['y_axis_scale'] = y_axis
        if len(kwargs) > 0:
            self.set(**kwargs)

    def clear(self):
        self.canvas.delete_all_objects()
        self.set(x_axis_label=None, y_axis_label=None, title=None,
                 grid=False, legend=False)

        self.make_callback('modified')

    def get_minmax(self, noinf=False):
        # TODO: what should this mean for a plot?
        return (0, 0)

    def load_file(self, filespec):
        raise NotImplementedError("This method is not yet implemented")

    def get_thumbnail(self, length):
        """Deprecated: do not use.  Will be removed in a future version.

        This has never produced a thumbnail of anything: it returns an
        identity matrix of the requested size, which draws as a diagonal
        line.  It is kept only so that existing callers, if there are
        any, keep working until it goes.

        To get a thumbnail of a plot, ask a viewer that can draw one --
        see `~ginga.util.viewer.ViewerBase.get_thumbnail_array`.
        """
        warnings.warn("Plotable.get_thumbnail() does not produce a "
                      "thumbnail and will be removed in a future version; "
                      "use a viewer's get_thumbnail_array() instead",
                      PendingDeprecationWarning, stacklevel=2)
        thumb_np = np.eye(length)
        return thumb_np

    def plot_line(self, points, color='black', linewidth=1,
                  alpha=1.0, name=None, tag=None):
        """Simple method to plot a line."""
        path = self.dc.Path(points, color=color, linewidth=linewidth,
                            name=name)
        self.canvas.add(path, tag=tag)

        self.make_callback('modified')

    def info_xy(self, data_x, data_y, settings):
        info = super().info_xy(data_x, data_y, settings)

        ra_txt = "%+.3f" % (data_x)
        dec_txt = "%+.3f" % (data_y)
        ra_lbl, dec_lbl = "X", "Y"

        info.update(dict(itype='plotxy', ra_txt=ra_txt, dec_txt=dec_txt,
                         ra_lbl=ra_lbl, dec_lbl=dec_lbl))
        return info
