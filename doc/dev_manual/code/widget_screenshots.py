#! /usr/bin/env python
#
# widget_screenshots.py -- make the figures for the "Widgets" chapter of the
#    developer's manual
#
"""
Make the screenshots of the wrapped widgets for the developer's manual.

Usage (from the folder doc/dev_manual)::

    $ QT_QPA_PLATFORM=offscreen python code/widget_screenshots.py [name ...]

With no names, all of the figures are made.  They are written to the folder
"figures", as "widget_<name>.png".  This needs a Qt binding (the figures in
the manual were made with PySide6).
"""
import atexit
import logging
import os
import shutil
import sys
import tempfile

from ginga import toolkit
toolkit.use('qt')

from ginga.gw import Widgets  # noqa: E402
from ginga.misc import Bunch  # noqa: E402
from ginga.util.paths import icondir  # noqa: E402

figdir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      os.pardir, 'figures')

logger = logging.getLogger('widget_screenshots')

stars = [('Vega', 279.235, 38.784, 0.03, True),
         ('Deneb', 310.358, 45.280, 1.25, False),
         ('Altair', 297.696, 8.868, 0.76, True)]
star_keys = ('name', 'ra', 'dec', 'mag', 'use')
star_columns = [('Name', 'name'), ('RA', 'ra', 'float'),
                ('DEC', 'dec', 'float'), ('Mag', 'mag', 'float')]
star_rows = [dict(zip(star_keys, star)) for star in stars]


def make_vbox(*children, spacing=4):
    vbox = Widgets.VBox()
    vbox.set_border_width(6)
    vbox.set_spacing(spacing)
    for child in children:
        vbox.add_widget(child, stretch=0)
    return vbox


def make_colored(text, color):
    w = Widgets.Label(text, halign='center')
    w.set_color(bg=color, fg='black')
    return w


# Each function below returns the widget to show, and the size of the
# picture (None for the natural size of the widget)

def fig_textentry():
    w = Widgets.TextEntry(text="M31")
    return make_vbox(w), (220, None)


def fig_textentryset():
    w = Widgets.TextEntrySet(text="300.0")
    return make_vbox(w), (260, None)


def fig_textarea():
    w = Widgets.TextArea(wrap=True)
    w.set_text("Text can be appended, and the widget scrolls to show it.\n"
               "Long lines can be wrapped at the edge of the widget, as "
               "this one is.\n")
    return w, (320, 90)


def fig_textsource():
    w = Widgets.TextSource(editable=True)
    w.show_line_numbers(True)
    w.set_font('fixed', 10)
    w.set_text("def area(wd, ht):\n"
               "    # in pixels\n"
               "    return wd * ht\n")
    w.create_tag('keyword', foreground='blue')
    w.create_tag('comment', foreground='forestgreen')
    for word, tag in (('def', 'keyword'), ('return', 'keyword'),
                      ('# in pixels', 'comment')):
        w.apply_tag(tag, *w.find_all(word)[0])
    return w, (320, 90)


def fig_label():
    w1 = Widgets.Label("A plain label")
    w2 = Widgets.Label("A label with colors")
    w2.set_color(bg='lightyellow', fg='blue')
    w3 = Widgets.Label("A clickable label", style='clickable')
    return make_vbox(w1, w2, w3), (220, None)


def fig_separator():
    hbox = Widgets.HBox()
    hbox.set_spacing(8)
    hbox.add_widget(Widgets.Label("left"))
    hbox.add_widget(Widgets.VSeparator())
    hbox.add_widget(Widgets.Label("right"), stretch=1)
    return make_vbox(Widgets.Label("above"), Widgets.HSeparator(),
                     hbox), (200, None)


def fig_button():
    w1 = Widgets.Button("Close")
    w2 = Widgets.Button("Open", iconpath=os.path.join(icondir, 'folder.svg'),
                        iconsize=(16, 16))
    hbox = Widgets.HBox()
    hbox.set_border_width(6)
    hbox.set_spacing(4)
    hbox.add_widget(w1)
    hbox.add_widget(w2)
    return hbox, None


