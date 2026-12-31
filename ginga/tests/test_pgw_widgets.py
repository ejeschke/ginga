"""Tests for the pgw (pgwidgets) backend wrappers.

These exercise the Python-side wrapper layer only -- the callback
redirects and the column/tree marshalling -- so no browser is needed.
The widgets queue their calls on a session that simply has no
connection attached.
"""

import logging
import subprocess
import sys

import pytest

try:
    import pgwidgets                         # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("pgwidgets not available", allow_module_level=True)

# Import the backend directly rather than through ginga.gw.Widgets:
# that module binds a toolkit at import time, so which widget set it
# offers depends on whether some earlier import already fixed the
# family.  These tests are about the pg wrappers specifically.
from ginga.web.pgw import Widgets  # noqa: E402


@pytest.fixture(scope='module')
def app():
    # no servers are started (that happens in start()/mainloop()), so
    # the port is never bound
    return Widgets.Application(logger=logging.getLogger('test_pgw'),
                               port=25190)


@pytest.fixture
def sent(app):
    """Capture the messages the widgets queue for the browser."""
    msgs = []
    app.default_session._send = lambda msg, **kwargs: msgs.append(msg)
    return msgs


def _calls(msgs, method):
    return [m['args'] for m in msgs
            if isinstance(m, dict) and m.get('method') == method]


# ----- TreeView selection ------------------------------------------

def test_treeview_select_path_defaults_to_selecting(app, sent):
    """``select_path(path)`` must select, as it does on qt/gtk.

    The pgwidgets proxy forwards only the arguments it is given, so
    without the wrapper's ``state=True`` the browser sees an undefined
    ``state`` and the call quietly does nothing -- the row never
    highlights and ``get_selected()`` comes back empty.
    """
    tree = Widgets.TreeView()
    del sent[:]
    tree.select_path(['Messier', 'M31'])
    assert _calls(sent, 'select_path')[-1] == [['Messier', 'M31'], True]

    del sent[:]
    tree.select_path(['Messier', 'M31'], False)
    assert _calls(sent, 'select_path')[-1] == [['Messier', 'M31'], False]


def test_treeview_select_paths_and_all_default_to_selecting(app, sent):
    tree = Widgets.TreeView()
    del sent[:]
    tree.select_paths([['Messier', 'M31'], ['NGC', 'N1275']])
    assert _calls(sent, 'select_paths')[-1] == [
        [['Messier', 'M31'], ['NGC', 'N1275']], True]

    del sent[:]
    # select_all() with no argument selects; it must not clear
    tree.select_all()
    assert _calls(sent, 'select_all')[-1] == [True]


def test_treeview_select_cell_defaults_to_selecting(app, sent):
    tree = Widgets.TreeView()
    del sent[:]
    tree.select_cell(['Messier', 'M31'], 'name')
    assert _calls(sent, 'select_cell')[-1] == [['Messier', 'M31'],
                                               'name', True]

    del sent[:]
    tree.select_cells([(['Messier', 'M31'], 'name')])
    assert _calls(sent, 'select_cells')[-1][1] is True


# ----- TreeView cell-level callbacks -------------------------------

def test_treeview_enables_cell_callbacks(app):
    """The cell-level callbacks are wired into ginga's callback layer
    rather than falling through to the raw pgwidgets registration."""
    tree = Widgets.TreeView()
    for name in ('cell_edited', 'cell_action', 'cell_selected',
                 'sorted', 'scrolled', 'copy', 'cut', 'paste'):
        assert name in tree.cb, f"{name} not enabled on the pgw TreeView"


def test_treeview_cell_edited_signature(app):
    """A tree's paths are already key lists, so the wrapping must not
    disturb them: (tree, path, col_key, old, new)."""
    tree = Widgets.TreeView()
    got = []
    tree.add_callback('cell_edited',
                      lambda *args: got.append(args))
    tree._cb_redirect_cell_edited(['ob1', 'exp2'], 'note', 'old', 'new')
    assert len(got) == 1
    w, path, col_key, old, new = got[0]
    assert w is tree
    assert path == ['ob1', 'exp2']
    assert (col_key, old, new) == ('note', 'old', 'new')


def test_treeview_cell_action_delivers_a_path(app):
    """A tree names the clicked row by its path, as the qt and gtk
    trees do -- pgwidgets-js sends both that and the row's values."""
    tree = Widgets.TreeView()
    got = []
    tree.add_callback('cell_action', lambda *args: got.append(args))
    tree._cb_redirect_cell_action(['ob1'], {'name': 'ob1', 'go': None}, 'go')
    assert len(got) == 1
    w, path, col_key = got[0]
    assert w is tree
    assert path == ['ob1']
    assert col_key == 'go'


def test_treeview_sorted_and_scrolled_pass_through(app):
    tree = Widgets.TreeView()
    got = []
    tree.add_callback('sorted', lambda *args: got.append(('sorted',) + args[1:]))
    tree.add_callback('scrolled',
                      lambda *args: got.append(('scrolled',) + args[1:]))
    tree._cb_redirect_sorted('seeing', False)
    tree._cb_redirect_scrolled(0.0, 0.5)
    assert got == [('sorted', 'seeing', False), ('scrolled', 0.0, 0.5)]


def test_treeview_clipboard_callbacks(app):
    tree = Widgets.TreeView()
    got = []
    for name in ('copy', 'cut', 'paste'):
        tree.add_callback(name, lambda w, tsv, n=name: got.append((n, tsv)))
    for name in ('copy', 'cut', 'paste'):
        tree._cb_redirect_clipboard('a\tb', name)
    assert got == [('copy', 'a\tb'), ('cut', 'a\tb'), ('paste', 'a\tb')]


# ----- TableView cell_action ---------------------------------------

def test_tableview_cell_action_row_values(app):
    """A table names the clicked row by its values, as the qt and gtk
    tables do -- the path pgwidgets-js also sends is dropped here."""
    table = Widgets.TableView(
        columns=[dict(label='A', key='a'),
                 dict(label='Go', key='go', widget='button', text='Go')])
    table.set_rows([{'a': 'one', 'go': None}, {'a': 'two', 'go': None}])
    got = []
    table.add_callback('cell_action', lambda *args: got.append(args))
    table._cb_redirect_cell_action(['row1'], {'a': 'two', 'go': None}, 'go')
    assert len(got) == 1
    w, row, col_key = got[0]
    assert w is table
    assert row == {'a': 'two', 'go': None}
    assert col_key == 'go'


