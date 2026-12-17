package dev.vaguito.terminal;

import android.app.Activity;
import android.os.SystemClock;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class LinkPanel {
    private final MicCheck mic = new MicCheck();
    private final SoundCheck sound = new SoundCheck();
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile GuestLink current;

    void install(Activity activity) {
        LinearLayout container = activity.findViewById(R.id.content);
        activity.getLayoutInflater().inflate(R.layout.link, container, true);
        sound.install(activity);
        mic.install(activity, sound);
        EditText address = activity.findViewById(R.id.endpoint);
        EditText pin = activity.findViewById(R.id.code);
        Button button = activity.findViewById(R.id.connect);
        TextView state = activity.findViewById(R.id.link_state);
        activity.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
        button.setOnClickListener(view -> {
            if (current != null) {
                stop();
                state.setText(R.string.stopped);
                button.setText(R.string.connect);
                return;
            }
            String endpoint = address.getText().toString().trim();
            String code = pin.getText().toString();
            pin.setText("");
            if (!code.matches("[0-9]{12}")) {
                state.setText(R.string.invalid_link);
                return;
            }
            try {
                GuestLink link = new GuestLink(endpoint, 38443);
                current = link;
                button.setText(R.string.disconnect);
                state.setText(R.string.pairing);
                worker.execute(() -> run(activity, state, button, link, code));
            } catch (GeneralSecurityException | IllegalArgumentException invalid) {
                state.setText(R.string.invalid_link);
            }
        });
    }

    private void run(Activity activity, TextView state, Button button, GuestLink link, String code) {
        int result = R.string.declined;
        try {
            link.pair(code);
            long deadline = SystemClock.elapsedRealtime() + 900000L;
            int count = 0;
            while (current == link && SystemClock.elapsedRealtime() < deadline) {
                try {
                    link.ping();
                    String status = activity.getString(R.string.authenticated, ++count);
                    activity.runOnUiThread(() -> { if (current == link) state.setText(status); });
                } catch (GuestLink.Denied denied) {
                    throw denied;
                } catch (IOException offline) {
                    activity.runOnUiThread(() -> {
                        if (current == link) state.setText(R.string.reconnecting);
                    });
                }
                Thread.sleep(10000L);
            }
            result = R.string.stopped;
        } catch (IOException ignored) {
            result = R.string.declined;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        } finally {
            link.close();
            int message = result;
            activity.runOnUiThread(() -> {
                if (current == link) {
                    current = null;
                    button.setText(R.string.connect);
                    state.setText(message);
                }
            });
        }
    }

    private void stop() {
        GuestLink old = current;
        current = null;
        if (old != null) worker.execute(old::close);
    }

    void pause() { mic.stop(); }

    void permissionResult(int request, int[] grants) { mic.permissionResult(request, grants); }

    void close() {
        mic.stop();
        sound.close();
        stop();
        worker.shutdown();
    }
}
