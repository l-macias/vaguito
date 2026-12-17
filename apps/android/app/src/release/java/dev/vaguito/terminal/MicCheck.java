package dev.vaguito.terminal;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.SystemClock;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.util.Arrays;

/** Foreground-only local meter. The worker owns the recorder until release. */
final class MicCheck {
    private static final int REQUEST = 701;
    private static final String MIC = Manifest.permission.RECORD_AUDIO;
    private Button button;
    private Button playback;
    private TextView state;
    private ProgressBar meter;
    private Thread worker;

    void install(Activity activity, SoundCheck sound) {
        button = activity.findViewById(R.id.mic);
        playback = activity.findViewById(R.id.sound);
        meter = activity.findViewById(R.id.meter);
        state = activity.findViewById(R.id.mic_state);
        button.setOnClickListener(view -> {
            if (worker != null) {
                stop();
                return;
            }
            if (activity.checkSelfPermission(MIC) != PackageManager.PERMISSION_GRANTED) {
                activity.requestPermissions(new String[]{MIC}, REQUEST);
                return;
            }
            sound.close();
            playback.setText(R.string.sound_start);
            TextView audioState = activity.findViewById(R.id.sound_state);
            audioState.setText(R.string.sound_help);
            playback.setEnabled(false);
            button.setText(R.string.mic_stop);
            state.setText(R.string.mic_running);
            worker = new Thread(() -> measure(activity), "local-meter");
            worker.start();
        });
    }

    void permissionResult(int request, int[] grants) {
        if (request == REQUEST) {
            state.setText(grants.length == 1 && grants[0] == PackageManager.PERMISSION_GRANTED
                    ? R.string.mic_ready : R.string.mic_denied);
        }
    }

    void stop() {
        if (worker != null) {
            button.setEnabled(false);
            worker.interrupt();
        }
    }

    private void measure(Activity activity) {
        Thread owner = Thread.currentThread();
        SoundActivity detector = new SoundActivity();
        short[] samples = new short[SoundActivity.FRAME];
        int used = 0;
        AudioRecord recorder = null;
        int low = 1;
        int high = -91;
        boolean failed = false;
        try {
            int rate = 16000;
            int mono = AudioFormat.CHANNEL_IN_MONO;
            int pcm = AudioFormat.ENCODING_PCM_16BIT;
            int min = AudioRecord.getMinBufferSize(rate, mono, pcm);
            if (min <= 0) throw new IllegalStateException();
            if (owner.isInterrupted()) return;
            if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                    != PackageManager.PERMISSION_GRANTED) throw new SecurityException();
            recorder = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, mono, pcm,
                    Math.max(min, samples.length * 8));
            if (recorder.getState() != AudioRecord.STATE_INITIALIZED) throw new IllegalStateException();
            if (owner.isInterrupted()) return;
            recorder.startRecording();
            if (recorder.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                throw new IllegalStateException();
            }
            long end = SystemClock.elapsedRealtime() + 20000L;
            while (!owner.isInterrupted() && SystemClock.elapsedRealtime() < end) {
                int n = recorder.read(samples, used, samples.length - used,
                        AudioRecord.READ_NON_BLOCKING);
                if (n < 0) throw new IllegalStateException();
                if (n == 0) {
                    Thread.sleep(15);
                    continue;
                }
                used += n;
                if (used < samples.length) continue;
                int level = SignalLevel.rms(samples, used);
                Arrays.fill(samples, (short) 0);
                used = 0;
                low = Math.min(level, low);
                high = Math.max(level, high);
                detector.update(level);
                String label = detector.ready()
                        ? activity.getString(R.string.mic_level,
                                activity.getString(detector.active()
                                        ? R.string.mic_detected : R.string.mic_waiting),
                                detector.events(), level, detector.floor())
                        : activity.getString(R.string.mic_calibration, detector.secondsLeft());
                activity.runOnUiThread(() -> {
                    if (worker != owner || owner.isInterrupted()) return;
                    meter.setProgress(level + 90);
                    state.setText(label);
                });
            }
        } catch (InterruptedException stopped) {
            owner.interrupt();
        } catch (IllegalArgumentException | IllegalStateException | SecurityException unavailable) {
            failed = true;
        } finally {
            Arrays.fill(samples, (short) 0);
            if (recorder != null) recorder.release();
            String message = failed ? activity.getString(R.string.mic_error)
                    : high < -90 ? activity.getString(owner.isInterrupted()
                            ? R.string.mic_idle : R.string.mic_error)
                    : !detector.ready() ? activity.getString(R.string.mic_short)
                    : activity.getString(R.string.mic_end, detector.events(), detector.floor(),
                            low, high);
            activity.runOnUiThread(() -> {
                if (worker != owner) return;
                worker = null;
                button.setEnabled(true);
                button.setText(R.string.mic_start);
                playback.setEnabled(true);
                meter.setProgress(0);
                state.setText(message);
            });
        }
    }
}
