package dev.vaguito.terminal;

/** Short-window RMS relative to full scale, displayed with a -90 dBFS floor. */
final class SignalLevel {
    static int rms(short[] samples, int count) {
        if (count < 1 || count > samples.length) throw new IllegalArgumentException();
        long sum = 0;
        for (int i = 0; i < count; i++) sum += (long) samples[i] * samples[i];
        if (sum == 0) return -90;
        double power = sum / (count * 32768.0 * 32768.0);
        return Math.max(-90, (int) Math.round(10 * Math.log10(power)));
    }
}
