# IconPages — a plugin for Zim 0.77+

Adds a side pane with the page tree, where every page has its own icon:

1. if the page contains the shortcode `**[ICON=name]**`, that icon is used;
2. otherwise the page gets a regular folder icon (if it has child pages) or
   file icon.

This plugin was rewritten from scratch for Zim 0.77 (Python 3 / GTK 3). Both
old versions of IconTags (0.63 and 0.67) were written for Python 2 / PyGTK2
and are incompatible with the current Zim plugin API: the extension system,
the set of columns in the page tree, the location of the token parsing module
and more have all changed. So this is a new implementation rather than a port.

## Renamed from IconTags

The plugin used to be called IconTags. The name no longer described what it
does: all that was left of its tag support was two variants of the default
icon ("has tags" / "no tags"), and those are gone too. Assigning icons to
individual tags was never supported, and the built-in "Tags" plugin already
lists pages by tag.

What to know when upgrading from the old version:

- the plugin folder is now called `iconpages` — **delete the old `icontags`
  folder**, otherwise both will show up in the plugin list;
- the plugin's own table in the index (`iconlist`) has not changed, but its
  version key in the `zim_index` service table has been renamed, so the plugin
  rescans all pages once on first start. There is nothing you need to do; it
  also removes the old `icontags` key by itself;
- plugin preferences and the pane state are stored under the name of the
  plugin class, which has changed as well, so the pane position and icon size
  go back to their defaults and have to be set again;
- the icons `_default_folder_tags.png` / `_default_file_tags.png` are no
  longer used and have been removed.

## Installation

The root of this repository is the plugin folder. Copy it as a whole, under
the name `iconpages`, to:

```
~/.local/share/zim/plugins/iconpages
```

On Windows, copy it to `%APPDATA%\zim\data\zim\plugins\iconpages`, or to
`%XDG_DATA_HOME%\zim\plugins\iconpages` if the `XDG_DATA_HOME` variable is set.

The icons live inside the plugin folder (`iconpages/icons/`) and do not need
to be copied anywhere else. (Version 0.67 required copying them separately to
`data/pixmaps/Tags_Icons` in the Zim data folder; this is no longer needed.)
The icon name in `[ICON=name]` is matched to the file name case-insensitively:
`Attachment`, `attachment` and `ATTACHMENT` are all the same, whatever the
file on disk is called.

Then, in Zim, go to Edit → Preferences → Plugins and enable "Icon Pages".

## Features

- **Side pane** — a page tree with icons. It behaves like the built-in Page
  Index pane: on startup it shows and selects the page that is already open,
  and when you switch pages it expands and collapses branches by the same
  rules (as long as both panes are configured the same way, see
  "Preferences" below). You can also use it **instead of** Page Index: disable
  the built-in "Page Index" plugin and you are left with a single tree that
  has icons and the same capabilities.
- **Insert an icon** — Insert → Insert Icon... opens a selection dialog and
  inserts `**[ICON=name]**` at the cursor position.
- **Rescan icons** — Tools → Rescan Icons re-reads all pages from disk and
  updates the icon index. This is rarely needed, see "Known limitations".
- **Preferences** (Edit → Preferences → Plugins → Icon Pages) — the pane
  position, the icon size, and the same set of tree options as the built-in
  Page Index, with the same defaults: automatically expanding and collapsing
  branches when switching pages, moving pages by drag and drop, a horizontal
  scrollbar instead of ellipsized names, tooltips, and tree lines. Changing
  any of the tree options is applied to the tree in place, without collapsing
  branches.

### Your own icons: SVG, PNG, ICO

To add an icon, put a file in `iconpages/icons/` and refer to it by its file
name without the extension: `cat.svg` → `**[ICON=cat]**`. **SVG, PNG and ICO**
are supported.

If there are several files for the same name (`cat.svg`, `cat.png`,
`cat.ico`), the first one in order of priority is used — **SVG → PNG → ICO** —
and the others are mentioned in the log.

SVG is the better choice if you set the icon size above 16 px: a vector file
is rendered directly at the requested size, while a bitmap is scaled up from
a fixed image and gets blurry.

