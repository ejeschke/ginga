#
# Plot.py -- Plotting function for Ginga viewer.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import matplotlib
matplotlib.use('GTK4Cairo')
from matplotlib.backends.backend_gtk4cairo import (FigureCanvasGTK4Cairo
                                                   as FigureCanvas)  # noqa
# NOTE: imported here so available when importing ginga.gw.Plot
from ginga.mplw.EventMixin import PlotEventMixin as MplPlotMixin
from ginga.gtk4w import Widgets  # noqa
from ginga import events

from gi.repository import Gtk  # noqa


class PlotCanvas(FigureCanvas):
    """A canvas that prefers a certain size, but can be made smaller.

    Parameters
    ----------
    figure : `~matplotlib.figure.Figure`
        The figure to show

    width, height : int
        The preferred (natural) size in pixels
    """
    # smallest size in pixels (the same as matplotlib uses with Qt)
    MIN_PX = 10

    def __init__(self, figure, width, height):
        self._natural_size = (width, height)
        super().__init__(figure)

    def do_measure(self, orientation, for_size):
        width, height = self._natural_size
        horizontal = (orientation == Gtk.Orientation.HORIZONTAL)
        # NOTE: -1 means there is no baseline
        return self.MIN_PX, width if horizontal else height, -1, -1


class PlotWidget(Widgets.WidgetBase):

    def __init__(self, plot, width=500, height=500):
        super(PlotWidget, self).__init__()

        self.widget = PlotCanvas(plot.get_figure(), width, height)

        if plot is not None:
            self.set_plot(plot)

    def set_plot(self, plot):
        self.plot = plot
        self.logger = plot.logger
        self.logger.debug("set_plot called")

        plot.connect_ui(self.widget)


class PlotEventMixin(MplPlotMixin):

    def scroll_event(self, event):
        button = self._get_button(event)
        # NOTE: gtk4 changed the orientation of the up and down direction
        # from Gtk3 so we have to override it here
        if event.button == 'up':
            direction = 180.0
        elif event.button == 'down':
            direction = 0.0
        amount = event.step
        modifiers = self._get_modifiers(event)

        data_x, data_y = event.xdata, event.ydata
        self.set_last_data_xy(data_x, data_y)

        num_degrees = amount  # ???
        g_event = events.ScrollEvent(button=0, state='scroll', mode=None,
                                     modifiers=modifiers,
                                     direction=direction, amount=num_degrees,
                                     data_x=data_x, data_y=data_y,
                                     viewer=self)
        return self.make_ui_callback_viewer(self, 'scroll', g_event)
