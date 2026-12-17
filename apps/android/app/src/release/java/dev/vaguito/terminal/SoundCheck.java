package dev.vaguito.terminal;

import android.app.Activity;
import android.media.MediaPlayer;
import android.widget.Button;
import android.widget.TextView;

/** One bundled clip. Only an explicit local press can start playback. */
final class SoundCheck {
    private MediaPlayer current;

    void install(Activity activity) {
        Button button = activity.findViewById(R.id.sound);
        TextView state = activity.findViewById(R.id.sound_state);
        button.setOnClickListener(view -> {
            if (current != null) {
                finish(button, state, R.string.sound_stopped);
                return;
            }
            try {
                current = MediaPlayer.create(activity, R.raw.terminal_chime);
                if (current == null) {
                    finish(button, state, R.string.sound_failed);
                    return;
                }
                current.setOnCompletionListener(player -> {
                    if (current == player) finish(button, state, R.string.sound_done);
                });
                current.setOnErrorListener((player, what, extra) -> {
                    if (current == player) finish(button, state, R.string.sound_failed);
                    return true;
                });
                button.setText(R.string.sound_stop);
                state.setText(R.string.sound_playing);
                current.start();
            } catch (IllegalStateException | SecurityException failure) {
                finish(button, state, R.string.sound_failed);
            }
        });
    }

    private void finish(Button button, TextView state, int message) {
        close();
        button.setText(R.string.sound_start);
        state.setText(message);
    }

    void close() {
        MediaPlayer old = current;
        current = null;
        if (old != null) old.release();
    }
}