# ----- setup_table column descriptors ------------------------------

def test_setup_table_accepts_tuples(app, sent):
    tree = Widgets.TreeView()
    del sent[:]
    tree.setup_table([('Name', 'name'), ('Kind', 'kind', 'str'),
                      ('', 'icon')], 2, 'name')
    columns, = _calls(sent, 'set_columns')[-1:]
    assert columns[0] == [
        {'label': 'Name', 'key': 'name', 'type': 'string'},
        {'label': 'Kind', 'key': 'kind', 'type': 'string'},
        # an 'icon' data key is an icon column, matching qt/gtk
        {'label': '', 'key': 'icon', 'type': 'icon'},
    ]
    assert tree.datakeys == ['name', 'kind', 'icon']


def test_sortable_reaches_the_browser(app, sent):
    """A column that opted out of the header-click sort has to arrive
    in the browser saying so -- the JS is what enforces it."""
    tree = Widgets.TreeView(sortable=True)
    del sent[:]
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='Note', key='note', editable=True, sortable=False),
    ], 2, 'name')
    columns, = _calls(sent, 'set_columns')[-1:]
    name, note = columns[0]
    assert 'sortable' not in name          # unflagged: follows the table
    assert note['sortable'] is False

    table = Widgets.TableView(sortable=True)
    del sent[:]
    # the TableView rebuilds descriptors from known keys, so the flag
    # has to be one of them
    table.set_columns([dict(label='Name', key='name'),
                       dict(label='Note', key='note', sortable=False)])
    columns, = _calls(sent, 'set_columns')[-1:]
    name, note = columns[0]
    assert 'sortable' not in name
    assert note['sortable'] is False


def test_setup_table_accepts_dict_columns(app, sent):
    """Full descriptors pass through, so editable/widget columns can be
    declared without a second set_columns() call."""
    tree = Widgets.TreeView()
    del sent[:]
    tree.setup_table([
        dict(label='Name', key='name'),
        dict(label='Note', key='note', editable=True, colwidth='2fr'),
        dict(label='QA', key='qa', widget='combobox',
             choices=['Good', 'Bad'], visible_key='qa_ctl'),
    ], 2, 'name')
    columns, = _calls(sent, 'set_columns')[-1:]
    name, note, qa = columns[0]
    assert name == {'label': 'Name', 'key': 'name', 'type': 'string'}
    assert note['editable'] is True
    assert note['colwidth'] == '2fr'
    assert qa['widget'] == 'combobox'
    assert qa['choices'] == ['Good', 'Bad']
    assert qa['visible_key'] == 'qa_ctl'
    assert tree.datakeys == ['name', 'note', 'qa']


def test_setup_table_dict_key_defaults(app, sent):
    """A descriptor may give only a label, or only a key."""
    tree = Widgets.TreeView()
    del sent[:]
    tree.setup_table([dict(label='Name'), dict(key='kind')], 1, 'name')
    columns, = _calls(sent, 'set_columns')[-1:]
    assert columns[0] == [
        {'label': 'Name', 'key': 'Name', 'type': 'string'},
        {'label': 'kind', 'key': 'kind', 'type': 'string'},
    ]


# ----- add_tree parent ---------------------------------------------

def test_add_tree_merges_at_root_by_default(app, sent):
    tree = Widgets.TreeView()
    del sent[:]
    tree.add_tree({'ob1': {'exp1': {'name': 'x'}}})
    assert _calls(sent, 'add_tree')[-1] == [{'ob1': {'exp1': {'name': 'x'}}},
                                            None]


def test_add_tree_honors_parent(app, sent):
    """Merging under an existing node needs the parent path; without it
    a caller has to fall back to add_item() per child."""
    tree = Widgets.TreeView()
    del sent[:]
    tree.add_tree({'exp3': {'name': 'x'}}, parent=['ob1'])
    assert _calls(sent, 'add_tree')[-1] == [{'exp3': {'name': 'x'}}, ['ob1']]


# ----- batched colour application -----------------------------------

def test_treeview_set_colors_passes_through(app, sent):
    """A tree's paths need no conversion, so the spec goes as-is."""
    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Seeing', 'seeing')], 2, 'name')
    del sent[:]
    tree.set_colors(dict(cells=[dict(path=['ob1', 'e1'], col_key='seeing',
                                     fg='red')]))
    spec, = _calls(sent, 'set_colors')[-1]
    assert spec['cells'][0]['path'] == ['ob1', 'e1']


def test_tableview_set_colors_converts_row_indices(app, sent):
    """The single-cell calls take integer row indices, so the batch has
    to as well -- pgwidgets keys rows as 'row0', 'row1', ..."""
    table = Widgets.TableView(columns=[dict(label='A', key='a')])
    table.set_rows([{'a': 'one'}, {'a': 'two'}])
    del sent[:]
    table.set_colors(dict(cells=[dict(path=[1], col_key='a', fg='red')],
                          rows=[dict(path=[0], bg='grey')]))
    spec, = _calls(sent, 'set_colors')[-1]
    assert spec['cells'][0]['path'] == ['row1']
    assert spec['rows'][0]['path'] == ['row0']


def test_tableview_takes_numpy_rows(app, sent):
    """A row may be any sequence of values: PixTable gives numpy arrays."""
    import numpy as np
    table = Widgets.TableView(columns=[dict(label='A', key='a'),
                                       dict(label='B', key='b')])
    table.set_data(np.array([[1.5, 2.5], [3.5, 4.5]]))
    rows = [list(row.values()) for row in table.get_rows()]
    assert rows == [[1.5, 2.5], [3.5, 4.5]]
    with pytest.raises(ValueError):
        table.set_rows(['ab'])


# ----- batch context manager ----------------------------------------

