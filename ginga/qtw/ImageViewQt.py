#
# ImageViewQt.py -- a backend for Ginga using Qt widgets
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import os
import sys
import time
import tempfile
from functools import partial

import numpy as np

from ginga import ImageView, Mixins, Bindings, events
from ginga.canvas import render
from ginga.cursors import cursor_info
from ginga.qtw.QtHelp import (QtGui, QtCore, QImage, QPixmap, QCursor,
                              QPainter, QOpenGLWidget, QSurfaceFormat,
                              Timer, get_scroll_info, get_painter)
from ginga.qtw import QtHelp

from .CanvasRenderQt import CanvasRenderer

have_opengl = False
try:
    from ginga.opengl.CanvasRenderGL import CanvasRenderer as OpenGLRenderer
    from ginga.opengl.GlHelp import get_transforms
    from ginga.opengl.glsl import req

    have_opengl = True
except ImportError:
    pass

# set to True to debug window painting
DEBUG_MODE = False


class ImageViewQtError(ImageView.ImageViewError):
    pass


class RenderGraphicsView(QtGui.QGraphicsView):

    def __init__(self, *args, **kwdargs):
        super(RenderGraphicsView, self).__init__(*args, **kwdargs)

        self.viewer = None
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

    def drawBackground(self, painter, rect):
        """When an area of the window is exposed, we just copy out of the
        server-side, off-screen pixmap to that area.
        """
        pixmap = self.viewer.pixmap
        if pixmap is None:
            return
        x1, y1, x2, y2 = rect.getCoords()
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        # redraw the screen from backing pixmap
        rect = QtCore.QRect(x1, y1, width, height)
        painter.drawPixmap(rect, pixmap, rect)

    def resizeEvent(self, event):
        rect = self.geometry()
        x1, y1, x2, y2 = rect.getCoords()
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        g_event = events.ResizeEvent(width=width, height=height,
                                     viewer=self.viewer)
        self.viewer.make_callback('resize', g_event)

    def sizeHint(self):
        width, height = 300, 300
        if self.viewer is not None:
            width, height = self.viewer.get_desired_size()
        return QtCore.QSize(width, height)


class RenderWidget(QtGui.QWidget):

    def __init__(self, *args, **kwdargs):
        super(RenderWidget, self).__init__(*args, **kwdargs)

        self.viewer = None
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.setAttribute(QtCore.Qt.WA_OpaquePaintEvent)

    def paintEvent(self, event):
        """When an area of the window is exposed, we just copy out of the
        server-side, off-screen pixmap to that area.
        """
        pixmap = self.viewer.pixmap
        if pixmap is None:
            return
        rect = event.rect()
        x1, y1, x2, y2 = rect.getCoords()
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        # redraw the screen from backing pixmap
        painter = QPainter(self)
        #painter = get_painter(self)
        rect = QtCore.QRect(x1, y1, width, height)
        painter.drawPixmap(rect, pixmap, rect)
        if DEBUG_MODE:
            qimage = pixmap.toImage()
            save_debug_image(qimage, 'final_image.png', format='png')

    def resizeEvent(self, event):
        rect = self.geometry()
        x1, y1, x2, y2 = rect.getCoords()
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        g_event = events.ResizeEvent(width=width, height=height,
                                     viewer=self.viewer)
        self.viewer.make_callback('resize', g_event)

    def sizeHint(self):
        width, height = 300, 300
        if self.viewer is not None:
            width, height = self.viewer.get_desired_size()
        return QtCore.QSize(width, height)


class RenderGLWidget(QOpenGLWidget):

    @staticmethod
    def _on_destroyed(d):
        viewer, d['viewer'] = d['viewer'], None
        viewer.imgwin = None

    def __init__(self, *args, **kwdargs):
        QOpenGLWidget.__init__(self, *args, **kwdargs)

        self.viewer = None

        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.destroyed.connect(partial(RenderGLWidget._on_destroyed,
                                       self.__dict__))

        # ensure we are using correct version of opengl
        fmt = QSurfaceFormat()
        fmt.setVersion(req.major, req.minor)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        #fmt.setDefaultFormat(fmt)
        self.setFormat(fmt)

    def initializeGL(self):
        self.viewer.renderer.gl_initialize()

    def resizeGL(self, width, height):
        self.viewer.configure_window(width, height)

    def paintGL(self):
        self.viewer.renderer.gl_paint()

    def sizeHint(self):
        width, height = 300, 300
        if self.viewer is not None:
            width, height = self.viewer.get_desired_size()
        return QtCore.QSize(width, height)


