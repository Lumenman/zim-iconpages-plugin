# Maintaining the IconPages plugin across Zim updates

Unlike an ordinary application, this plugin depends not only on Zim's
documented plugin API (`PLUGIN_WRITING.md` in the Zim sources) but in places
also on internal implementation details that Zim does not promise to keep
between versions. This document describes what exactly to check when Zim is
updated to a new version, and how to check it quickly and thoroughly rather
than by "clicking around a bit".

## In short: what to do when Zim is updated

1. Download the sources of the new Zim version (`.tar.gz` from GitHub or the
   project site).
2. Run all six scenarios from `tests/` against the new sources (see "Running
   the tests" below).
3. If tests fail, look at the traceback: it almost always points directly at
   the item in "What the plugin depends on" that has changed.
4. Install the plugin in a real Zim, open a large existing notebook and check
   by eye: the side pane opens, icons are visible, Insert Icon inserts the
   shortcode, Rescan Icons works and **does not collapse the tree**.
5. Update `plugin_info['help']` and the version in the README if the data
   format has changed (see `PLUGIN_DB_FORMAT` below).

The details follow.

## What the plugin depends on

### 1. The official plugin API (stable, but check it anyway)

Described in `PLUGIN_WRITING.md` in the root of the Zim sources. The parts
used:

- `zim.plugins.PluginClass`, `plugin_info`, `plugin_preferences`
- `zim.plugins.find_extension`
- `zim.notebook.NotebookExtension`
- `zim.gui.notebookview.NotebookViewExtension`
  (inherits from `PageViewExtensionBase` in `zim/gui/pageview/__init__.py`,
  which provides `self.pageview`, `self.navigation`, `self.uistate` and
  `add_sidepane_widget()`)
- `zim.actions.action` (the decorator, `menuhints='insert'` / `'tools'`)
- `zim.gui.widgets.Dialog`, `WindowSidePaneWidget`, `ScrolledWindow`,
  `LEFT_PANE`/`PANE_POSITIONS`

This is the official, documented API, and it changes the least often. Still,
it may be reworked completely between major Zim versions (for example 0.7x →
0.8x, if that ever comes out), as already happened between 0.6x/0.7x and 0.77.
The old version of the plugin was written for the API before that rework; the
full story is in the comments in `__init__.py`.

### 2. Notebook index internals (less stable)

`indexer.py` hooks directly into internal indexing classes:

- `zim.notebook.index.base.IndexerBase`, `IndexView`
- `zim.parse.tokenlist.TEXT`, `END` — this module **has already moved once**
  (it used to be called `zim.tokenparser`), so when updating Zim, first check
  whether it has moved again
- `zim.formats.STRONG`
- the `'page-changed' (row, doc)` signal of `pagesindexer`, and the fact that
  `doc` supports `.iter_tokens()` — this is an internal, undocumented contract
  that the Zim core keeps stable in practice but does not promise

`indexer.py` encapsulates creating and removing its table in the methods
`setup_db` and `teardown_db`, using safe parameterized SQL queries (`?`).
However, it still has to **take `index._db` directly** (a private field, note
the leading underscore), because the Zim core has no public API for accessing
the SQLite connection, and this is the only way to add a table of our own to
the index.

If a new Zim version changes the schema of the `zim_index` table (used to
store the format version from `PLUGIN_DB_FORMAT`) or the mechanism for
registering indexers (`update_iter.add_indexer()` / `remove_indexer()`),
`test_basic.py` will break right away as well.

### 3. The page tree widget (the most fragile part)

`panelview.py` inherits from `zim.plugins.pageindex.PageTreeStoreBase` /
`PageTreeView`. To avoid depending on a fixed layout of the base columns, the
index of the icon column is computed dynamically:

```python
ICON_COL = len(PageTreeStoreBase.COLUMN_TYPES)
```

If this were hard-coded (`ICON_COL = 7`), it would point to the wrong place as
soon as Zim added or removed a column in `PageTreeStoreBase.COLUMN_TYPES`, and
the icon column would either show garbage or fail with `TypeError: Invalid
type` (we have already run into this error once, because of a `None` in a
column).

Another point matters for correct text indentation of nested pages: the icon
is now built into the same `_pages_` column as the text (see
`IconsPageTreeView.__init__`: `pages_column.pack_start(cr_icon, False)` +
`pages_column.reorder(cr_icon, 0)`) rather than being a separate column. If
Zim changes the structure of `PageTreeView.__init__()` (for example, adds
columns or renames `_pages_`), this code has to be adapted to the new
structure, or the bug with misaligned page names will come back.

### 4. A known bug in Zim 0.77.2 itself (may be fixed in later versions)

`Index.flag_reindex()` in `zim/notebook/index/__init__.py` affects not only
the page files but also, by mistake, the notebook's root folder. Because of
this the plugin **does not use** `flag_reindex()`, and instead reads existing
pages directly through `notebook.get_page(...).get_parsetree()` (the
`_backfill_existing_pages()` method in `__init__.py`). Before
`get_parsetree()` it calls `page.check_source_changed()`: without that,
`get_page()` returns a cached page, and the rescan "sees" the very same tree
that the wrong index entry came from. (`check_source_changed()` leaves an
unsaved editor buffer alone; there, the buffer is the source of truth.)

If this bug is fixed in a future Zim version, our workaround will keep working
(it is just slightly less "integrated" with the rest of the index), so it can
be left alone. But if Zim **changes** the indexing mechanism as a whole, this
is the first place to re-check.

## Running the tests

There are six scenarios in `tests/`:

| File | What it covers |
|---|---|
| `test_basic.py` | Indexing, the side pane model, default icons, the Insert Icon dialog, "Rescan Icons", full teardown |
| `test_live_editing.py` | Editing a page on the fly, deleting a page, rescanning without collapsing the tree |
| `test_case_and_sync.py` | Case-insensitive matching of icon names, selecting the open page on load |
| `test_stale_index_recovery.py` | Repairing a corrupted entry through "Rescan Icons", keeping branches expanded, removing orphaned rows |
| `test_index_persistence.py` | What remains in the index file after closing and reopening it: a rescan, disabling the plugin, an interrupted first scan, repairing an index left by version `0.9` |
| `test_tree_parity.py` | The pane expands and collapses branches on page switches exactly like the built-in Page Index |

These are not unit tests in the strict sense but scenarios. They use a real
notebook and a real index, and all except `test_index_persistence.py` also
bring up a real Zim window (a cut-down version, on a virtual display).
Together they run the plugin's features from start to finish. If they pass,
the plugin really works with this version of Zim, rather than merely importing
without exceptions.

### Setting up the environment (once per machine)

```bash
apt-get update
apt-get install -y gir1.2-gtk-3.0 python3-gi python3-gi-cairo xvfb
```

### Preparing the sources of a new Zim version

```bash
# Unpack the sources of the new Zim version, for example:
tar xzf zim-0.78.0.tar.gz
cd zim-0.78.0

# Put the plugin in the standard plugin search path of the sources
cp -r /path/to/iconpages zim/plugins/iconpages

# Put the test scripts in the root (next to the zim/ and tests/ folders)
cp /path/to/iconpages/tests/*.py .
```

### Running

```bash
xvfb-run -a python3 test_basic.py
xvfb-run -a python3 test_live_editing.py
xvfb-run -a python3 test_case_and_sync.py
xvfb-run -a python3 test_stale_index_recovery.py
xvfb-run -a python3 test_index_persistence.py
xvfb-run -a python3 test_tree_parity.py
```

Each of them should end by printing a line of the form `ALL ... CHECKS PASSED`
(`ALL CHECKS PASSED` for `test_basic.py`) and exit with code 0. If something
fails, the traceback shows the exact line and exception. In 90% of cases it is
an `ImportError`/`AttributeError` for a class or function that has been moved
or renamed; then just find where it went (`grep -rn "def function_name" zim/`)
and fix the import in the corresponding plugin file.

GTK-CRITICAL warnings such as
`gtk_tree_model_filter_convert_iter_to_child_iter: assertion 'valid ==
TRUE' failed` at the very end of the output, **after** the `PASSED` line, are
not an error. They are a side effect of the test script exiting abruptly while
GTK cleans up its objects in an unpredictable order. If the script printed its
`PASSED` line and exited with code 0, everything is fine.

### Running on Windows (MSYS2)

PyGObject cannot be installed through pip for the regular Python for Windows;
you need Python from MSYS2 (the mingw64 environment):

```bash
pacman -S --needed mingw-w64-x86_64-python-gobject mingw-w64-x86_64-gtk3 \
    mingw-w64-x86_64-librsvg mingw-w64-x86_64-python-cairo
export PATH=/c/msys64/mingw64/bin:$PATH
python3 test_basic.py   # and the others; no Xvfb needed, windows will flash by
```

Prepare the Zim sources as described above.

### A quick manual check (if you do not want to set up Xvfb)

A minimal smoke test that only makes sure the plugin imports correctly on the
new version, without a real GTK display:

```bash
cd zim-0.78.0
python3 -c "
import gi; gi.require_version('Gtk', '3.0')
from zim.plugins import PluginManager
plugin = PluginManager.load_plugin('iconpages')
print('OK:', plugin)
"
```

This does NOT replace `test_basic.py` (it does not check real work with a
notebook or window), but it quickly catches obvious ImportErrors for moved
modules and functions before you set up an environment with Xvfb.

## Checklist for each plugin file

| File | What to look at when updating Zim |
|---|---|
| `iconutils.py` | Self-contained and independent of Zim internals (it only uses `gi.repository.GdkPixbuf`), so it usually needs no changes at all. The only external dependency is the GdkPixbuf format loaders (SVG first of all), see the section below |
| `indexer.py` | The imports `zim.parse.tokenlist` and `zim.formats.STRONG`; the signature `on_page_changed(self, o, row, doc)`; the private `index._db` |
| `panelview.py` | The column layout in `PageTreeStoreBase.COLUMN_TYPES`; the structure of `PageTreeView.__init__()` (the `_pages_` column, `_cr1`); `TreeModelMixinBase.teardown()`; the signatures of `PagesTreeModelMixin.on_page_row_changed/-deleted` (overridden to invalidate the icon cache) |
| `__init__.py` | The `NotebookExtension`/`NotebookViewExtension` base classes; `@action(..., menuhints=...)`; `PageViewExtensionBase.teardown()`; the set of view options in `plugin_preferences` must match `PageIndexPlugin.plugin_preferences` |

### Note for the future: `row_activated` vs `do_row_activated`

This matters if you ever need to add another `Gtk.TreeView`/
`SingleClickTreeView` that handles clicks on rows. (The plugin has none at the
moment; there used to be one in `tagsmanager.py`, since removed, where this
very mistake was made and fixed.) `Gtk.TreeView.row_activated(path, column)`
is a **built-in method** that *emits* the `'row-activated'` signal, not a
place to override the handler. It is what `SingleClickTreeView` calls on a
single click. The handler has to be overridden as
`do_row_activated(self, treepath, column)` (the GObject vfunc for the signal);
otherwise clicks on rows simply stop working, with no error in the console.

### Note for the future: the shared token iterator in `_extract_icon()`

`IconsIndexer._extract_icon()` walks the token stream with a `for` loop, and
the nested `find_text()` reads **the same iterator**. `for` only absorbs a
`StopIteration` from its own `__next__` call, not one raised in the loop body.
A bare `next(token_iter)` on an exhausted stream therefore used to escape and
break indexing of the whole page (an unterminated bold fragment at the end of
the text was enough). Now `find_text()` walks the stream with a `for` loop of
its own (like `skip_to_end_token()` in `zim.parse.tokenlist`) and collects
**all** TEXT tokens up to the matching end of the bold fragment: a nested
object (a link or image) splits the text into several tokens, and the
shortcode may come after it. If you change this function, do not bring back
the bare `next()` or reading only the first token.

### Note for the future: the set of formats depends on the GdkPixbuf loaders

`iconutils.py` accepts `.svg`, `.png` and `.ico`, in exactly this order of
priority (`ICON_EXTENSIONS`). The order is not arbitrary:

- **SVG first**, because it is rendered *at* the requested size rather than
  scaled from a fixed bitmap, and the icon size preference goes up to 64 px,
  while the bundled PNGs are 16 px;
- **PNG before ICO**, because an `.ico` is just a container of fixed-size
  bitmaps: GdkPixbuf still picks one image from it and scales it exactly as it
  would scale a PNG. It has no advantages, and the older variants of the
  format (a palette, an AND mask instead of alpha) are the ones that render
  worst. ICO is supported because Windows icon sets come in it, not because it
  is a good source format.

Not every format is built into GdkPixbuf: SVG comes from a separate loader
module (librsvg), which may be missing. This is why the Zim core itself only
scans for PNG (see the comment in `zim/gui/__init__.py`: "not all installs
have svg support"). ICO is usually built in, but there is no reason to take
that on trust either.

So `_get_supported_extensions()` queries `GdkPixbuf.Pixbuf.get_formats()` once
and returns the **subset** of `ICON_EXTENSIONS` that this installation can
actually decode. `_scan()` skips files with the other extensions and logs a
warning that lists the ignored files and the supported formats. Without this
check, such a file would silently turn into the red `_no_image` placeholder,
with no hint in the interface.

What this means for tests and changes:

- a new extension is added **only** to `ICON_EXTENSIONS`, at the right place
  in the priority order; the availability check and the skipping in `_scan()`
  are generic and adapt on their own. There should be no more separate "if the
  format is X" branches;
- the format checks in `tests/test_case_and_sync.py` are **conditional**: they
  look at `_get_supported_extensions()` and, if the loader is missing, check
  the opposite behavior (the file is ignored, and a PNG with the same name
  works). Do not make them unconditional: the tests must also pass on a bare
  machine without librsvg;
- `_get_supported_extensions()` caches its result in the module variable
  `_supported_extensions`. If you need to re-check at runtime (unlikely, since
  loaders do not appear on the fly), that is the variable to reset.
  `IconStore.clear_cache()` deliberately does not touch it: it resets the file
  list and the pixbufs, but not the set of formats;
- if `get_formats()` fails completely, the fallback is **PNG only**. Resist
  the temptation to make the fallback "optimistic" (treat everything as
  supported): a higher-priority `.svg` would then hide the `.png` of the same
  name, and all icons would turn into those same silent placeholders.

The pixbuf cache is keyed by the pair `(name, size)`, so vector icons are
correctly redrawn for every size rather than scaled from a single bitmap. That
is the whole reason SVG was added.

### Note for the future: do not add anything on top of `set_current_page()`

`PageTreeView.set_current_page()` is a complete operation: it calls
`restore_autoexpanded_path()` itself (collapse the branch that was expanded
automatically for the previous page) and then `select_treepath()` (expand and
select the new one). The built-in Page Index does **nothing** else in
`on_page_changed()`, and neither should our
`IconPagesPluginWidget.set_page()`.

There was a bug here before: `set_page()` re-checked the selection after the
call and, if it did not match, called `select_treepath()` again. That looks
harmless, but `select_treepath()` also calls `_store_expanded_path()`, which
remembers **which row to collapse back to next time**. A second call, made
after the branch had already been expanded, recorded the expanded row itself
as the restore point, and the next page switch collapsed less than it should
have. From the outside, the plugin's tree behaved "slightly differently" from
Page Index. It happened whenever `get_selected_path()` did not return the
page, for example for placeholder rows without an index entry.

There is exactly one exception to this rule, and it is intentional:
`IconsPageTreeView.set_current_page()` and `restore_autoexpanded_path()` are
overridden **for logging only**. Each writes one line to `logger.debug()` and
calls straight through to the parent, without changing the behavior. They are
needed because the core deliberately does not collapse a branch in three cases
(a sub-branch of the previous page is expanded; the branch was expanded by
hand rather than automatically; `_autoexpanded` is not set because the switch
bypassed `select_treepath()`), and from the outside this cannot be told apart
from a bug. The log lines are visible when running `zim --debug`. If you edit
these methods, do not add any code to them other than log lines.

The second difference from Page Index is of the same kind: Page Index builds
its tree model once for the lifetime of the window, while our widget can
**rebuild** its model (`reload_model()`). There are two layers of protection
here.

First, the `changed` signal from the preferences is not a reliable sign of an
actual edit. It is also emitted when you press OK in the "Configure Plugin"
dialog without changing anything (`PluginConfigureDialog.do_response_ok` calls
`preferences.update()` unconditionally) and, more treacherously, by the gio
monitor on `preferences.conf` (`INIConfigFile.on_file_changed`): **any**
rewrite of the file (saving any preferences from any dialog, a second Zim
process, a sync or backup tool) makes Zim re-read it, and
`ControlledDict.__setitem__` emits `changed` even if the value is the same.
While the widget rebuilt the model on every such signal, branches expanded by
hand collapsed at a "random" moment that had nothing to do with the tree
itself, whereas Page Index does not touch its model. That is why
`on_preferences_changed()` keeps the applied icon size in
`self._applied_icon_size` and calls `reload_model()` only when it really
changes. (It is the only preference the model depends on; a change of `pane`
is handled by its own handler in `add_sidepane_widget()`.)

Second, after `set_model()` three things have to be restored by hand, or the
trees silently drift apart:

1. the new model does not know the current page, so the tree stops following
   the open page until the next switch. The widget therefore remembers it in
   `self._current_page` (in `set_page()`) and applies it again after the
   rebuild;
2. `PageTreeView._autoexpanded` holds `Gtk.TreeRowReference` objects created
   **against the old model** (`_store_expanded_path()`). `set_model()` does
   not reset them, and `restore_autoexpanded_path()` will happily take a path
   from them and collapse whatever is at that place in the new tree. Simply
   clearing it does not work either (that is how it used to be, and
   `test_tree_parity.py` catches it): `set_page()` would then record the
   collapse point from a branch that is already expanded, and it would not
   collapse on the next switch. So `reload_model()` remembers the **paths**
   from the old references (the new model is built from the same index, so the
   paths are the same) and creates references for them in the new model. There
   is no public API for this; the place is marked `XXX`;
3. `set_model()` resets the expanded state of all rows, while Page Index keeps
   its own. So before the rebuild `reload_model()` collects the page names of
   the expanded rows (`map_expanded_rows()`) and expands them again in the new
   model. The references from item 2 are restored **after** that, and
   `set_page()` comes last: it collapses the auto-expanded branch to its
   previous state, expands it again and records the same collapse point as
   Page Index has.

The comparison with the reference is automated in `tests/test_tree_parity.py`:
both panes are opened in one window, a sequence of page switches is run, and
after each one the set of expanded rows and the current selection are
compared. A separate block checks that rebuilding the model (both an "empty"
`changed` and an actual change of `icon_size`) does not break the
synchronization, either immediately or on later switches.

The plugin has the same view options as Page Index (`use_drag_and_drop`,
`autoexpand`, `autocollapse`, `use_hscroll`, `use_tooltip`, `tree_lines`),
with the same labels and defaults (the labels are copied verbatim so that
existing translations work). They are applied in `apply_view_preferences()`,
the direct counterpart of
`PageIndexNotebookViewExtension.on_preferences_changed()`. These are
widget-level setters: cheap, idempotent, and they do not touch the model. So
`on_preferences_changed()` applies them again on **every** `changed` signal
(including spurious ones), while `reload_model()` is reserved for `icon_size`.
Do not move applying the view options into `reload_model()`: that would bring
back collapsing the tree on every rewrite of `preferences.conf`. The trees
behave identically only while these options are set the same in both plugins
(`tests/test_tree_parity.py` checks the pane configurations against each other
before comparing, and checks in a separate step that changing a view option
does not rebuild the model). When updating Zim, check the list in
`PageIndexPlugin.plugin_preferences`: if the core gains a new view option, it
has to be duplicated here as well.

### Note for the future: the row cache in `IconsTreeStore` and index signals

The `IconsTreeStore._cache` cache is keyed by **page name** and stores, among
other things, the finished pixbuf, while the default icon depends on
`row['n_children']` (folder/file). When a child page is created or deleted,
the core emits `page-row-changed` for the parent (`update_parent()` in
`zim/notebook/index/pages.py`). `IconsTreeStore` therefore overrides
`on_page_row_changed` / `on_page_row_deleted` from `PagesTreeModelMixin`: it
first drops the page name from its cache and then hands control to the mixin
(which emits `row-changed`, so that the redraw computes the value afresh).
Without this, a page that got its first child page kept showing the "file"
icon (and the "folder" icon after its last child was deleted), and a page that
was deleted and created again kept the icon from its previous life: entries
are evicted from the cache only when it overflows (`CACHE_MAX_SIZE`), which on
a small notebook never happens. When updating Zim, check that the signatures
of the mixin handlers have not changed (`on_page_row_changed(o, row, oldrow)`,
`on_page_row_deleted(o, row)`), because the overrides must match them. This is
covered by `tests/test_live_editing.py` (the folder/file step).

### A rescan refreshes two independent things

"Rescan Icons" has to cover **both** cache layers, otherwise it looks from the
outside as if "the menu item does nothing":

1. **The icon files.** `ICONS` (`iconutils.py`) is a per-process singleton:
   the file list (`_names`/`_files`) is read from disk once in `_scan()`, and
   finished pixbufs stay in `_pixbuf_cache` until Zim is restarted. In
   addition, `IconsTreeStore._cache` holds an already computed pixbuf for each
   page. So a file added or replaced in `icons/` is not visible anywhere until
   these caches are cleared. That is the job of
   `IconPagesPluginWidget.refresh_icons()`: `ICONS.clear_cache()` +
   `IconsTreeStore.invalidate_icons()` + `treeview.queue_draw()` (GtkTreeView
   fetches cell values from the model again on every draw, so there is no need
   to rebuild the model).
2. **The page → icon name mapping** in the index. That is
   `IconPagesNotebookExtension.rescan()`.

   The text comes from `page.get_parsetree()` after `check_source_changed()`.
   For a page that is open in the editor with **unsaved** changes this is the
   buffer, not the file: the rescan stores the icon from the buffer, while the
   core's background reindexing reads the file. This is deliberate (the buffer
   is the current state), and the difference goes away on save. A side effect:
   `get_parsetree()` calls `set_modified(False)` on the GTK buffer. This does
   not lose any changes, because the decision to save is based on
   `Page.modified`, not on the buffer flag.

The trap that caused the original breakage: on its own, the second layer
silently does nothing if the page text has not changed. `_ind_insert()`
(`indexer.py`) returns early on `row[0] == icon` **without** an
`iconlist-changed` signal, and therefore without redrawing a single row. This
was exactly the user's situation: the icons were red `_no_image` placeholders,
the missing files were then added, and the shortcodes in the text were not
touched.

### Note for the future: a rescan must not rebuild the model

The invariant: **"Rescan Icons" does not collapse the tree.** It holds because
`rescan()` does not touch `reload_model()`. Any model rebuild is literally a
new `Gtk.TreeModel` object, and on `set_model()` GTK loses both the expanded
branches and the scroll position. Updates go through one page at a time
instead: `iconlist-changed` → `IconPagesPluginWidget.update_page()` →
`IconsTreeStore.update_page()` → `row-changed` on that particular row.

Beware of the indirect route: the widget is subscribed to
`plugin.preferences 'changed'` and calls `reload_model()` when the icon size
changes. So a rescan must not be implemented "by toggling an option". That is
exactly how it was done before (with the `enable_indexing` option), and the
tree collapsed. If you need a new way to force icons to be re-read, call
`rescan()`, not `reload_model()`, and do not toggle a preference.

This is checked in `tests/test_stale_index_recovery.py` (which compares both
the model object itself and the set of expanded rows through
`map_expanded_rows()`) and in `tests/test_live_editing.py`.

### Note for the future: GLib sources (idle / timeout)

The plugin has one background source that has to be removed by hand:

- `IconPagesNotebookExtension._backfill_step()` — scanning pages for
  `[ICON=...]`. It runs in chunks of `BACKFILL_CHUNK` pages from
  `GLib.idle_add()`, so as not to freeze the GUI. It is removed through
  `_cancel_backfill()` in `teardown()` and when a scan is restarted.

*(There used to be another source, a `GLib.timeout_add` that cleaned up the
`IconsTreeStore` row cache. It was replaced with a more efficient LRU cache
based on `collections.OrderedDict`, which solved the problem of memory leaks
and dangling callbacks.)*

**The rule:** if a callback ends by itself (`return False`), GLib removes the
source on its own. Do not call `GLib.source_remove()` at that point: it would
remove the source a second time and log `GLib-CRITICAL: Source ID ... was not
found`. This is why two different functions reset the backfill state:
`_reset_backfill_state()` (from inside the callback, without `source_remove`)
and `_cancel_backfill()` (from outside, removing the source).

For the same reason, tests that do not run a main loop have to run the pending
callbacks by hand; every test file has a `drain_main_loop()` for this.

## Data format / migrations

- `IconsIndexer.PLUGIN_DB_FORMAT = '0.10'` in `indexer.py`: if the schema of
  the `iconlist` table changes (a column is added or removed), increase this
  string. The next time Zim starts, the code in `_enable_indexer()` will
  compare the version, drop the old table (`teardown_db()`) and rebuild it
  through `_backfill_existing_pages()`. There is no migration to write, it is
  simply a full reindex.
- **The version key in `zim_index` means "the scan has completed".** It is
  written only by the last step of `_backfill_step()`, not by `setup_db()`:
  otherwise a scan interrupted by closing Zim would never be resumed, and some
  of the icons would be missing. For the same reason the scan is started for a
  notebook without pages too; it just writes the key right away.
- **Zim does not `commit()` on exit.** Everything the plugin writes outside of
  Zim's own indexing has to be committed by the plugin itself: at the moment
  that is the end of a scan and `teardown()`. Also, `DROP TABLE` does not open
  a transaction in the `sqlite3` module and takes effect immediately when
  there is none, so `teardown_db()` runs the `DELETE`s first and the `DROP`
  after them. In version `0.9` the order was the other way round: the table
  disappeared, the key stayed, and after the plugin was enabled again it
  skipped the scan. The format was raised to `0.10` to repair such indexes;
  the table schema is the same. Ordinary tests with an in-memory index cannot
  see this, look at `tests/test_index_persistence.py`.
- **The IconTags → IconPages rename.** The schema of the `iconlist` table did
  not change, so `PLUGIN_DB_FORMAT` stayed at `'0.9'` at the time. Only the
  key in `zim_index` changed: `PLUGIN_NAME` is now `'iconpages'`, and the old
  name is kept next to it as `LEGACY_PLUGIN_NAME = 'icontags'` and deleted in
  `teardown_db()`, so that the orphaned row does not sit in the service table
  forever. In practice, on an upgrade from the old version `_enable_indexer()`
  sees that the key does not match, drops the table and runs one full scan. No
  separate migration was needed.
- Plugin preferences and `uistate` are stored in sections named by
  `config_key`, which is simply the name of the plugin class
  (`zim/plugins/__init__.py`, `config_key`; for extensions,
  `zim/gui/mainwindow.py`, `notebook.state[plugin.config_key]`). The class was
  renamed to `IconPagesPlugin`, so the old `IconTagsPlugin` sections in
  `preferences.conf` and `state.conf` were orphaned, along with all the
  leftovers from earlier versions (`show_tags` and `show_tagged_only` from
  removed context menu items, `icons_for_tags` from the version with Tags
  Manager). Nothing cleans them up, and nothing needs to, because nothing
  reads them any more. The side effect for the user, that the pane position
  and icon size go back to their defaults, is described in the README.
- **The `enable_indexing` option is gone.** Scanning page content is the only
  mechanism that links an icon to a page, so turning it off made no sense (the
  shortcode was inserted, but the icon did not appear). The indexer is started
  directly in `IconPagesNotebookExtension.__init__()`. Users can still opt out
  of having the plugin's table in their index: `teardown()` drops the table,
  and according to `PluginClass.destroy()` in `zim/plugins/__init__.py` it is
  called **only when the plugin is explicitly disabled, not when the
  application exits**. In other words, the table survives a restart of Zim but
  disappears if the plugin is disabled.
- **A pitfall:** `uistate` is a `zim.config.dicts.ConfigDict`, and its
  `__setitem__` **raises `KeyError: Config key "..." has not been defined`**
  for a key that has no *definition* yet. The definition is created by calling
  `setdefault()`. So you cannot simply write `self.uistate['something'] =
  False` in `__init__`: call `setdefault('something', False)` first, then
  assign. An exception in `IconPagesPluginWidget.__init__()` breaks
  `IconPagesNotebookViewExtension.__init__()`, and the pane just does not
  appear, silently, with no visible error in the GUI.

## If nothing else helps

The comments in `__init__.py` above every non-standard solution explain *why*
it was done that way (for example, working around `flag_reindex()`, or using
`self.pageview`/`self.navigation` instead of the private `self._window`). If
some of this logic no longer makes sense after a Zim update, that is a
reliable sign that the corresponding part of the Zim API has changed. Start
investigating there, rather than patching the symptom on the spot.
