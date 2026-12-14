# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
from ginga.web.pgw.ImageViewPg import CanvasView, ScrolledView
from ginga.web.pgw import Widgets


class GingaViewerWidget(Widgets.Image):
    """
    This class implements the server-side backend of the surface for a
    web-based Ginga viewer.  It uses a web socket to connect to an HTML5
    canvas with javascript callbacks in a web browser on the client.

    The viewer is created separately on the backend and connects to this
    surface via the set_viewer() method.
    """

    def __init__(self, viewer=None, width=600, height=600):
        # NOTE: width and height are ignored
        super().__init__(interactive=True, use_animation_frame=True)

        super().set_expanding(True, True)

        if viewer is None:
            viewer = CanvasView()
        self.logger = viewer.logger

        self.set_viewer(viewer)

    def set_viewer(self, viewer):
        self.logger.debug("set_viewer called")
        self.viewer = viewer

        self.viewer.set_widget(self)

    def get_viewer(self):
        return self.viewer


class GingaScrolledViewerWidget(Widgets.WidgetMixin, ScrolledView):
    """A viewer in a scrolled area, to put into a ginga widget.

    `ScrolledView` is a plain pgwidgets widget: like the other ginga
    wrappers, this mixes in what ginga's containers expect of a child
    (e.g. `extdata`, which a `TabWidget` keeps the tab's title in).
    """

    def __init__(self, viewer=None, width=600, height=600):
        # NOTE: width and height are ignored
        Widgets.WidgetMixin.__init__(self)

        if viewer is None:
            viewer = CanvasView()
        self.logger = viewer.logger

        ScrolledView.__init__(self, viewer)