def fig_combobox():
    w = Widgets.ComboBox()
    for name in ('arcmin', 'degrees', 'pixels'):
        w.append_text(name)
    w.set_text('degrees')
    return make_vbox(w), (180, None)


def fig_spinbox():
    w = Widgets.SpinBox(dtype=float)
    w.set_limits(0.0, 10.0, incr_value=0.1)
    w.set_decimals(2)
    w.set_value(2.5)
    return make_vbox(w), (140, None)


def fig_slider():
    w = Widgets.Slider(orientation='horizontal')
    w.set_limits(0, 100, incr_value=5)
    w.set_value(40)
    return make_vbox(w), (240, None)


def fig_dial():
    w = Widgets.Dial(dtype=int)
    w.set_limits(0, 100, incr_value=5)
    w.set_value(30)
    return w, (100, 100)


def fig_scrollbar():
    w = Widgets.ScrollBar(orientation='horizontal')
    w.set_value(0.4)
    return make_vbox(w), (240, None)


def fig_checkbox():
    w1 = Widgets.CheckBox("Auto levels")
    w1.set_state(True)
    w2 = Widgets.CheckBox("Follow image")
    return make_vbox(w1, w2), (160, None)


def fig_togglebutton():
    w1 = Widgets.ToggleButton("Pan")
    w1.set_state(True)
    w2 = Widgets.ToggleButton("Zoom")
    hbox = Widgets.HBox()
    hbox.set_border_width(6)
    hbox.set_spacing(4)
    hbox.add_widget(w1)
    hbox.add_widget(w2)
    return hbox, None


def fig_radiobutton():
    w1 = Widgets.RadioButton("Move")
    w2 = Widgets.RadioButton("Draw", group=w1)
    w3 = Widgets.RadioButton("Edit", group=w1)
    w2.set_state(True)
    hbox = Widgets.HBox()
    hbox.set_border_width(6)
    hbox.set_spacing(8)
    for w in (w1, w2, w3):
        hbox.add_widget(w)
    return hbox, None


def fig_image():
    native = Widgets.Image.get_native_image_from_file(
        os.path.join(icondir, 'ginga.svg'), size=(96, 96))
    return Widgets.Image(native_image=native), None


def fig_progressbar():
    w = Widgets.ProgressBar()
    w.set_value(0.6)
    return make_vbox(w), (240, None)


def fig_statusbar():
    w = Widgets.StatusBar()
    w.set_message("Loaded 3 images")
    return w, (300, 24)


def fig_treeview():
    w = Widgets.TreeView(sortable=True, use_alt_row_color=True)
    w.setup_table(star_columns, 2, 'name')
    w.set_tree({'Lyra': {'Vega': star_rows[0]},
                'Cygnus': {'Deneb': star_rows[1]},
                'Aquila': {'Altair': star_rows[2]}})
    w.expand_all(True)
    w.set_optimal_column_widths()
    w.select_path(['Cygnus', 'Deneb'])
    return w, (360, 170)


def fig_tableview():
    columns = star_columns + [dict(label='Use', key='use', type='bool',
                                   widget='checkbox')]
    w = Widgets.TableView(columns=columns, show_grid=True,
                          show_row_numbers=True, sortable=True)
    w.set_data(star_rows)
    w.set_cell_color([1], 'mag', bg='lightyellow')
    w.set_optimal_column_widths()
    return w, (390, 130)


def fig_box():
    box = Widgets.HBox()
    box.set_border_width(6)
    box.set_spacing(6)
    box.add_widget(make_colored(" stretch=0 ", 'lightblue'), stretch=0)
    box.add_widget(make_colored(" stretch=1 ", 'lightgreen'), stretch=1)
    box.add_widget(make_colored(" stretch=2 ", 'lightpink'), stretch=2)
    return box, (380, 50)