ICO comes last on purpose. It is a container of fixed-size bitmaps: GdkPixbuf
takes one image from it and scales it exactly as it would scale a PNG, so it
has no advantage over PNG. The format is supported for the sake of existing
Windows icon sets; if you already have the file as PNG, use the PNG. Old
`.ico` files (with a palette, and an AND mask instead of an alpha channel) may
render with jagged edges. That is a limitation of the format, not of the
plugin.

**A note on SVG:** SVG support is not built into GdkPixbuf; it comes from a
separate loader (librsvg). Most Linux systems and the usual Windows build of
GTK have it, but not all do, which is why Zim itself only scans for PNG files.
If the loader is missing, the plugin skips all SVG files without showing an
error and writes a warning to the log that lists them, along with the formats
that do work. A PNG or ICO file with the same name will still work. To check
what your installation supports:

```bash
python3 -c "
import gi; from gi.repository import GdkPixbuf
print(sorted({e for f in GdkPixbuf.Pixbuf.get_formats() for e in f.get_extensions()}))"
```

On Debian/Ubuntu, the SVG loader is in the `librsvg2-common` package.

Files whose names start with a dot are ignored.

### Default icons

Pages without a shortcode get `_default_folder` (if they have child pages) or
`_default_file`. These are ordinary files in `iconpages/icons/`; to change how
they look, just replace them with your own, SVG included. There is no separate
preference for this, and none is planned.

There is no dialog for assigning an icon to a tag ("Tags Manager"): it
duplicated the built-in "Tags" plugin without offering any advantage. The
"enable shortcodes" option is gone too: scanning page content is the only
mechanism that links an icon to a page, so it is always on. As before,
disabling the plugin removes its table from the index completely.

## Known limitations

If a page has several different `[ICON=...]` values at once, a special
"ambiguous" icon (a blue placeholder square) is shown rather than one of them.
This makes it easier to notice that something is wrong on the page than
silently picking one would. Similarly, `[ICON=xxx]` with a name that does not
exist shows a red square. To replace these placeholders with proper images,
put files named `_no_image.png` and `_several_icons.png` (or `.svg`) in
`iconpages/icons/`.

The red placeholder can also stick around, even though the page itself is
fine, after a failed save — for example, if the notebook is in a folder synced
by Dropbox, OneDrive or a similar service, and that service briefly locked the
file while syncing (on Windows this shows up as `[WinError 5] Access is
denied`). The page itself is not damaged, but the plugin's own icon index may
be left with an old or wrong value, and Zim's regular background reindexing
does not notice the mismatch because it looks at the file modification time
rather than the content. (Simply restarting Zim does not fix this, since
reindexing at startup works the same way.)

This is what **Tools → Rescan Icons** is for. It refreshes two independent
things:

- **the icon files** — it re-reads the `icons/` folder and clears the cache of
  rendered images. This is what you need after adding or replacing a file in
  `icons/`: without clearing the cache, the plugin would keep showing the
  previous image (including the red `_no_image` placeholder) until Zim is
  restarted;
- **the icon index** — it reads all pages directly from disk and brings the
  stored "page → icon name" mapping in line with their content. It also
  removes entries for pages that no longer exist.

The tree does not collapse or scroll while this happens: the model is not
rebuilt, and updates arrive one row at a time.

## Technical notes (for maintainers)

See also [MAINTENANCE](MAINTENANCE) (in Russian): what to check when Zim is
updated, and how to run the tests.

- `iconutils.py` — loading and caching icons (`GdkPixbuf`), case-insensitive
  matching of icon names to files (SVG/PNG/ICO, in that order of priority),
  checking which of these formats the local GdkPixbuf can handle, and parsing
  the `[ICON=name]` shortcode.
- `indexer.py` — `IconsIndexer`/`IconsView`: the plugin's own content indexer.
  It hooks into `notebook.index.update_iter` and stores `pagename -> icon` in
  a separate `iconlist` table in the notebook index.
