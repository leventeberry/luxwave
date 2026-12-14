"""Small GTK helpers shared by the main window and the theme editor."""
from gi.repository import Gdk, Gio, GLib, Gtk


def rgba_hex(rgba):
    return "#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in (rgba.red, rgba.green, rgba.blue)))


def hex_rgba(h):
    c = Gdk.RGBA()
    c.parse(h[:7] if h and h.startswith("#") else "#ffffff")
    return c


def paint(widget, color):
    """Give a button a solid background color."""
    prov = Gtk.CssProvider()
    prov.load_from_string(f"button {{ background: {color}; }}")
    widget.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)


def pick_file(parent, title, on_path, kinds="", mimes=(), patterns=(), save_as=None):
    """Open (or, with save_as=<suggested name>, save) a file; on_path(path) runs if the user picks one."""
    dlg = Gtk.FileDialog(title=title)
    if mimes or patterns:
        filt = Gtk.FileFilter(name=kinds)
        for m in mimes:
            filt.add_mime_type(m)
        for p in patterns:
            filt.add_pattern(p)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filt)
        dlg.set_filters(filters)
        dlg.set_default_filter(filt)

    def done(d, res):
        try:
            f = d.save_finish(res) if save_as else d.open_finish(res)
        except GLib.Error:
            return
        on_path(f.get_path())
    if save_as:
        dlg.set_initial_name(save_as)
        dlg.save(parent, None, done)
    else:
        dlg.open(parent, None, done)


def copy_into(src, folder):
    """Copy a file into folder (themes and the screen keep their own copies). Returns the new path."""
    import os
    import shutil
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, os.path.basename(src))
    if os.path.abspath(src) != os.path.abspath(dest):
        shutil.copyfile(src, dest)
    return dest