def fig_buttonbox():
    box = Widgets.ButtonBox(halign='right')
    for name in ("OK", "Apply", "Cancel"):
        box.add_widget(Widgets.Button(name))
    return box, (340, None)


def fig_frame():
    w = Widgets.Frame("Cut Levels")
    captions = (("Low:", 'label', "Low", 'entry'),
                ("High:", 'label', "High", 'entry'))
    contents, b = Widgets.build_info(captions)
    b.low.set_text("0.0")
    b.high.set_text("1000.0")
    w.set_widget(contents)
    return w, (240, None)


def fig_expander():
    w1 = Widgets.Expander("Closed")
    w1.set_widget(Widgets.Label("not seen"))
    w2 = Widgets.Expander("Opened")
    w2.set_widget(Widgets.Label("The contents of the expander"))
    w2.expand(True)
    return make_vbox(w1, w2), (240, None)


def fig_fixedlayout():
    w = Widgets.FixedLayout()
    w.add_widget(make_colored(" at (10, 10) ", 'lightblue'), 10, 10)
    w.add_widget(make_colored(" at (90, 50) ", 'lightgreen'), 90, 50)
    return w, (220, 90)


def fig_tabwidget():
    w = Widgets.TabWidget(closable=True)
    for name in ("Info", "Header", "Zoom"):
        w.add_widget(Widgets.Label(f"The {name} page", halign='center'),
                     title=name)
    w.set_index(1)
    return w, (320, 110)


def fig_stackwidget():
    w = Widgets.StackWidget()
    w.add_widget(make_colored("page 0", 'lightblue'))
    w.add_widget(make_colored("page 1 (only one page is seen)", 'lightgreen'))
    w.set_index(1)
    return w, (260, 60)


def fig_mdiwidget():
    w = Widgets.MDIWidget()
    w.resize(440, 230)
    w.show()
    for i, color in enumerate(('lightblue', 'lightgreen')):
        child = make_colored(f"Contents {i + 1}", color)
        child.resize(180, 90)
        subwin = w.add_widget(child, title=f"Window {i + 1}")
        subwin.widget.setGeometry(15 + i * 150, 12 + i * 65, 210, 120)
    return w, (440, 230)


def fig_scrollarea():
    w = Widgets.ScrollArea()
    child = Widgets.Image()
    child.load_file(os.path.join(icondir, 'ginga-512x512.png'))
    w.set_widget(child)
    return w, (240, 140)


def fig_splitter():
    w = Widgets.Splitter(orientation='horizontal')
    w.add_widget(make_colored("left", 'lightblue'))
    w.add_widget(make_colored("right", 'lightgreen'))
    w.resize(320, 80)
    w.show()
    w.set_sizes([110, 210])
    return w, (320, 80)


def fig_gridbox():
    w = Widgets.GridBox(rows=2, columns=3)
    w.set_border_width(6)
    w.set_spacing(4)
    colors = ('lightblue', 'lightgreen', 'lightpink')
    for row in range(2):
        for col in range(3):
            w.add_widget(make_colored(f" ({row}, {col}) ",
                                      colors[(row + col) % 3]),
                         row, col, stretch=1)
    return w, (260, 80)


def fig_toolbar():
    w = Widgets.Toolbar(orientation='horizontal')
    for text, icon in (("Up", 'up.svg'), ("Down", 'down.svg')):
        w.add_action(text, iconpath=os.path.join(icondir, icon),
                     iconsize=(20, 20))
    w.add_separator()
    action = w.add_action("Lock", toggle=True)
    action.set_state(True)
    menu = w.add_menu("Options", mtype='tool')
    menu.add_name("Reset")
    return w, (260, None)


def fig_menu():
    w = Widgets.Menu()
    w.add_name("Open...")
    item = w.add_name("Show grid", checkable=True)
    item.set_state(True)
    w.add_separator()
    w.add_menu("Recent").add_name("image.fits")
    w.add_name("Quit")
    return w, None


def fig_menubar():
    w = Widgets.Menubar()
    for name in ("File", "Channel", "Help"):
        w.add_name(name)
    return w, (260, None)