def test_widget_batch_coalesces(app, sent):
    """The pg backend buffers a block's calls into one batch message."""
    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Seeing', 'seeing')], 2, 'name')
    tree.set_tree({'ob1': {'name': 'ob1', 'seeing': '0.6'}})
    del sent[:]
    with tree.batch():
        tree.set_cell(['ob1'], 'seeing', '1.4')
        tree.set_cell_color(['ob1'], 'seeing', fg='red')
    batches = [m for m in sent if m.get('type') == 'batch']
    assert len(batches) == 1
    assert [m for m in sent if m.get('type') == 'call'] == []


def test_batch_is_available_on_every_widget(app):
    """Application code should be able to use it unconditionally, so it
    lives on the widget base rather than on the tree alone."""
    for w in (Widgets.TreeView(), Widgets.Label('x'), Widgets.Button('b')):
        with w.batch():
            pass


# ----- text widget scrolling and caret --------------------------------

def test_textsource_scrolls_by_ref_with_an_alignment(app, sent):
    """A search centers its match: the alignment rides along with the
    offset the ref resolves to."""
    text = Widgets.TextSource()
    text.set_text("\n".join("line %d" % i for i in range(50)))
    ref = text.get_ref_line_start(20)
    del sent[:]

    text.scroll_to_ref(ref, align='center')

    offset, align = _calls(sent, '_scrollToOffset')[-1]
    assert offset == ref.get_offset()
    assert align == 'center'


def test_textsource_scrolls_to_a_lineno_with_an_alignment(app, sent):
    text = Widgets.TextSource()
    text.set_text("\n".join("line %d" % i for i in range(50)))
    del sent[:]

    text.scroll_to_lineno(20, align='center')
    offset, align = _calls(sent, '_scrollToOffset')[-1]
    assert offset == text.get_ref_line_start(20).get_offset()
    assert align == 'center'

    # the default leaves the view where it is if the line is visible
    text.scroll_to_lineno(20)
    assert _calls(sent, '_scrollToOffset')[-1][1] == 'nearest'


def test_textsource_rejects_an_unknown_alignment(app):
    text = Widgets.TextSource()
    with pytest.raises(ValueError):
        text.scroll_to_lineno(1, align='middle')


def test_textsource_cursor_style_is_pushed_and_remembered(app, sent):
    text = Widgets.TextSource()
    assert text.get_cursor_style() == ('line', None)
    del sent[:]

    text.set_cursor_style('block', color='indianred')

    assert _calls(sent, 'set_cursor_style')[-1] == ['block', 'indianred']
    assert text.get_cursor_style() == ('block', 'indianred')


def test_textsource_cursor_style_survives_a_reconnect(app, sent):
    """A browser that (re)connects gets the caret styling replayed along
    with the rest of the model."""
    text = Widgets.TextSource()
    text.set_cursor_style('block', color='indianred')
    del sent[:]

    text._reconstruct_model()

    assert _calls(sent, 'set_cursor_style')[-1] == ['block', 'indianred']


def test_textsource_rejects_an_unknown_cursor_style(app):
    text = Widgets.TextSource()
    with pytest.raises(ValueError):
        text.set_cursor_style('underline', color='indianred')


def test_textarea_scrolls_to_a_lineno_with_an_alignment(app, sent):
    """The plain TextArea gets the same scrolling API as TextSource."""
    area = Widgets.TextArea()
    area.set_text("\n".join("line %d" % i for i in range(50)))
    del sent[:]

    area.scroll_to_lineno(20, align='center')

    assert _calls(sent, 'scroll_to_lineno')[-1] == [20, 'center']


# ----- API the qt and gtk trees already had --------------------------

def test_treeview_column_widths_can_be_set_positionally(app, sent):
    """qt/gtk take a list of widths by position; pgwidgets names a
    column by its key."""
    tree = Widgets.TreeView()
    tree.setup_table([('A', 'a'), ('B', 'b')], 1, 'a')
    del sent[:]

    tree.set_column_widths([100, None, 999])

    assert _calls(sent, 'set_column_width') == [['a', 100]]


def test_treeview_sorts_by_column_index(app, sent):
    tree = Widgets.TreeView()
    tree.setup_table([('A', 'a'), ('B', 'b')], 1, 'a')
    del sent[:]

    tree.sort_on_column(1)

    assert _calls(sent, 'sort_by_column') == [['b', True]]


def test_treeview_path_background_fills_the_row(app, sent):
    tree = Widgets.TreeView()
    tree.setup_table([('A', 'a')], 1, 'a')
    tree.set_tree({'r0': {'a': 'r0'}})
    del sent[:]

    tree.set_path_background(['r0'], '#ff0000')

    path, fg, bg, bold = _calls(sent, 'set_row_color')[-1]
    assert path == ['r0'] and bg == '#ff0000'


def test_treeview_reports_its_column_widths(app, sent):
    """qt and gtk could report column widths; pgwidgets-js now can too."""
    tree = Widgets.TreeView()
    tree.setup_table([('A', 'a'), ('B', 'b')], 1, 'a')
    del sent[:]

    tree.get_column_widths()

    assert _calls(sent, 'get_column_widths') == [[]]


def test_treeview_flattens_mapping_nodes_for_the_browser(app, sent):
    """A tree may be filled with mapping-like objects that aren't dicts
    -- ``Bunch`` interiors, ``catalog.Star`` leaves -- but only plain
    JSON crosses to the browser, which splits values from children by
    the same rules on its side."""
    import json

    from ginga.misc.Bunch import Bunch
    from ginga.util.catalog import Star

    tree = Widgets.TreeView()
    tree.setup_table([('Name', 'name'), ('Seeing', 'seeing')], 2, 'name')
    del sent[:]

    tree.set_tree({'ob1': Bunch(name='OB-042',
                                e1=Star(name='e1', seeing='0.6'),
                                e2={'name': 'e2', 'seeing': '0.9'})})

    args = _calls(sent, 'set_tree')[-1]
    assert args == [{'ob1': {'name': 'OB-042',
                             'e1': {'name': 'e1', 'seeing': '0.6'},
                             'e2': {'name': 'e2', 'seeing': '0.9'}}}]
    # a Star used to reach the encoder intact, which raised a TypeError
    json.dumps(args)


# ----- Splitter minimum pane sizes ------------------------------------

