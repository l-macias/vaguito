package dev.vaguito.terminal;

import java.util.Arrays;

public final class SignalLevelCheck {
    private static void require(boolean valid) {
        if (!valid) throw new AssertionError();
    }
    public static void main(String[] args) {
        short[] frame = new short[1600];
        require(SignalLevel.rms(frame, frame.length) == -90);
        Arrays.fill(frame, Short.MIN_VALUE);
        require(SignalLevel.rms(frame, frame.length) == 0);
        frame[0] = 16384;
        frame[1] = -16384;
        require(SignalLevel.rms(frame, 2) == -6);
        frame[0] = 0;
        require(SignalLevel.rms(frame, 2) == -9);
        for (int count : new int[]{-1, 0, 1601}) {
            try {
                SignalLevel.rms(frame, count);
                throw new AssertionError();
            } catch (IllegalArgumentException expected) { /* invalid read */ }
        }
        System.out.println("SignalLevel OK");
    }
}
