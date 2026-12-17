package dev.vaguito.terminal;

import java.util.Arrays;

/** Per-session relative level detector. One complete 50 ms frame per update. */
final class SoundActivity {
    static final int FRAME = 800;
    private static final int WARMUP = 60;
    private static final int HISTORY = 160;
    private final int[] recent = new int[HISTORY];
    private final int[] ordered = new int[HISTORY];
    private int frames;
    private int above;
    private int below;
    private int events;
    private int floor;
    private int margin;
    private boolean active;

    boolean ready() { return frames >= WARMUP; }
    boolean active() { return active; }
    int events() { return events; }
    int floor() { return floor; }
    int secondsLeft() { return Math.max(0, (WARMUP - frames + 19) / 20); }

    void update(int level) {
        if (level < -90 || level > 0) throw new IllegalArgumentException();
        if (ready()) {
            if (!active) {
                above = level >= floor + margin ? above + 1 : 0;
                if (above == 3) {
                    active = true;
                    events++;
                    above = 0;
                }
            } else {
                below = level < floor + margin / 2 ? below + 1 : 0;
                if (below == 10) {
                    active = false;
                    below = 0;
                }
            }
        }
        recent[frames++ % HISTORY] = level;
        if (ready() && frames % 5 == 0) {
            int size = Math.min(frames, HISTORY);
            System.arraycopy(recent, 0, ordered, 0, size);
            Arrays.sort(ordered, 0, size);
            floor = ordered[size / 4];
            int spread = ordered[size / 2] - floor;
            margin = Math.max(7, Math.min(14, spread + 5));
        }
    }
}