- `panelview.py` — `IconsTreeStore` (extends `PageTreeStoreBase` from
  `zim.plugins.pageindex` with an icon column), `IconsPageTreeView`,
  `IconPagesPluginWidget` (the side pane widget) and `InsertIconDialog`.
- `__init__.py` — `IconPagesPlugin` + `IconPagesNotebookExtension` (keeps
  track of the index at notebook level, shared by all windows) +
  `IconPagesNotebookViewExtension` (the pane and the actions, per window).

One thing to be aware of when changing the code: in Zim 0.77.2, the core
method `Index.flag_reindex()` (the documented way to "reindex everything after
adding a new indexer") affects not only the page files but, by accident, the
notebook's root folder as well (the `source_file` of the root "page" is the
same as the id of the root folder in the `files` table). This makes
`update_folder()` in `zim/notebook/index/files.py` temporarily mark all
top-level pages for deletion, and they drop out of the index for a short time
(until the next pass). That is why `__init__.py` uses its own method,
`_backfill_existing_pages()`, instead of `flag_reindex()`: it reads existing
pages directly through `notebook.get_page(...).get_parsetree()` and does not
touch the file index at all. This looks like a bug in Zim 0.77.2 itself that
could affect any plugin calling `flag_reindex()` on a notebook that is already
open (potentially `tasklist`, for example, if it is enabled on a large
notebook that has already been indexed), so it may be worth reporting to the
Zim issue tracker separately.

Another point: when the tree model is rebuilt (`reload_model()` in
`panelview.py`), GTK loses track of which branches are expanded, because it is
literally a new model object. For this reason `rescan()` **never** calls
`reload_model()`. It relies on each processed page whose icon has changed
emitting a targeted `iconlist-changed` signal, which updates that one icon
cell in place (`IconsTreeStore.update_page()`). The index used to be repaired
by toggling an option in the preferences, and the tree collapsed because any
preference change triggered `reload_model()`. If you need another way to force
icons to be re-read, call `rescan()` rather than `reload_model()` for the same
reason. This is covered by `tests/test_live_editing.py` and
`tests/test_stale_index_recovery.py`, which check both the model object and
the set of expanded rows.

For the same reason, rebuilding the model is kept to a minimum. The plugin
preferences emit `changed` not only on an actual edit: it is also triggered by
pressing OK in the plugin preferences dialog without changing anything, and —
through the gio monitor on `preferences.conf` — by **any** rewrite of that
file (saving any preferences from any dialog, a second running copy of Zim, a
sync or backup tool that touched the file). When Zim re-reads the file, it
emits `changed` even for values that have not changed. Every such signal used
to rebuild the model and collapse branches that had been expanded by hand,
which looked like "the trees went out of sync with Page Index at a random
moment". Now `on_preferences_changed()` compares the icon size with the one
actually applied and only rebuilds the model if it is different, and
`reload_model()` itself remembers the expanded rows before rebuilding and
expands them again in the new model.

The scan itself runs in chunks of `BACKFILL_CHUNK` pages from
`GLib.idle_add()`, so that it does not freeze the interface on a large
notebook. There is no progress dialog on purpose: icons are updated in place
as the scan proceeds, and that is the feedback. The result is committed to the
database at the end of the scan, together with the version key. If Zim is
closed before that, an initial scan starts over the next time the notebook is
opened, while an interrupted manual "Rescan Icons" has to be run again.

After upgrading from a version with index format `0.9`, each notebook is
automatically rescanned once when it is first opened, because the old version
could leave the icon index incomplete.

## License

The plugin code is released under the MIT license, see [LICENSE](LICENSE). It
does not cover the icons in `icons/`:

- `crown-3.svg`, `comment-3.svg`, `crosshairs.svg`, `arrow-external.svg` are
  from the [Glyphs Poly](https://github.com/gorango/glyphs) set (Goran
  Spasojevic), MIT license, see [icons/LICENSE-glyphs](icons/LICENSE-glyphs);
- `_default_file.png`, `_default_folder.png`: their origin is not recorded,
  and the rights to them may belong to their authors.