def test_splitter_set_minimum_size_reaches_the_browser(app, sent):
    """The same call the qt and gtk Splitters have."""
    sp = Widgets.Splitter(orientation='horizontal')
    kids = [Widgets.VBox() for i in range(3)]
    for kid in kids:
        sp.add_widget(kid)
    del sent[:]
    sp.set_minimum_size(kids[1], 0)
    args = _calls(sent, 'set_minimum_size')[-1]
    assert args[1] == 0


def test_scrollarea_scroll_to_pct(app, sent, monkeypatch):
    """One direction is changed, and the other keeps its position."""
    w = Widgets.ScrollArea()
    monkeypatch.setattr(w, 'get_scroll_position', lambda: [0.1, 0.2],
                        raising=False)
    del sent[:]
    w.scroll_to_pct(0.5)
    w.scroll_to_pct(0.7, vertical=False, horizontal=True)
    w.scroll_to_pct(3, horizontal=True)
    assert _calls(sent, 'set_scroll_position') == [
        [0.1, 0.5], [0.7, 0.2], [1.0, 1.0]]


# ----- ginga-side widget interface ----------------------------------

def test_scrolled_viewer_goes_in_a_tab(app):
    """The scrolled viewer is a pgwidgets widget at heart; it needs the
    ginga wrapper's `extdata` for a TabWidget to keep its title (as in
    Crosshair)."""
    from ginga.web.pgw import Viewers
    from ginga.web.pgw.ImageViewPg import CanvasView
    viewer = CanvasView(logger=logging.getLogger('test'))
    w = Viewers.GingaScrolledViewerWidget(viewer=viewer)
    tabs = Widgets.TabWidget()
    tabs.add_widget(w, title='Crosshair')
    assert w.extdata.tab_title == 'Crosshair'
    assert tabs.get_children() == [w]


def test_toplevel_get_pos_unknown(app):
    """With no browser to say where the window is, the position is
    unknown, which Desktop.record_sizes() handles."""
    top = Widgets.TopLevel()
    assert top.get_pos() == (None, None)


# ----- ComboBox ----------------------------------------------------

def test_combobox_show_text_keeps_the_text_and_index(app, sent):
    # (Operations shows the current channel with show_text(), and starts
    # a plugin in the channel get_index() gives)
    cb = Widgets.ComboBox()
    for text in ('B', 'C', 'Image'):
        cb.append_text(text)
    cb.set_index(2)
    del sent[:]
    cb.show_text('B')
    assert cb.get_text() == 'B' and cb.get_index() == 0, \
        "show_text() changes the text and index the wrapper gives: " \
        "%r %r" % (cb.get_text(), cb.get_index())
    assert _calls(sent, 'set_text') == [['B']], \
        "and shows the item in the browser: %s" % (sent,)


# ----- tab titles --------------------------------------------------

@pytest.mark.parametrize('klass', ['TabWidget', 'StackWidget', 'MDIWidget'])
def test_set_tab_title_reaches_the_browser(app, sent, klass):
    nb = getattr(Widgets, klass)()
    child = Widgets.Label('a')
    nb.add_widget(child, title='Image')
    if not hasattr(Widgets.PGW.TabWidget, 'set_tab_title'):
        pytest.skip("this pgwidgets can't change a tab title")
    del sent[:]
    nb.set_tab_title(child, 'Science')
    assert child.extdata.tab_title == 'Science', \
        "the child records its new title"
    calls = _calls(sent, 'set_tab_title')
    assert len(calls) == 1 and calls[0][1] == 'Science', \
        "the new title is sent to the browser: %s" % (calls,)


def test_set_tab_title_survives_a_reconnect(app, sent):
    if not hasattr(Widgets.PGW.TabWidget, 'set_tab_title'):
        pytest.skip("this pgwidgets can't change a tab title")
    nb = Widgets.TabWidget()
    child = Widgets.Label('a')
    nb.add_widget(child, title='Image')
    nb.set_tab_title(child, 'Science')
    del sent[:]
    app.default_session.reconstruct()
    titles = [args[2]['title'] for args in _calls(sent, 'insert_widget')
              if args[1] == {'__wid__': child.wid}]
    titles += [args[1]['title'] for args in _calls(sent, 'add_widget')
               if args[0] == {'__wid__': child.wid}]
    assert titles == ['Science'], \
        "a reconnecting browser shows the new title: %s" % (titles,)


def test_set_tab_title_box(app, sent):
    # (a container that shows no titles records it)
    box = Widgets.VBox()
    child = Widgets.Label('a')
    box.add_widget(child)
    box.set_tab_title(child, 'Science')
    assert child.extdata.tab_title == 'Science', \
        "the child records its new title"


# ----- closable TabWidget / MDIWidget ------------------------------

def test_tab_and_mdi_closable_reach_the_browser(app, sent):
    """Tabs have no close button unless asked for; MDI subwindows do."""
    def _created_options(cls_name):
        return [m['args'][0] for m in sent
                if isinstance(m, dict) and
                m.get('type') == 'create' and m.get('class') == cls_name]

    del sent[:]
    Widgets.TabWidget()
    Widgets.TabWidget(closable=True)
    Widgets.MDIWidget()
    Widgets.MDIWidget(closable=False)
    tabs = [opts['closable'] for opts in _created_options('TabWidget')]
    mdis = [opts['closable'] for opts in _created_options('MDIWidget')]
    assert tabs == [False, True], \
        "TabWidget should default to closable=False and pass it on"
    assert mdis == [True, False], \
        "MDIWidget should default to closable=True and pass it on"


# ----- BrowserFileDialog -------------------------------------------

def test_browser_file_dialog_options(app, sent):
    """The mode and the types of files to offer reach the browser."""
    Widgets.BrowserFileDialog(title='Load', mode='files',
                              accept='.ope,.csv')
    create = [m for m in sent if m.get('type') == 'create'][-1]
    assert create['class'] == 'FileDialog'
    assert create['args'] == [{'mode': 'files', 'accept': '.ope,.csv'}]


# ----- state of the controls and containers -------------------------

def test_slider_and_dial_start_at_the_minimum(app, sent):
    assert Widgets.Slider().get_value() == 0
    assert Widgets.Dial(min=5, max=10).get_value() == 5
    dial = Widgets.Dial(dtype=float)
    dial.set_limits(0, 10, 0.5)
    dial.set_value(20)
    assert dial.get_value() == 10


