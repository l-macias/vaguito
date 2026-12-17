package dev.vaguito.terminal;

import android.app.Activity;

/** The offline lab has no network permission. */
final class LinkPanel {
    void install(Activity activity) {}
    void pause() {}
    void permissionResult(int request, int[] grants) {}
    void close() {}
}
