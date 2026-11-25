/* animated-wallpaper: live theme colours for GTK3 apps.
 *
 * GTK3 apps read ~/.config/gtk-3.0/gtk.css once at start, and some (GNOME Terminal) pin their theme
 * name, so nothing they load can change while they run.  This tiny GTK module is loaded into GTK3
 * apps through the standard "gtk-modules" setting; it adds one CSS provider that mirrors
 * ~/.config/animated-wallpaper/gtk3-live.css and reloads it whenever that file changes.
 * It does nothing else.  Build: see build.sh.  Remove: animated-wallpaper theme default. */
#include <gtk/gtk.h>
#include <gmodule.h>

static GtkCssProvider *provider = NULL;
static GFileMonitor *monitor = NULL;
static char *css_path = NULL;
static guint pending = 0;

static void load_css(void) {
    if (!provider) return;
    if (css_path && g_file_test(css_path, G_FILE_TEST_IS_REGULAR))
        gtk_css_provider_load_from_path(provider, css_path, NULL);   /* parse errors are just skipped */
    else
        gtk_css_provider_load_from_data(provider, "", -1, NULL);
}

static gboolean reload_cb(gpointer data) {
    pending = 0;
    load_css();
    return G_SOURCE_REMOVE;
}

static void on_changed(GFileMonitor *m, GFile *f, GFile *other, GFileMonitorEvent ev, gpointer data) {
    if (!pending)
        pending = g_timeout_add(200, reload_cb, NULL);               /* debounce: writers replace the file */
}

static void setup(void) {
    GdkScreen *screen = gdk_screen_get_default();
    if (provider || !screen) return;
    css_path = g_build_filename(g_get_user_config_dir(), "animated-wallpaper", "gtk3-live.css", NULL);
    provider = gtk_css_provider_new();
    load_css();
    gtk_style_context_add_provider_for_screen(screen, GTK_STYLE_PROVIDER(provider),
                                              GTK_STYLE_PROVIDER_PRIORITY_USER + 1);
    char *dir = g_path_get_dirname(css_path);
    GFile *gdir = g_file_new_for_path(dir);
    monitor = g_file_monitor_directory(gdir, G_FILE_MONITOR_NONE, NULL, NULL);
    if (monitor)
        g_signal_connect(monitor, "changed", G_CALLBACK(on_changed), NULL);
    g_object_unref(gdir);
    g_free(dir);
}

/* never unload: our provider and file monitor live for the rest of the process */
G_MODULE_EXPORT const gchar *g_module_check_init(GModule *module) {
    g_module_make_resident(module);
    return NULL;
}

G_MODULE_EXPORT void gtk_module_init(gint *argc, gchar ***argv) { setup(); }
G_MODULE_EXPORT void gtk_module_display_init(GdkDisplay *display) { setup(); }