def test_gridbox_stretch(app, sent):
    w = Widgets.GridBox(rows=2, columns=2)
    for method in (w.set_row_stretch, w.set_column_stretch):
        for args in ((-1, 1), (0, -1)):
            with pytest.raises(ValueError):
                method(*args)
    w.set_row_stretch(0, 1)
    w.set_column_stretch(1, 2)
    assert _calls(sent, 'set_row_stretch') == [[0, 1]]
    assert _calls(sent, 'set_column_stretch') == [[1, 2]]


def test_frame_title(app, sent):
    w = Widgets.Frame("Title", title_pos=0.5)
    w.set_text(None)
    assert _calls(sent, 'set_text')[-1] == ['']
    with pytest.raises(ValueError):
        w.set_title_pos(2)
    assert _calls(sent, 'set_title_pos') == [[0.5]]


def test_gridbox_children(app, sent):
    grid = Widgets.GridBox(rows=2, columns=1)
    a, b, c, d = [Widgets.Label(t) for t in 'abcd']
    grid.add_widget(a, 0, 0)
    grid.add_widget(b, 1, 0)
    # takes the place of `a`
    grid.add_widget(c, 0, 0)
    assert grid.get_children() == [b, c]
    grid.append_row([d])
    assert grid.get_children() == [b, c, d]
    grid.delete_row(0)
    assert grid.get_children() == [b, d]
    with pytest.raises(ValueError):
        grid.delete_row(2)
    assert grid.get_children() == [b, d]


@pytest.mark.parametrize('name', ['Frame', 'Expander', 'ScrollArea',
                                  'TopLevel'])
def test_set_widget_children(app, sent, name):
    w = getattr(Widgets, name)()
    for text in 'ab':
        child = Widgets.Label(text)
        w.set_widget(child)
        assert w.get_children() == [child]


@pytest.mark.parametrize('name', ['HBox', 'VBox'])
def test_insert_widget_children(app, sent, name):
    box = getattr(Widgets, name)()
    a, b, c, d = [Widgets.Label(t) for t in 'abcd']
    box.add_widget(a)
    box.insert_widget(0, b)
    box.insert_widget(-1, c)
    box.insert_widget(1, d)
    assert box.get_children() == [b, d, a, c]


def test_toplevel_window_state(app, sent):
    top = Widgets.TopLevel()
    assert not (top.is_maximized() or top.is_fullscreen())
    top.fullscreen()
    assert top.is_fullscreen() and not top.is_maximized()
    # not maximized, so this does nothing
    top.unmaximize()
    assert top.is_fullscreen()
    top.unfullscreen()
    assert not top.is_fullscreen()
    top.maximize()
    assert top.is_maximized()
    top.unmaximize()
    assert _calls(sent, 'set_window_state') == [
        ['fullscreen'], ['normal'], ['maximized'], ['normal']]


def test_plot_viewer():
    """A plot viewer can be made with pg, follows the size that the browser
    reports, and passes event objects to its callbacks, as an image viewer
    does (what the widget gets from the browser are dicts)."""
    pytest.importorskip('matplotlib')
    # NOTE: in a process of its own, because the plot viewer needs a
    # toolkit to be chosen, which is for the whole process
    code = """
import logging
import ginga.toolkit
ginga.toolkit.use('pg')
from ginga.web.pgw import Widgets
from ginga.gw import Plot
from ginga.plot.PlotView import CanvasView

logger = logging.getLogger('test')
app = Widgets.Application(logger=logger)
viewer = CanvasView(logger=logger)
widget = Plot.PlotWidget(viewer)
seen = []
for name in ('map', 'resize'):
    viewer.add_callback(name, lambda viewer, event: seen.append(
        (type(event).__name__, event.width, event.height)))
# hidden in the browser
size = viewer.get_window_size()
viewer.canvas_map_cb(widget, dict(width=0, height=0))
assert viewer.get_window_size() == size
assert seen == [('MapEvent', 0, 0)]
seen.clear()
viewer.canvas_map_cb(widget, dict(width=400, height=300))
assert viewer.get_window_size() == (400, 300)
viewer.canvas_resize_cb(widget, dict(width=500, height=200))
viewer.delayed_resize()
assert viewer.get_window_size() == (500, 200)
assert seen == [('MapEvent', 400, 300), ('ResizeEvent', 500, 200)]
"""
    res = subprocess.run([sys.executable, '-c', code], capture_output=True,
                         text=True, timeout=60)
    assert res.returncode == 0, res.stderr


def test_viewer_has_no_size_until_shown(app, caplog):
    """A viewer isn't given a size before the browser reports it, so an
    image that is loaded before is fitted to the real size."""
    import numpy as np
    from ginga.web.pgw.ImageViewPg import CanvasView
    viewer = CanvasView(logger=logging.getLogger('test'))
    viewer.enable_autocuts('off')
    widget = viewer.get_widget()
    viewer.set_data(np.zeros((1000, 1000), dtype=np.float32))
    viewer.redraw_now()
    # a widget that is hidden in the browser
    viewer.canvas_map_cb(widget, dict(width=0, height=0))
    assert viewer.get_window_size() == (0, 0)
    viewer.canvas_map_cb(widget, dict(width=500, height=500))
    assert viewer.get_window_size() == (500, 500)
    assert viewer.get_scale() == pytest.approx(0.5)
    # hidden again: keeps its size
    viewer.canvas_map_cb(widget, dict(width=0, height=0))
    assert viewer.get_window_size() == (500, 500)
    viewer.choose_renderer(viewer.possible_renderers[0])
    assert viewer.get_window_size() == (500, 500)
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize('mtype', ['tool', 'mbar', 'menu'])
def test_toolbar_menu_types(app, mtype):
    w = Widgets.Toolbar()
    menu = w.add_menu("Edit", mtype=mtype)
    assert isinstance(menu, Widgets.Menu)
    # all but 'tool' open when pressed, so that an item can be dragged to
    buttons = [c for c in w.get_children() if isinstance(c, Widgets.Button)]
    assert len(buttons) == (1 if mtype == 'tool' else 0)


def _user_does(app, widget, action, *args):
    """Deliver a callback to `widget`, as the browser does."""
    for handler, extra_args, _kwargs, _kind in list(
            widget._registered_callbacks.get(action, [])):
        handler(*args, *extra_args)


