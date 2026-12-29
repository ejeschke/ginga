#
# Plot.py -- Plotting function for Ginga viewer.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import matplotlib
matplotlib.use('GTK3Cairo')
from matplotlib.backends.backend_gtk3cairo import (FigureCanvasGTK3Cairo
                                                   as FigureCanvas)  # noqa
# NOTE: imported here so available when importing ginga.gw.Plot
from ginga.mplw.EventMixin import PlotEventMixin  # noqa
from ginga.gtk3w import Widgets  # noqa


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

    def do_get_preferred_width(self):
        return self.MIN_PX, self._natural_size[0]

    def do_get_preferred_height(self):
        return self.MIN_PX, self._natural_size[1]


class PlotWidget(Widgets.WidgetBase):

    def __init__(self, plot, width=500, height=500):
        super(PlotWidget, self).__init__()

        self.widget = PlotCanvas(plot.get_figure(), width, height)
        self.viewer = None

        if plot is not None:
            self.set_plot(plot)

        self.widget.show_all()

    def set_plot(self, plot):
        self.plot = plot
        self.logger = plot.logger
        self.logger.debug("set_plot called")

        plot.connect_ui(self.widget)