class ImageViewQt(ImageView.ImageViewBase):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageView.ImageViewBase.__init__(self, logger=logger,
                                         rgbmap=rgbmap, settings=settings)

        self.needs_scrolledview = True
        if render is None:
            render = self.t_.get('render_widget', 'widget')
        self.wtype = render
        if self.wtype == 'widget':
            self.imgwin = RenderWidget()
        elif self.wtype == 'scene':
            self.scene = QtGui.QGraphicsScene()
            self.imgwin = RenderGraphicsView(self.scene)
            self.imgwin.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.imgwin.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        elif self.wtype == 'opengl':
            if not have_opengl:
                raise ImageViewQtError("Please install 'pyopengl' to use render: '%s'" % (render))
            self.imgwin = RenderGLWidget()
        else:
            raise ImageViewQtError("Undefined render type: '%s'" % (render))
        self.imgwin.viewer = self
        self.pixmap = None
        self.qimg_fmt = QImage.Format_RGB32
        # find out optimum format for backing store
        #self.qimg_fmt = QPixmap(1, 1).toImage().format()

        if self.wtype == 'opengl':
            if not have_opengl:
                raise ValueError("OpenGL imports failed")
            self.rgb_order = 'RGBA'
            self.renderer = OpenGLRenderer(self)
            # we replace some transforms in the catalog for OpenGL rendering
            self.tform = get_transforms(self)
        else:
            # Qt needs this to be in BGR(A)
            self.rgb_order = 'BGRA'
            # pick a renderer that can work with this widget; the 'qt'
            # renderer is the default and gets an offscreen QPixmap surface
            # (fast path), other renderers composite via the array path
            renderers = ['qt', 'agg', 'pil', 'opencv', 'cairo', 'vulkan']
            self.t_.set_defaults(renderer='qt')
            preferred = self.t_.get('renderer', 'qt')
            if preferred in (None, 'opengl'):
                # no preference (or opengl, which needs the GL widget) -> qt
                preferred = 'qt'
            if preferred in renderers:
                renderers.remove(preferred)
            self.possible_renderers = [preferred] + renderers
            self.choose_best_renderer()

        self.msgtimer = Timer()
        self.msgtimer.add_callback('expired',
                                   lambda timer: self.onscreen_message_off())

        # For optimized redrawing
        self._defer_task = Timer()
        self._defer_task.add_callback('expired',
                                      lambda timer: self.delayed_redraw())

    def get_widget(self):
        return self.imgwin

    def choose_renderer(self, name):
        if self.wtype == 'opengl':
            if name != 'opengl':
                raise ValueError("Only possible renderer for this widget "
                                 "is 'opengl'")
            self.renderer = OpenGLRenderer(self)
        elif name == 'qt':
            # the Qt renderer draws onto an offscreen QPixmap surface
            self.renderer = CanvasRenderer(self, surface_type='qpixmap')
        else:
            klass = render.get_render_class(name)
            self.renderer = klass(self)

    def choose_best_renderer(self):
        for name in self.possible_renderers:
            try:
                self.choose_renderer(name)
                self.logger.info("best renderer available is '{}'".format(name))
                return
            except Exception as e:
                self.logger.debug("Renderer '{}' not usable: {}".format(name, e))
                continue

        raise ImageViewQtError("No valid renderers available: {}".format(
            str(self.possible_renderers)))

    def configure_window(self, width, height):
        self.logger.debug("window size reconfigured to %dx%d" % (
            width, height))

        if hasattr(self, 'scene'):
            # By default, a QGraphicsView comes with a 1-pixel margin
            # You will get scrollbars unless you account for this
            # See http://stackoverflow.com/questions/3513788/qt-qgraphicsview-without-scrollbar
            width, height = width - 2, height - 2
            self.scene.setSceneRect(1, 1, width - 2, height - 2)
            self.imgwin.fitInView(self.scene.sceneRect(),
                                  QtCore.Qt.IgnoreAspectRatio)

        if self.wtype == 'opengl':
            pass

        elif isinstance(self.renderer.surface, QPixmap):
            # optimization when Qt is used as the renderer:
            # renderer surface is already a QPixmap
            self.pixmap = self.renderer.surface

        else:
            # If we need to build a new pixmap do it here.  We allocate one
            # twice as big as necessary to prevent having to reinstantiate it
            # all the time.  On Qt this causes unpleasant flashing in the display.
            if ((self.pixmap is None) or (self.pixmap.width() < width) or
                    (self.pixmap.height() < height)):
                pixmap = QPixmap(width * 2, height * 2)
                self.pixmap = pixmap

        self.configure(width, height)

    def get_rgb_image_as_widget(self):
        arr = self.renderer.get_surface_as_array(order=self.rgb_order)
        image = self._get_qimage(arr, self.qimg_fmt)
        return image

    def get_plain_image_as_widget(self):
        """Returns a QImage of the drawn images.
        Does not include overlaid graphics.
        """
        arr = self.getwin_array(order=self.rgb_order)
        image = self._get_qimage(arr, self.qimg_fmt)
        return image

    def save_plain_image_as_file(self, filepath, format='png', quality=90):
        """Does not include overlaid graphics.
        """
        qimg = self.get_plain_image_as_widget()
        qimg.save(filepath, format=format, quality=quality)

    def reschedule_redraw(self, time_sec):
        self._defer_task.stop()
        self._defer_task.start(time_sec)

    def make_context_current(self):
        ctx = self.imgwin.context()
        self.imgwin.makeCurrent()
        return ctx

    def prepare_image(self, cvs_img, cache, whence):
        self.renderer.prepare_image(cvs_img, cache, whence)

    def update_widget(self):
        if self.imgwin is None:
            return

        if self.wtype == 'opengl':
            pass

        elif isinstance(self.renderer.surface, QPixmap):
            # optimization when Qt is used as the renderer:
            # if renderer surface is already an offscreen QPixmap
            # then we can update the window directly from it
            if self.pixmap is not self.renderer.surface:
                self.pixmap = self.renderer.surface

            if DEBUG_MODE:
                qimage = self.pixmap.toImage()
                save_debug_image(qimage, 'offscreen_image.png', format='png')

        else:
            if self.pixmap is None:
                return

            if isinstance(self.renderer.surface, QImage):
                # optimization when Qt is used as the renderer:
                # renderer surface is already a QImage
                qimage = self.renderer.surface

            else:
                # otherwise, get the render surface as an array and
                # convert to a QImage
                try:
                    arr = self.renderer.get_surface_as_array(order='BGRA')
                    qimage = self._get_qimage(arr, QImage.Format_RGB32)

                except Exception as e:
                    self.logger.error("Error from renderer: %s" % (str(e)))
                    return

            # copy image from renderer to offscreen pixmap
            painter = get_painter(self.pixmap)

            size = self.pixmap.size()
            width, height = size.width(), size.height()

            # draw image data from buffer to offscreen pixmap
            painter.drawImage(QtCore.QRect(0, 0, width, height),
                              qimage,
                              QtCore.QRect(0, 0, width, height))

            if DEBUG_MODE:
                save_debug_image(qimage, 'offscreen_image.png', format='png')

        self.logger.debug("updating window from pixmap")
        if hasattr(self, 'scene'):
            imgwin_wd, imgwin_ht = self.get_window_size()
            self.scene.invalidate(0, 0, imgwin_wd, imgwin_ht,
                                  QtGui.QGraphicsScene.BackgroundLayer)
        else:
            self.imgwin.update()

    def _get_qimage(self, rgb_data, format):
        rgb_data = np.ascontiguousarray(rgb_data)
        ht, wd, channels = rgb_data.shape

        result = QImage(rgb_data.data, wd, ht, format)
        # Need to hang on to a reference to the array
        result.ndarray = rgb_data
        return result

    def set_cursor(self, cursor):
        if self.imgwin is not None:
            self.imgwin.setCursor(cursor)

    def make_cursor(self, curpath, x, y, size=None):
        if size is None:
            def_px_size = self.settings.get('default_cursor_length', 16)
            size = (def_px_size, def_px_size)
        image = QtHelp.get_image(curpath, size=size,
                                 adjust_width=False)
        pm = QPixmap(image)
        return QCursor(pm, x, y)

    def center_cursor(self):
        if self.imgwin is None:
            return
        win_x, win_y = self.get_center()
        w_pt = QtCore.QPoint(win_x, win_y)
        s_pt = self.imgwin.mapToGlobal(w_pt)

        # set the cursor position
        cursor = self.imgwin.cursor()
        cursor.setPos(s_pt)

    def position_cursor(self, data_x, data_y):
        if self.imgwin is None:
            return
        win_x, win_y = self.get_canvas_xy(data_x, data_y)
        w_pt = QtCore.QPoint(win_x, win_y)
        s_pt = self.imgwin.mapToGlobal(w_pt)

        # set the cursor position
        cursor = self.imgwin.cursor()
        cursor.setPos(s_pt)

    def make_timer(self):
        return Timer()

    def onscreen_message(self, text, delay=None, redraw=True):
        self.msgtimer.stop()
        self.set_onscreen_message(text, redraw=redraw)
        if delay is not None:
            self.msgtimer.start(delay)

    def take_focus(self):
        self.imgwin.setFocus()


