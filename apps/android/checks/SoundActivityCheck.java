package dev.vaguito.terminal;

public final class SoundActivityCheck {
    private static void require(boolean ok) {
        if (!ok) throw new AssertionError("Unexpected acoustic state");
    }

    private static void feed(SoundActivity detector, int level, int count) {
        for (int i = 0; i < count; ++i) detector.update(level);
    }

    public static void main(String[] args) {
        for (int base : new int[]{-90, -77, -54, -31}) {
            SoundActivity d = new SoundActivity();
            require(!d.ready() && d.secondsLeft() == 3 && d.events() == 0);
            feed(d, base + 18, 5);
            feed(d, base, 54);
            require(!d.ready());
            d.update(base);
            require(d.ready() && d.floor() == base && d.events() == 0);
            feed(d, base + 20, 2);
            d.update(base);
            require(!d.active());
            feed(d, base + 12, 3);
            require(d.active() && d.events() == 1);
            feed(d, base, 9);
            feed(d, base + 11, 4);
            require(d.active() && d.events() == 1);
            feed(d, base, 10);
            require(!d.active());
            feed(d, base + 11, 3);
            require(d.events() == 2);
            feed(d, base + 11, 180);
            require(d.floor() == base + 11 && !d.active() && d.events() == 2);
            feed(d, base, 180);
            require(d.floor() == base && d.events() == 2);
        }
        SoundActivity d = new SoundActivity();
        for (int i = 0; i < 400; i++) d.update(-65 + (i % 4));
        require(d.events() == 0);
        for (int invalid : new int[]{-91, 1}) {
            try {
                d.update(invalid);
                throw new AssertionError();
            } catch (IllegalArgumentException expected) { /* outside meter range */ }
        }
        System.out.println("SoundActivity OK");
    }
}