def test_expander_callbacks(app, sent):
    calls = []
    w = Widgets.Expander("title", notoggle=True)
    assert _calls(sent, 'set_collapsed') == [[True]]    # starts closed
    for name in ('opened', 'closed'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    _user_does(app, w, 'toggled', True)                 # no change
    for collapsed in (False, True):
        _user_does(app, w, 'toggled', collapsed)
    assert calls == ['opened', 'closed']


def test_image_callbacks(app, monkeypatch):
    calls = []
    menu = Widgets.Menu()
    monkeypatch.setattr(menu, 'popup', lambda *args: calls.append(args))
    w = Widgets.Image(style='clickable', menu=menu)
    w.add_callback('activated', lambda w: calls.append('activated'))
    _user_does(app, w, 'click', dict(x=1, y=2))
    _user_does(app, w, 'contextmenu',
               dict(x=1, y=2, viewport_x=30, viewport_y=40))
    assert calls == ['activated', (30, 40)]


def test_color_dialog(app, sent):
    calls = []
    w = Widgets.ColorDialog(title="color", initial_color='red')
    assert w.get_color() == (1.0, 0.0, 0.0)
    assert w.get_color(format='hex') == '#ff0000'
    assert _calls(sent, 'set_color')[-1] == ['#ff0000']
    for name in ('pick', 'activated'):
        w.add_callback(name, lambda w, color, name=name:
                       calls.append((name, color)))
    _user_does(app, w, 'pick', '#00ff00')
    assert w.get_color(format='hex') == '#ff0000'       # not accepted yet
    _user_does(app, w, 'activated', '#0000ff')
    assert calls == [('pick', (0.0, 1.0, 0.0, 1.0)),
                     ('activated', (0.0, 0.0, 1.0, 1.0))]
    assert w.get_color(format='hex') == '#0000ff'
    with pytest.raises(ValueError):
        w.get_color(format='x')


@pytest.mark.parametrize('name', ['get_expanded', 'get_collapsed'])
def test_treeview_expansion_is_paths(app, monkeypatch, name):
    w = Widgets.TreeView()
    paths = [['a'], ['a', 'b']]
    monkeypatch.setattr(w, '_call', lambda method, *args:
                        paths if method == name else None)
    assert getattr(w, name)() == paths


def test_treeview_get_children_defaults_to_all(app, sent):
    """As with the other toolkits."""
    tree = Widgets.TreeView()
    del sent[:]
    tree.get_children()
    msg = [m for m in sent if m.get('method') == 'get_subtree'][-1]
    assert 'all' in str(msg['args'])


@pytest.mark.parametrize('make, add', [
    (lambda: Widgets.HBox(), lambda w, c: w.add_widget(c)),
    (lambda: Widgets.VBox(), lambda w, c: w.insert_widget(0, c)),
    (lambda: Widgets.Frame('x'), lambda w, c: w.set_widget(c)),
    (lambda: Widgets.GridBox(), lambda w, c: w.add_widget(c, 0, 0)),
    (lambda: Widgets.StackWidget(), lambda w, c: w.add_widget(c, title='x')),
    (lambda: Widgets.MDIWidget(), lambda w, c: w.add_widget(c, title='x')),
    (lambda: Widgets.TabWidget(), lambda w, c: w.add_widget(c, title='x'))])
def test_widget_added(app, sent, make, add):
    """Made once by any container, as with the other toolkits."""
    w, child = make(), Widgets.Label('x')
    calls = []
    w.add_callback('widget-added', lambda w, c: calls.append(c))
    add(w, child)
    assert calls == [child]


def test_file_dialog_close(app, sent):
    dialog = Widgets.FileDialog(title='x')
    calls = []
    dialog.add_callback('close', lambda w: calls.append(w))
    _user_does(app, dialog._dialog, 'close')
    assert calls == [dialog]
    # the browser's own can't report it, but it can be registered for
    Widgets.BrowserFileDialog(title='x').add_callback('close', print)


def test_toplevel_close(app):
    calls = []
    for w in (app.make_window("test"), Widgets.Dialog(title="test")):
        w.add_callback('close', lambda w, *args: calls.append((w, args)))
        w.close()
        assert calls == [(w, ())]
        calls.clear()


@pytest.mark.parametrize('klass', [Widgets.TopLevel, Widgets.Dialog])
def test_window_states(app, klass):
    w = klass(title="test")
    w.maximize()
    assert w.is_maximized() and not w.is_fullscreen()
    w.unfullscreen()        # (it isn't)
    assert w.is_maximized()
    w.unmaximize()
    assert not w.is_maximized()
    w.fullscreen()
    assert w.is_fullscreen()
    w.unfullscreen()
    assert w.get_window_state() == 'normal'
    w.uniconify()
    assert w.get_window_state() == 'normal'
    for state in ('normal', 'maximized'):
        w.set_window_state(state)
        w.iconify()
        w.iconify()
        assert w.get_window_state() == 'minimized'
        w.uniconify()
        assert w.get_window_state() == state


@pytest.mark.parametrize('cls', ['TextEntry', 'TextEntrySet'])
def test_entry_set_editable(app, sent, cls):
    w = getattr(Widgets, cls)()
    w.set_editable(False)
    assert _calls(sent, 'set_editable') == [[False]]


def test_dialog_raise(app, sent):
    w = Widgets.Dialog(title="test")
    w.raise_()
    assert len(_calls(sent, 'raise_')) == 1


@pytest.mark.parametrize('name', ['HBox', 'VBox', 'GridBox', 'Splitter',
                                  'TabWidget', 'StackWidget', 'MDIWidget',
                                  'Toolbar', 'Frame', 'Expander',
                                  'ScrollArea', 'TopLevel'])
def test_container_callbacks(app, name):
    """The same test is used with every toolkit."""
    w = getattr(Widgets, name)()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    calls = []
    for cb_name in ('widget-added', 'widget-removed'):
        w.add_callback(cb_name, lambda w, child, cb_name=cb_name:
                       calls.append((cb_name, child)))

    def check(*expected):
        assert calls == [('widget-' + what, child)
                         for what, child in expected]
        calls.clear()

    if hasattr(w, 'set_widget'):
        w.set_widget(one)
        check(('added', one))
        w.set_widget(two)
        check(('removed', one), ('added', two))
        assert w.get_children() == [two]
        w.remove(two)
        check(('removed', two))
        w.set_widget(one)
        check(('added', one))
        w.remove_all()
        check(('removed', one))
    else:
        for col, child in enumerate((one, two)):
            w.add_widget(child, *((0, col) if name == 'GridBox' else ()))
            check(('added', child))
        w.remove(one)
        check(('removed', one))
        if hasattr(w, 'insert_widget'):
            w.insert_widget(0, one)
        else:
            w.add_widget(one, *((0, 0) if name == 'GridBox' else ()))
        check(('added', one))
        children = list(w.get_children())
        assert len(children) == 2
        w.remove_all()
        check(*[('removed', child) for child in children])
    assert w.num_children() == 0


def test_dialog_move(app, sent):
    dialog = Widgets.Dialog(title='x')
    dialog.move(30, 40)
    assert _calls(sent, 'set_position') == [[30, 40]]


@pytest.mark.parametrize('klass', [Widgets.TextArea, Widgets.TextSource])
def test_set_scroll_pos(app, sent, klass):
    w = klass()
    del sent[:]
    for pos in (0.25, 0, 1):
        w.set_scroll_pos(pos)
    for pos in (-1, 1.01, 5, float('nan')):
        with pytest.raises(ValueError):
            w.set_scroll_pos(pos)
    assert _calls(sent, 'set_scroll_position') == [[0.0, 0.25], [0.0, 0.0],
                                                   [0.0, 1.0]]


@pytest.mark.parametrize('klass', [Widgets.Label, Widgets.TextArea,
                                   Widgets.TextSource])
def test_get_font(app, sent, klass):
    """What it returns can be given to set_font()."""
    w = klass()
    font = w.get_font('fixed', 14)
    del sent[:]
    w.set_font(font)
    (args,) = _calls(sent, 'set_font')
    assert args[:2] == [font['family'], 14]


def test_dial_dtype(app, sent):
    calls = []
    for kwargs, dtype in (({}, float), (dict(dtype=int), int)):
        dial = Widgets.Dial(**kwargs)
        assert type(dial.get_value()) is dtype
        dial.add_callback('value-changed', lambda w, val: calls.append(val))
        # the browser sends 2.0 as 2
        _user_does(app, dial, 'activated', 2)
        assert calls == [2] and type(calls.pop()) is dtype
        assert type(dial.get_value()) is dtype


def test_dial_wrap(app, sent):
    Widgets.Dial(wrap=True)
    (msg,) = [m for m in sent if m.get('class') == 'Dial']
    assert msg['args'][0]['wrap'] is True


@pytest.fixture
def mdi(app, sent):
    return Widgets.MDIWidget()


def test_mdi_window(app, mdi, sent):
    """What add_widget() returns works like that of the other toolkits, also
    if there is no browser yet."""
    children = [Widgets.Label(name) for name in ('one', 'two')]
    one, two = [mdi.add_widget(child, title='x') for child in children]
    one.move(10, 20)
    one.resize(200, 100)
    assert _calls(sent, 'move_child')[-1][1:] == [10, 20]
    assert _calls(sent, 'resize_child')[-1][1:] == [200, 100]
    one.set_title('new')
    assert _calls(sent, 'set_tab_title')[-1][1] == 'new'
    assert children[0].extdata.tab_title == 'new'
    assert one.get_pos() == (None, None)
    assert one.get_size() == (10, 10)

    one.maximize()
    assert one.is_maximized() and not two.is_maximized()
    one.uniconify()         # (it isn't)
    assert one.is_maximized()
    one.unmaximize()
    assert not one.is_maximized()
    one.iconify()
    one.unmaximize()
    assert mdi.get_child_state(children[0]) == 'minimized'
    one.uniconify()
    assert mdi.get_child_state(children[0]) == 'normal'

    two.raise_()
    assert mdi.get_index() == 1
    two.lower()
    assert len(_calls(sent, 'lower_child')) == 1
    with pytest.raises(Widgets.WidgetError):
        one.fullscreen()


def test_mdi_window_close(app, mdi):
    child = Widgets.Label('one')
    subwin = mdi.add_widget(child, title='x')
    calls = []
    subwin.add_callback('close', lambda w: calls.append(w))
    mdi.add_callback('page-close', lambda w, c: calls.append((w, c)))
    _user_does(app, mdi, 'page-close', child)
    assert calls == [subwin, (mdi, child)]
    subwin.close()
    assert calls == [subwin, (mdi, child)] * 2
    # it is up to the application to remove it
    assert mdi.get_children() == [child]
    mdi.remove(child)
    assert mdi.get_children() == []


def test_dial_value_pos(app, sent):
    w = Widgets.Dial()
    Widgets.Dial(dial_value_pos='none')
    first, second = [m['args'][0] for m in sent
                     if m.get('class') == 'Dial'][-2:]
    assert first['show_value'] is True
    assert first['show_value_position'] == 'k'
    assert not second.get('show_value')
    w.set_dial_value_pos('top')
    assert _calls(sent, 'set_value_position') == [['top']]
    with pytest.raises(ValueError):
        w.set_dial_value_pos('left')


def test_dial_marks(app, sent):
    w = Widgets.Dial(dtype=int, marks=[0, (50, 'half')])
    assert _calls(sent, 'set_marks') == [[[(0, '0'), (50, 'half')]]]
    assert _calls(sent, 'set_limits') == []
    w.set_value(30)
    assert w.get_value() == 30

    # only the marks
    marks = [(1, 'U'), (2, 'B'), (4, 'V')]
    w = Widgets.Dial(dtype=int, marks=marks, marks_only=True)
    assert _calls(sent, 'set_limits') == [[1, 4, 1]]
    assert w.get_value() == 1
    w.set_value(4)
    assert w.get_value() == 4
    # the limits that were set are kept
    w.set_limits(0, 10, 1)
    w.set_marks(marks[:2])
    assert _calls(sent, 'set_limits')[1:] == [[0, 10, 1]]


@pytest.mark.parametrize('kind', ['image', 'plot'])
def test_viewer_browser_events(kind):
    """The cursors of a viewer can be used before it has a widget, and the
    events from the browser get to its low-level callbacks."""
    if kind == 'plot':
        pytest.importorskip('matplotlib')
    # NOTE: in a process of its own (see test_plot_viewer())
    code = f"kind = {kind!r}" + """
import logging
import ginga.toolkit
ginga.toolkit.use('pg')
from ginga.cursors import cursor_info
from ginga.gw import Viewers
from ginga.web.pgw import Widgets

logger = logging.getLogger('test')
app = Widgets.Application(logger=logger)
names = [cursor_info.get_cursor_info(name).name
         for name in cursor_info.get_cursor_names()]
if kind == 'image':
    viewer = Viewers.CanvasView(logger=logger)
    # as the Pan plugin does
    viewer.define_cursor('pick', viewer.get_cursor('pan'))
    viewer.switch_cursor('zoom')
    widget = Viewers.GingaViewerWidget(viewer)
else:
    # (these need matplotlib)
    from ginga.gw import Plot
    from ginga.plot.PlotView import CanvasView as PlotCanvasView
    viewer = PlotCanvasView(logger=logger)
    widget = Plot.PlotWidget(viewer)
assert set(names) <= set(viewer.cursor)
for name in names:
    viewer.switch_cursor(name)
if kind == 'image':
    assert viewer.get_cursor('pick') == viewer.get_cursor('pan')

viewer.configure_window(400, 300)
viewer.set_enter_focus(True)
focused = []
viewer.get_widget().set_focus = lambda: focused.append(True)
seen = []
def record(name):
    def cb(viewer, event):
        seen.append((name, type(event).__name__, getattr(event, 'key', None)))
    viewer.add_callback(name, cb)
for name in ('enter', 'leave', 'focus', 'key-press', 'key-release',
             'button-press', 'button-release', 'motion', 'scroll'):
    record(name)

pos = dict(x=100, y=100, button_trigger=1)
viewer.enter_notify_event({})
viewer.focus_event({}, True)
for key, code in (('a', 'KeyA'), ('1', 'Digit1'), ('Escape', 'Escape'),
                  ('Shift', 'ShiftLeft')):
    viewer.key_down_event(dict(key=key, keycode=code))
    viewer.key_up_event(dict(key=key, keycode=code))
viewer.button_press_event(pos)
viewer.motion_notify_event(pos)
viewer.button_release_event(pos)
viewer.leave_notify_event({})
print(seen)
# (plot viewers have a setting of their own for this)
assert focused == ([True] if kind == 'image' else [])
expected = [('enter', 'EnterLeaveEvent', None), ('focus', 'FocusEvent', None)]
for key in ('a', '1', 'escape', 'shift_l'):
    expected += [('key-press', 'KeyEvent', key),
                 ('key-release', 'KeyEvent', key)]
expected += [('button-press', 'PointEvent', None),
             ('motion', 'PointEvent', None),
             ('button-release', 'PointEvent', None),
             ('leave', 'EnterLeaveEvent', None)]
assert seen == expected
"""
    res = subprocess.run([sys.executable, '-c', code], capture_output=True,
                         text=True, timeout=60)
    assert res.returncode == 0, res.stderr + res.stdout


def test_tree_queries_without_browser(app):
    """What is selected or expanded is asked of the browser: before one is
    connected the answers are empty, as with the other toolkits, not None
    (the Contents plugin asks as it starts)."""
    tree = Widgets.TreeView(selection='multiple')
    tree.setup_table([('Name', 'name')], 2, 'name')
    tree.set_tree({'a': {'b': dict(name='b')}})
    assert len(tree.get_selected()) == 0
    assert tree.get_selected_paths() == []
    assert tree.get_selected_cells() == []
    assert tree.get_expanded() == []
    assert tree.get_collapsed() == []


def test_tree_selected_paths(app, monkeypatch):
    """The browser gives records of the paths and values of the selected
    items; we return just the paths, as with the other toolkits."""
    tree = Widgets.TreeView(selection='multiple')
    monkeypatch.setattr(tree, '_call', lambda method, *args: [
        dict(path=['a'], values={}), dict(path=['a', 'b'],
                                          values=dict(name='b'))])
    assert tree.get_selected_paths() == [['a'], ['a', 'b']]


def test_viewer_event_order_and_reconnect():
    """An event that arrives while another is handled waits its turn, and a
    browser that connects gets the cursors and the current one."""
    # NOTE: in a process of its own (see test_plot_viewer())
    code = """
import logging
import ginga.toolkit
ginga.toolkit.use('pg')
from ginga.cursors import cursor_info
from ginga.gw import Viewers
from ginga.web.pgw import Widgets

app = Widgets.Application(logger=logging.getLogger('test'))
viewer = Viewers.CanvasView(logger=logging.getLogger('test'))
widget = Viewers.GingaViewerWidget(viewer)
viewer.configure_window(400, 300)
canvas_w = viewer.get_widget()
session = canvas_w.session
def browser(action, event):
    session._dispatch_callback(canvas_w._wid, action, event)

# the press handler processes pending events, among them the release
seen = []
def press(viewer, event):
    app.process_events(timeout=0)
    seen.append('press')
    raise ValueError("an error doesn't lose the events that wait")
viewer.add_callback('button-press', press)
viewer.add_callback('button-release', lambda v, e: seen.append('release'))
pos = dict(x=100, y=100, button_trigger=1)
for i in range(2):
    browser('pointer-down', pos)
    browser('pointer-up', pos)
    app.process_events(timeout=0)
assert seen == ['press', 'release'] * 2, seen

calls = []
canvas_w.add_cursor = lambda name, *args: calls.append(name)
canvas_w.set_cursor = lambda name: calls.append(('set', name))
names = [cursor_info.get_cursor_info(name).name
         for name in cursor_info.get_cursor_names()]
viewer.define_cursor('pick', viewer.get_cursor('pan'))
for cname in ('pick', 'zoom'):
    viewer.switch_cursor(cname)
    calls.clear()
    browser('map', dict(width=400, height=300))
    app.process_events(timeout=0)
    assert calls == names + [('set', viewer.get_cursor(cname))], calls
"""
    res = subprocess.run([sys.executable, '-c', code], capture_output=True,
                         text=True, timeout=60)
    assert res.returncode == 0, res.stderr + res.stdout
