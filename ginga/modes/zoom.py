#
# zoom.py -- mode for scaling (zooming) and panning
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import math

from ginga.modes.pan import PanMode


class ZoomMode(PanMode):
    """
    Zoom Mode enables bindings that can set the pan position
    (the center pixel) and zoom level (scale) in a Ginga image viewer.

    It differs from Pan mode in the types of scrolling and panning
    controls.

    Enter the mode by
    -----------------
    * Space, then "w"

    Exit the mode by
    ----------------
    * Esc

    Default bindings in mode
    ------------------------
    * middle drag : freely pan around the image
    * left click : set pan under the cursor and zoom in
    * right click : zoom out
    * pan gesture : zoom in/out of the image
    * Shift + pan gesture : zoom in/out of the image with origin set

    """

    def __init__(self, viewer, settings=None):
        super().__init__(viewer, settings=settings)

        self.actions = dict(
            dmod_zoom=['__w', None, 'zoom'],

            kp_zoom_fit=['zoom+backquote'],
            kp_pan_set=['zoom+p'],
            kp_pan_zoom_set=['zoom+r'],
            kp_pan_zoom_save=['zoom+z'],
            kp_pan_left=['zoom+*+left'],
            kp_pan_right=['zoom+*+right'],
            kp_pan_up=['zoom+*+up'],
            kp_pan_down=['zoom+*+down'],
            kp_pan_home=['zoom+*+home'],
            kp_pan_end=['zoom+*+end'],
            kp_pan_page_up=['zoom+*+page_up'],
            kp_pan_page_down=['zoom+*+page_down'],
            kp_center=['zoom+c'],

            sc_zoom=['zoom+scroll'],
            sc_zoom_origin=['zoom+shift+scroll'],

            ms_freepan=['zoom+middle'],
            ms_zoom_in=['zoom+left'],
            ms_zoom_out=['zoom+right', 'zoom+ctrl+left'],

            pa_zoom=['zoom+pan'],
            pa_zoom_origin=['zoom+shift+pan'],

            # speed of zooming by a pan gesture (e.g. a two-finger scroll
            # on a touchpad): the scale changes by a factor of
            # exp(0.0025 * pan_zoom_acceleration) per pixel of movement,
            # so with 1.0 a 280 pixel swipe doubles or halves the scale
            pan_zoom_acceleration=1.0)

    def __str__(self):
        return 'zoom'

    def start(self):
        self.viewer.switch_cursor('zoom')

    def stop(self):
        self.viewer.switch_cursor('pick')
        self.onscreen_message(None)

    #####  KEYBOARD ACTION CALLBACKS #####

    #####  SCROLL ACTION CALLBACKS #####

    #####  MOUSE ACTION CALLBACKS #####

    def ms_freepan(self, viewer, event, data_x, data_y):
        """A 'free' pan, where the image is panned by dragging the cursor
        towards the area you want to see in the image.  The entire image is
        pannable by dragging towards each corner of the window.
        """
        if not self.canpan:
            return False
        event.accept()

        x, y = viewer.get_last_win_xy()
        if event.state == 'move':
            data_x, data_y = self.get_new_pan(viewer, x, y,
                                              ptype=self._pantype)
            viewer.panset_xy(data_x, data_y)

        elif event.state == 'down':
            self.pan_start(viewer, ptype=1)

        else:
            self.pan_stop(viewer)

    def ms_zoom_in(self, viewer, event, data_x, data_y, msg=False):
        """Zoom in one level by a mouse click.
        """
        if not self.canzoom:
            return False
        event.accept()

        if not (event.state == 'down'):
            return

        with viewer.suppress_redraw:
            viewer.panset_xy(data_x, data_y)

            if self.settings.get('scroll_zoom_direct_scale', True):
                zoom_accel = self.settings.get('scroll_zoom_acceleration', 1.0)
                # change scale by 100%
                amount = self._scale_adjust(2.0, 15.0, zoom_accel, max_limit=4.0)
                self._scale_image(viewer, 0.0, amount, msg=msg)
            else:
                viewer.zoom_in()

            if hasattr(viewer, 'center_cursor'):
                viewer.center_cursor()
            if msg:
                self.onscreen_message(viewer.get_scale_text(),
                                      delay=1.0)

    def ms_zoom_out(self, viewer, event, data_x, data_y, msg=False):
        """Zoom out one level by a mouse click.
        """
        if not self.canzoom:
            return False
        event.accept()

        if not (event.state == 'down'):
            return

        with viewer.suppress_redraw:
            # TODO: think about whether it is the correct behavior to
            # set the pan position when zooming out
            #viewer.panset_xy(data_x, data_y)

            if self.settings.get('scroll_zoom_direct_scale', True):
                zoom_accel = self.settings.get('scroll_zoom_acceleration', 1.0)
                # change scale by 100%
                amount = self._scale_adjust(2.0, 15.0, zoom_accel, max_limit=4.0)
                self._scale_image(viewer, 180.0, amount, msg=msg)
            else:
                viewer.zoom_out()

            if hasattr(viewer, 'center_cursor'):
                viewer.center_cursor()
            if msg:
                self.onscreen_message(viewer.get_scale_text(),
                                      delay=1.0)
        return True

    ##### GESTURE ACTION CALLBACKS #####

    def pa_zoom(self, viewer, event, msg=True):
        """Interactively zoom the image by a pan gesture.
        (the back end must support gestures)
        """
        if not self.canzoom:
            return False
        event.accept()
        if event.state == 'move':
            self._pa_zoom(viewer, event, msg=msg, origin=None)

    def pa_zoom_origin(self, viewer, event, msg=True):
        """Like pa_zoom(), but pans the image as well to keep the
        coordinate under the cursor in that same position relative
        to the window.
        """
        if not self.canzoom:
            return False
        event.accept()
        if event.state == 'move':
            origin = (event.data_x, event.data_y)
            self._pa_zoom(viewer, event, msg=msg, origin=origin)

    def _pa_zoom(self, viewer, event, msg=True, origin=None):
        """Zoom in proportion to the vertical movement of a pan gesture.

        A touchpad sends a stream of small pan events for one swipe, so a
        fixed zoom step per event (as for a mouse wheel click) makes the
        zoom far too fast; here the scale follows the distance moved.
        """
        dy = float(event.delta_y)
        if dy == 0.0:
            return
        accel = self.settings.get('pan_zoom_acceleration', 1.0)
        factor = math.exp(0.0025 * accel * abs(dy))
        # same sense as a scroll: 0 deg (up) zooms in, 180 (down) out;
        # _scale_image() applies 'zoom_scroll_reverse'
        direction = 0.0 if dy > 0 else 180.0
        msg = self.settings.get('msg_zoom', msg)

        with viewer.suppress_redraw:
            if origin is not None:
                # get cartesian canvas coords of data item under cursor
                data_x, data_y = origin[:2]
                off_x, off_y = viewer.data_to_offset(data_x, data_y)
                # set the pan position to the data item
                viewer.set_pan(data_x, data_y)

            self._scale_image(viewer, direction, factor, msg=msg)

            if origin is not None:
                # now adjust the pan position to keep the offset
                data_x2, data_y2 = viewer.offset_to_data(off_x, off_y)
                dx, dy = data_x2 - data_x, data_y2 - data_y
                viewer.panset_xy(data_x - dx, data_y - dy)