class RenderMixin:

    def showEvent(self, event):
        self.viewer.map_event(self, event)

    def focusInEvent(self, event):
        self.viewer.focus_event(self, event, True)

    def focusOutEvent(self, event):
        self.viewer.focus_event(self, event, False)

    def enterEvent(self, event):
        self.viewer.enter_notify_event(self, event)

    def leaveEvent(self, event):
        self.viewer.leave_notify_event(self, event)

    def keyPressEvent(self, event):
        # without this we do not get key release events if the focus
        # changes to another window
        #self.grabKeyboard()
        self.viewer.key_press_event(self, event)

    def keyReleaseEvent(self, event):
        #self.releaseKeyboard()
        self.viewer.key_release_event(self, event)

    def mousePressEvent(self, event):
        self.viewer.button_press_event(self, event)

    def mouseReleaseEvent(self, event):
        self.viewer.button_release_event(self, event)

    def mouseMoveEvent(self, event):
        self.viewer.motion_notify_event(self, event)

    def wheelEvent(self, event):
        self.viewer.scroll_event(self, event)

    def event(self, event):
        # This method is a hack necessary to support touchpad gestures
        # on Qt because it does not support specific method overrides.
        # Instead we have to override the generic event handler, look
        # explicitly for gesture events.
        if event.type() == QtCore.QEvent.Gesture:
            return self.viewer.gesture_event(self, event)
        if event.type() == QtCore.QEvent.NativeGesture:
            if self.viewer.native_gesture_event(self, event):
                return True
        return super(RenderMixin, self).event(event)

    def dragEnterEvent(self, event):
        #if event.mimeData().hasFormat('text/plain'):
        #    event.accept()
        #else:
        #    event.ignore()
        event.accept()

    def dragMoveEvent(self, event):
        #if event.mimeData().hasFormat('text/plain'):
        #    event.accept()
        #else:
        #    event.ignore()
        event.accept()

    def dropEvent(self, event):
        self.viewer.drop_event(self, event)