def fig_toplevel():
    w = Widgets.TopLevel(title="Viewer")
    menubar = Widgets.Menubar()
    menubar.add_name("File")
    vbox = Widgets.VBox()
    vbox.add_widget(menubar, stretch=0)
    vbox.add_widget(make_colored("contents", 'lightblue'), stretch=1)
    status = Widgets.StatusBar()
    status.set_message("Ready", duration=0.0)
    vbox.add_widget(status, stretch=0)
    w.set_widget(vbox)
    return w, (300, 140)


def fig_dialog():
    w = Widgets.Dialog(title="Rename", buttons=[("OK", 1), ("Cancel", 0)])
    vbox = w.get_content_area()
    vbox.set_border_width(8)
    vbox.add_widget(Widgets.Label("New name for the channel:"))
    vbox.add_widget(Widgets.TextEntry(text="Image2"))
    return w, (280, None)


def fig_messagedialog():
    w = Widgets.MessageDialog(title="Overwrite?",
                              buttons=[("Yes", 1), ("No", 0)])
    w.set_message('question', "The file exists.  Overwrite it?")
    return w, None


def fig_colordialog():
    w = Widgets.ColorDialog(title="Pick a color",
                            initial_color='cornflowerblue')
    return w, None


def fig_filedialog():
    w = Widgets.FileDialog(title="Open a file")
    # don't show anything of the computer that this is run on
    home = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, home)
    folder = os.path.join(home, 'images')
    os.mkdir(folder)
    for name in ('m31.fits', 'm51.fits', 'ngc891.fits'):
        with open(os.path.join(folder, name), 'wb') as out_f:
            out_f.write(b' ' * 2880)
    w.widget.setOption(w.widget.Option.DontUseNativeDialog, True)
    w.widget.setSidebarUrls([])
    w.set_mode('file')
    w.set_directory(folder)
    w.add_ext_filter("FITS files", 'fits')
    return w, (520, 260)


def fig_build_info():
    captions = (("Object:", 'label', "Object", 'llabel'),
                ("Exposure:", 'label', "Exposure", 'spinfloat',
                 "sec", 'llabel'),
                ("Filter:", 'label', "Filter", 'combobox'),
                ("Title:", 'label', "Title", 'entryset'),
                ("Guide", 'checkbox', "Start", 'button', "Stop", 'button'))
    w, b = Widgets.build_info(captions)
    b.object.set_text("M31")
    b.exposure.set_limits(0.0, 3600.0, incr_value=1.0)
    b.exposure.set_value(300.0)
    for name in ('g', 'r', 'i'):
        b.filter.append_text(name)
    b.filter.set_text('r')
    b.title.set_text("test")
    b.guide.set_state(True)
    return w, None


def save_figure(app, name, func):
    """Make one figure.

    Parameters
    ----------
    app : `~ginga.gw.Widgets.Application`
        The application

    name : str
        The name of the figure

    func : callable
        The function that makes the widget
    """
    w, size = func()
    widget = w.get_widget()
    if size is not None:
        wd, ht = size
        if ht is None:
            ht = widget.sizeHint().height()
        widget.resize(wd, ht)
    else:
        widget.adjustSize()
    widget.show()
    for i in range(20):
        app.process_events()
        app._qtapp.thread().msleep(5)
    path = os.path.join(figdir, f"widget_{name}.png")
    if not widget.grab().save(path):
        raise OSError(f"couldn't write '{path}'")
    widget.hide()
    return w


def main(names):
    app = Widgets.Application(logger=logger)
    app._qtapp.setStyle('Fusion')
    figs = Bunch.Bunch({name[4:]: func for name, func in globals().items()
                        if name.startswith('fig_')})
    keep = [save_figure(app, name, figs[name])
            for name in (names or figs.keys())]
    print(f"{len(keep)} figures written to {os.path.normpath(figdir)}")


if __name__ == '__main__':
    main(sys.argv[1:])