class RenderWidgetZoom(RenderMixin, RenderWidget):
    pass


class RenderGraphicsViewZoom(RenderMixin, RenderGraphicsView):
    pass


class RenderGLWidgetZoom(RenderMixin, RenderGLWidget):
    pass


class QtEventMixin:

    def __init__(self):
        imgwin = self.imgwin
        imgwin.setFocusPolicy(QtCore.Qt.FocusPolicy(
                              QtCore.Qt.TabFocus |
                              QtCore.Qt.ClickFocus |
                              QtCore.Qt.StrongFocus |
                              QtCore.Qt.WheelFocus))
        imgwin.setMouseTracking(True)
        imgwin.setAcceptDrops(True)
        # enable gesture handling
        imgwin.grabGesture(QtCore.Qt.PinchGesture)
        # Some of these are not well supported (read "just don't get
        # recognized") by Qt and aren't the same as standard platform
        # touchpad gestures anyway
        #imgwin.grabGesture(QtCore.Qt.PanGesture)
        #imgwin.grabGesture(QtCore.Qt.SwipeGesture)
        #imgwin.grabGesture(QtCore.Qt.TapGesture)
        #imgwin.grabGesture(QtCore.Qt.TapAndHoldGesture)

        # A touchpad pinch under Wayland (and X11 with XInput 2.4) does not
        # produce a QPinchGesture; it arrives as native gesture events,
        # which we turn into pinch callbacks.  On macOS Qt makes a
        # QPinchGesture out of those same native events, so handling them
        # there as well would apply every pinch twice.
        self._use_native_gestures = (sys.platform != 'darwin')
        # cumulative rotation (deg) of a native pinch, None if not pinching
        self._native_pinch_rot = None

        # Define cursors
        cursor_names = cursor_info.get_cursor_names()
        def_px_size = self.settings.get('default_cursor_length', 16)
        for curname in cursor_names:
            curinfo = cursor_info.get_cursor_info(curname)
            wd_px = int(curinfo.scale_width * def_px_size)
            ht_px = int(curinfo.scale_height * def_px_size)
            pt_x = int(curinfo.point_x_pct * wd_px)
            pt_y = int(curinfo.point_y_pct * ht_px)
            cur = self.make_cursor(curinfo.path, pt_x, pt_y,
                                   size=(wd_px, ht_px))
            self.define_cursor(curinfo.name, cur)

        # for qt key handling
        self._keytbl = {
            '`': 'backquote',
            '"': 'doublequote',
            "'": 'singlequote',
            '\\': 'backslash',
            ' ': 'space',
        }
        self._fnkeycodes = [QtCore.Qt.Key_F1, QtCore.Qt.Key_F2,
                            QtCore.Qt.Key_F3, QtCore.Qt.Key_F4,
                            QtCore.Qt.Key_F5, QtCore.Qt.Key_F6,
                            QtCore.Qt.Key_F7, QtCore.Qt.Key_F8,
                            QtCore.Qt.Key_F9, QtCore.Qt.Key_F10,
                            QtCore.Qt.Key_F11, QtCore.Qt.Key_F12,
                            ]

        self._modifiers = frozenset([])

        for name in ('motion', 'button-press', 'button-release',
                     'key-press', 'key-release', 'drag-drop',
                     'scroll', 'map', 'focus', 'enter', 'leave',
                     'pinch', 'pan',  # 'swipe', 'tap'
                     ):
            self.enable_callback(name)

    def transkey(self, keycode, keyname):
        self.logger.debug("keycode=%d keyname='%s'" % (
            keycode, keyname))
        if keycode in [QtCore.Qt.Key_Control]:
            return 'control_l'
        if keycode in [QtCore.Qt.Key_Shift]:
            return 'shift_l'
        if keycode in [QtCore.Qt.Key_Alt]:
            return 'alt_l'
        if keycode in [QtCore.Qt.Key_Up]:
            return 'up'
        if keycode in [QtCore.Qt.Key_Down]:
            return 'down'
        if keycode in [QtCore.Qt.Key_Left]:
            return 'left'
        if keycode in [QtCore.Qt.Key_Right]:
            return 'right'
        if keycode in [QtCore.Qt.Key_PageUp]:
            return 'page_up'
        if keycode in [QtCore.Qt.Key_PageDown]:
            return 'page_down'
        if keycode in [QtCore.Qt.Key_Home]:
            return 'home'
        if keycode in [QtCore.Qt.Key_End]:
            return 'end'
        if keycode in [QtCore.Qt.Key_Insert]:
            return 'insert'
        if keycode in [QtCore.Qt.Key_Delete]:
            return 'delete'
        # if keycode in [QtCore.Qt.Key_Super_L]:
        #     return 'super_l'
        # if keycode in [QtCore.Qt.Key_Super_R]:
        #     return 'super_r'
        if keycode in [QtCore.Qt.Key_Escape]:
            return 'escape'
        # Control key on Mac keyboards and "Windows" key under Linux
        if keycode in [16777250]:
            return 'meta_right'
        if keycode in self._fnkeycodes:
            index = self._fnkeycodes.index(keycode)
            return 'f%d' % (index + 1)

        try:
            return self._keytbl[keyname.lower()]

        except KeyError:
            return keyname

    def get_key_table(self):
        return self._keytbl

    def map_event(self, widget, event):
        rect = widget.geometry()
        x1, y1, x2, y2 = rect.getCoords()
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        self.switch_cursor('pick')

        g_event = events.MapEvent(state='mapped', width=width,
                                  height=height, viewer=self)
        return self.make_callback('map', g_event)

    def focus_event(self, widget, event, has_focus):
        g_event = events.FocusEvent(state='focus', mode=None,
                                    focus=has_focus, viewer=self)
        return self.make_callback('focus', g_event)

    def _get_pos(self, event):
        if hasattr(event, 'position'):
            pos = event.position()
            return pos.x(), pos.y()
        elif hasattr(event, 'pos'):
            pos = event.pos()
            return pos.x(), pos.y()
        else:
            return 0, 0

    def enter_notify_event(self, widget, event):
        # NOTE: recent versions of Qt don't seem to support getting the
        # position from a QFocusEvent
        #self.last_win_x, self.last_win_y = self._get_pos(event)
        self.check_cursor_location()

        enter_focus = self.t_.get('enter_focus', False)
        if enter_focus:
            widget.setFocus()

        g_event = events.EnterLeaveEvent(state='enter', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('enter', g_event)

    def leave_notify_event(self, widget, event):
        self.logger.debug("leaving widget...")
        g_event = events.EnterLeaveEvent(state='leave', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('leave', g_event)

    def key_press_event(self, widget, event):
        keyname = event.key()
        keyname2 = "%s" % (event.text())
        keyname = self.transkey(keyname, keyname2)
        self.logger.debug("key press event, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='down', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-press', g_event)

    def key_release_event(self, widget, event):
        keyname = event.key()
        keyname2 = "%s" % (event.text())
        keyname = self.transkey(keyname, keyname2)
        self.logger.debug("key release event, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='up', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-release', g_event)

    def button_press_event(self, widget, event):
        buttons = event.buttons()
        x, y = self._get_pos(event)
        self.last_win_x, self.last_win_y = x, y

        button = 0
        if buttons & QtCore.Qt.LeftButton:
            button |= 0x1
        if buttons & QtCore.Qt.MiddleButton:
            button |= 0x2
        if buttons & QtCore.Qt.RightButton:
            button |= 0x4
        if buttons & QtCore.Qt.BackButton:
            button |= 0x8
        if buttons & QtCore.Qt.ForwardButton:
            button |= 0x10
        self.logger.debug("button down event at %dx%d, button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='down', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-press', g_event)

    def button_release_event(self, widget, event):
        # note: for mouseRelease this needs to be button(), not buttons()!
        buttons = event.button()
        x, y = self._get_pos(event)
        self.last_win_x, self.last_win_y = x, y

        button = 0
        if buttons & QtCore.Qt.LeftButton:
            button |= 0x1
        if buttons & QtCore.Qt.MiddleButton:
            button |= 0x2
        if buttons & QtCore.Qt.RightButton:
            button |= 0x4
        if buttons & QtCore.Qt.BackButton:
            button |= 0x8
        if buttons & QtCore.Qt.ForwardButton:
            button |= 0x10

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='up', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-release', g_event)

    def motion_notify_event(self, widget, event):

        if self.is_redraw_pending():
            # NOTE: this hack works around a bug in Qt5 (ver < 5.6.2)
            # where mouse motion events are not compressed properly,
            # causing many events to build up in the queue and slowing
            # down the viewer due to each one forcing a redraw.
            # This test tells us there is a deferred redraw waiting;
            # discard any motion events until the redraw happens.
            return True

        buttons = event.buttons()
        x, y = self._get_pos(event)
        self.last_win_x, self.last_win_y = x, y

        button = 0
        if buttons & QtCore.Qt.LeftButton:
            button |= 0x1
        if buttons & QtCore.Qt.MiddleButton:
            button |= 0x2
        if buttons & QtCore.Qt.RightButton:
            button |= 0x4

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='move', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'motion', g_event)

    def scroll_event(self, widget, event):
        x, y = self._get_pos(event)
        # accept event here so it doesn't get propagated to parent
        event.accept()
        self.last_win_x, self.last_win_y = x, y

        data_x, data_y = self.check_cursor_location()

        # NOTE: for future use in distinguishing mouse wheel vs.
        # touchpad events
        src = QtHelp.get_scroll_event_source(event)
        if src == 'touchpad':
            point = event.pixelDelta()
            dx, dy = point.x(), point.y()

            # Synthesize this as a pan gesture event
            return self._synth_pan(dx, dy, data_x, data_y)

        num_degrees, direction = get_scroll_info(event)
        self.logger.debug("scroll deg={} direction={}".format(
            num_degrees, direction))

        return self._scroll_event(direction, num_degrees, data_x, data_y)

    def gesture_event(self, widget, event):
        gesture = event.gestures()[0]
        state = gesture.state()
        if state == QtCore.Qt.GestureStarted:
            gstate = 'start'
        elif state == QtCore.Qt.GestureUpdated:
            gstate = 'move'
        elif state == QtCore.Qt.GestureFinished:
            gstate = 'stop'
        elif state == QtCore.Qt.GestureCancelled:
            gstate = 'stop'

        # dispatch on gesture type
        gtype = event.gesture(QtCore.Qt.SwipeGesture)
        if gtype:
            self.gs_swiping(event, gesture, gstate)
            return True
        gtype = event.gesture(QtCore.Qt.PanGesture)
        if gtype:
            self.gs_panning(event, gesture, gstate)
            return True
        gtype = event.gesture(QtCore.Qt.PinchGesture)
        if gtype:
            self.gs_pinching(event, gesture, gstate)
            return True
        # gtype = event.gesture(QtCore.Qt.TapGesture)
        # if gtype:
        #     self.gs_tapping(event, gesture, gstate)
        #     return True
        # gtype = event.gesture(QtCore.Qt.TapAndHoldGesture)
        # if gtype:
        #     self.gs_pressing(event, gesture, gstate)
        #     return True
        return True

    def gs_swiping(self, event, gesture, gstate):
        if gstate == 'stop':
            _hd = gesture.horizontalDirection()
            hdir = None
            if _hd == QtGui.QSwipeGesture.Left:
                hdir = 'left'
                direction = -90.0
            elif _hd == QtGui.QSwipeGesture.Right:
                hdir = 'right'
                direction = 90.0

            _vd = gesture.verticalDirection()
            vdir = None
            if _vd == QtGui.QSwipeGesture.Up:
                vdir = 'up'
                direction = 0.0
            elif _vd == QtGui.QSwipeGesture.Down:
                vdir = 'down'
                direction = 180.0

            self.logger.debug("swipe gesture hdir=%s vdir=%s" % (
                hdir, vdir))
            amount = 1.0
        else:
            direction, amount = 0.0, 0.0

        g_event = events.SwipeEvent(button=0, state=gstate, mode=None,
                                    modifiers=self._modifiers,
                                    direction=direction, amount=amount,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'swipe', g_event)

    def gs_pinching(self, event, gesture, gstate):
        rot = gesture.rotationAngle()
        scale = gesture.scaleFactor()
        self.logger.debug("pinch gesture rot=%f scale=%f state=%s" % (
            rot, scale, gstate))

        g_event = events.PinchEvent(button=0, state=gstate, mode=None,
                                    modifiers=self._modifiers,
                                    rot_deg=rot, scale=scale,
                                    data_x=self.last_data_x,
                                    data_y=self.last_data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'pinch', g_event)

    # Low-level gesture events (see ginga.events)

    def _scroll_event(self, direction, amount, data_x, data_y):
        g_event = events.ScrollEvent(button=0, state='scroll', mode=None,
                                     modifiers=self._modifiers,
                                     direction=direction, amount=amount,
                                     data_x=data_x, data_y=data_y,
                                     viewer=self)
        return self.make_ui_callback_viewer(self, 'scroll', g_event)

    def _synth_pan(self, dx, dy, data_x, data_y):
        """Send a touchpad scroll as a pan gesture (start, move, stop)."""
        res = False
        for state, _dx, _dy in (('start', 0, 0), ('move', dx, dy),
                                ('stop', 0, 0)):
            g_event = events.PanEvent(button=0, state=state, mode=None,
                                      modifiers=self._modifiers,
                                      delta_x=_dx, delta_y=_dy,
                                      data_x=data_x, data_y=data_y,
                                      viewer=self)
            res = self.make_ui_callback_viewer(self, 'pan', g_event)
        return res

    def _pinch_event(self, state, rot_deg, scale):
        g_event = events.PinchEvent(button=0, state=state, mode=None,
                                    modifiers=self._modifiers,
                                    rot_deg=rot_deg, scale=scale,
                                    data_x=self.last_data_x,
                                    data_y=self.last_data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'pinch', g_event)

    def native_gesture_event(self, widget, event):
        """Turn a touchpad's native zoom/rotate gesture into pinch callbacks.

        Each ZoomNativeGesture carries the change in scale since the last
        one, each RotateNativeGesture the change in angle (deg); the pinch
        callback takes an incremental scale factor and a rotation measured
        from the start of the gesture, as QPinchGesture reports them.
        Native pan gestures (the drift of the fingers during a pinch) are
        ignored: a two-finger scroll arrives as wheel events.
        Returns True if the event was handled.
        """
        if not self._use_native_gestures:
            return False

        gtype = event.gestureType()
        Qt = QtCore.Qt

        if gtype == Qt.BeginNativeGesture:
            self._native_pinch_rot = None
            return True

        if gtype == Qt.EndNativeGesture:
            if self._native_pinch_rot is None:
                return True
            rot, self._native_pinch_rot = self._native_pinch_rot, None
            self.logger.debug("native pinch stop rot=%f" % (rot))
            return self._pinch_event('stop', rot, 1.0)

        if gtype not in (Qt.ZoomNativeGesture, Qt.RotateNativeGesture):
            return False

        if self._native_pinch_rot is None:
            # a Begin is not always delivered to us, so start here
            self._native_pinch_rot = 0.0
            self._pinch_event('start', 0.0, 1.0)

        value = event.value()
        if gtype == Qt.ZoomNativeGesture:
            scale = 1.0 + value
        else:
            scale = 1.0
            self._native_pinch_rot += value
        rot = self._native_pinch_rot

        self.logger.debug("native pinch rot=%f scale=%f" % (rot, scale))
        self._pinch_event('move', rot, scale)
        event.accept()
        return True

    def gs_panning(self, event, gesture, gstate):
        d = gesture.delta()
        dx, dy = d.x(), d.y()
        self.logger.debug("pan gesture dx=%f dy=%f state=%s" % (
            dx, dy, gstate))

        g_event = events.PanEvent(button=0, state=gstate, mode=None,
                                  modifiers=self._modifiers,
                                  delta_x=dx, delta_y=dy,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'pan', g_event)

    def gs_tapping(self, event, gesture, gstate):
        self.logger.debug("tapping gesture state=%s" % (
            gstate))

    def gs_pressing(self, event, gesture, gstate):
        self.logger.debug("pressing gesture state=%s" % (
            gstate))

    def drop_event(self, widget, event):
        dropdata = event.mimeData()
        formats = list(map(str, list(dropdata.formats())))
        self.logger.debug("available formats of dropped data are %s" % (
            formats))
        # common elements for a drop
        drop = events.DropEvent()
        data_x, data_y = self.check_cursor_location()
        pos = event.pos()
        drop.set(timestamp=time.time(), x=pos.x(), y=pos.y(),
                 data_x=data_x, data_y=data_y)

        if "text/thumb" in formats:
            thumbstr = str(dropdata.data("text/thumb"), encoding='ascii')
            drop.set_text(thumbstr)
            drop.set(types='text/thumb')
            self.logger.debug("dropped thumb(s): %s" % (str(thumbstr)))
        elif dropdata.hasUrls():
            urls = list(dropdata.urls())
            data = [str(url.toString()) for url in urls]
            drop.set_uris(data)
            self.logger.debug("dropped filename(s): %s" % (str(data)))
        elif "text/plain" in formats:
            drop.set_text(dropdata.text())
            drop.set(types='text/plain')
            self.logger.debug("dropped text")
        else:
            # No format that we understand--just pass it along
            ## data = dropdata.data(formats[0])
            self.logger.error("dropped data we don't recognize")
            event.setAccepted(False)
            return

        event.setAccepted(True)
        #event.acceptProposedAction()
        self.make_ui_callback_viewer(self, 'drag-drop', drop)


class ImageViewEvent(Mixins.UIMixin, QtEventMixin, ImageViewQt):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageViewQt.__init__(self, logger=logger, rgbmap=rgbmap,
                             settings=settings, render=render)

        # replace the widget our parent provided
        if self.wtype == 'opengl':
            imgwin = RenderGLWidgetZoom()
        elif self.wtype == 'scene':
            imgwin = RenderGraphicsViewZoom()
            imgwin.setScene(self.scene)
        else:
            imgwin = RenderWidgetZoom()

        imgwin.viewer = self
        self.imgwin = imgwin

        Mixins.UIMixin.__init__(self)
        QtEventMixin.__init__(self)


class ImageViewZoom(ImageViewEvent):

    # class variables for binding map and bindings can be set
    bindmapClass = Bindings.BindingMapper
    bindingsClass = Bindings.ImageViewBindings

    @classmethod
    def set_bindingsClass(cls, klass):
        cls.bindingsClass = klass

    @classmethod
    def set_bindmapClass(cls, klass):
        cls.bindmapClass = klass

    def __init__(self, logger=None, settings=None, rgbmap=None,
                 render='widget',
                 bindmap=None, bindings=None):
        ImageViewEvent.__init__(self, logger=logger, settings=settings,
                                rgbmap=rgbmap, render=render)

        self.ui_set_active(True, viewer=self)

        if bindmap is None:
            bindmap = ImageViewZoom.bindmapClass(self.logger)
        self.bindmap = bindmap
        bindmap.register_for_events(self)

        if bindings is None:
            bindings = ImageViewZoom.bindingsClass(self.logger)
        self.set_bindings(bindings)

    def get_bindmap(self):
        return self.bindmap

    def get_bindings(self):
        return self.bindings

    def set_bindings(self, bindings):
        self.bindings = bindings
        bindings.set_bindings(self)


class CanvasView(ImageViewZoom):
    """A Ginga viewer for viewing 2D slices of image data."""

    def __init__(self, logger=None, settings=None, rgbmap=None,
                 render='widget',
                 bindmap=None, bindings=None):
        ImageViewZoom.__init__(self, logger=logger, settings=settings,
                               rgbmap=rgbmap, render=render,
                               bindmap=bindmap, bindings=bindings)

        # Needed for UIMixin to propagate events correctly
        self.objects = [self.private_canvas]

    def set_canvas(self, canvas, private_canvas=None):
        super(CanvasView, self).set_canvas(canvas,
                                           private_canvas=private_canvas)

        self.objects[0] = self.private_canvas


class ScrolledView(QtGui.QAbstractScrollArea):
    """A class that can take a viewer as a parameter and add scroll bars
    that respond to the pan/zoom levels.
    """

    def __init__(self, viewer, parent=None):
        self.viewer = viewer
        super(ScrolledView, self).__init__(parent=parent)

        self._bar_status = dict(horizontal='on', vertical='on')
        # the window jiggles annoyingly as the scrollbar is alternately
        # shown and hidden if we use the default "as needed" policy, so
        # default to always showing them (user can change this after
        # calling the constructor, if desired)
        self.scroll_bars(horizontal='on', vertical='on')

        self._adjusting = False
        self._scrolling = False
        self.pad = 0
        self.range_h = 10000
        self.range_v = 10000
        self.upper_h = self.range_h
        self.upper_v = self.range_v

        # reparent the viewer widget
        vp = self.viewport()
        self.v_w = viewer.get_widget()
        self.v_w.setParent(vp)

        hsb = self.horizontalScrollBar()
        hsb.setTracking(True)
        hsb.setRange(0, self.upper_h)
        hsb.setSingleStep(1)
        vsb = self.verticalScrollBar()
        vsb.setRange(0, self.upper_v)
        vsb.setSingleStep(1)
        vsb.setTracking(True)

        self.viewer.add_callback('redraw', self._calc_scrollbars)
        self.viewer.add_callback('limits-set',
                                 lambda v, l: self._calc_scrollbars(v, 0))

    def get_widget(self):
        return self

    def resizeEvent(self, event):
        """Override from QAbstractScrollArea.
        Resize the viewer widget when the viewport is resized."""
        vp = self.viewport()
        rect = vp.geometry()
        x1, y1, x2, y2 = rect.getCoords()
        width = x2 - x1 + 1
        height = y2 - y1 + 1

        self.v_w.resize(width, height)

    def _calc_scrollbars(self, viewer, whence):
        """Calculate and set the scrollbar handles from the pan and
        zoom positions.
        """
        if self._scrolling or whence > 0:
            return

        # flag that suppresses a cyclical callback
        self._adjusting = True
        try:
            res = self.viewer.calc_pan_pct(pad=self.pad)
            if res is None:
                return

            hsb = self.horizontalScrollBar()
            vsb = self.verticalScrollBar()

            page_h, page_v = (int(round(res.thm_pct_x * self.range_h)),
                              int(round(res.thm_pct_y * self.range_v)))
            hsb.setPageStep(page_h)
            vsb.setPageStep(page_v)

            # (no travel if all of it is visible)
            upper_h = max(0, self.range_h - page_h)
            upper_v = max(0, self.range_v - page_v)
            hsb.setRange(0, upper_h)
            vsb.setRange(0, upper_v)
            self.upper_h, self.upper_v = upper_h, upper_v

            val_h, val_v = (int(round(res.scr_pct_x * self.upper_h)),
                            int(round((1.0 - res.scr_pct_y) * self.upper_v)))
            hsb.setValue(val_h)
            vsb.setValue(val_v)

        finally:
            self._adjusting = False

    def scrollContentsBy(self, dx, dy):
        """Override from QAbstractScrollArea.
        Called when the scroll bars are adjusted by the user.
        """
        if self._adjusting:
            return

        self._scrolling = True
        try:
            res = self.viewer.calc_pan_pct(pad=self.pad)
            if res is None:
                return
            pct_x, pct_y = res.scr_pct_x, res.scr_pct_y

            # Only adjust pan setting for axes that have changed
            if dx != 0 and self.upper_h > 0:
                hsb = self.horizontalScrollBar()
                pos_x = float(hsb.value())
                pct_x = pos_x / float(self.upper_h)
            if dy != 0 and self.upper_v > 0:
                vsb = self.verticalScrollBar()
                pos_y = float(vsb.value())
                # invert Y pct because of orientation of scrollbar
                pct_y = 1.0 - (pos_y / float(self.upper_v))

            self.viewer.pan_by_scroll_pct(pct_x, pct_y, pad=self.pad)

            # This shouldn't be necessary, but seems to be
            self.viewer.redraw(whence=0)

        finally:
            self._scrolling = False

    def wheelEvent(self, event):
        # override because wheel events on viewport widget should not
        # be processed by these scroll bars
        event.accept()

    def scroll_bars(self, horizontal='on', vertical='on'):
        self._bar_status.update(dict(horizontal=horizontal,
                                     vertical=vertical))
        if horizontal == 'on':
            self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOn)
        elif horizontal == 'off':
            self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        elif horizontal == 'auto':
            self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        else:
            raise ValueError("Bad scroll bar option: '%s'; should be one of ('on', 'off' or 'auto')" % (horizontal))

        if vertical == 'on':
            self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOn)
        elif vertical == 'off':
            self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        elif vertical == 'auto':
            self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        else:
            raise ValueError("Bad scroll bar option: '%s'; should be one of ('on', 'off' or 'auto')" % (vertical))

    def get_scroll_bars_status(self):
        return self._bar_status


def save_debug_image(qimage, filename, format='png'):
    path = os.path.join(tempfile.gettempdir(), filename)
    qimage.save(path, format=format)
