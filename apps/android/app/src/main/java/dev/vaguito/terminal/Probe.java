package dev.vaguito.terminal;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.UUID;

/** The server emits compact ASCII JSON as specified by ADR-0034. */
public final class Probe {
    private final UUID id;
    private boolean consumed;

    public Probe(UUID id) {
        if (id == null || (id.getMostSignificantBits() | id.getLeastSignificantBits()) == 0) {
            throw new IllegalArgumentException("Invalid request");
        }
        this.id = id;
    }

    private byte[] frame(String type) {
        String json = "{\"v\":1,\"type\":\"" + type + "\",\"id\":\"" + id + "\"}";
        return json.getBytes(StandardCharsets.US_ASCII);
    }

    public byte[] ping() {
        return frame("ping");
    }

    public synchronized boolean accept(byte[] reply) {
        if (consumed || reply == null || reply.length > 256 || !Arrays.equals(reply, frame("pong"))) {
            return false;
        }
        consumed = true;
        return true;
    }

    public static boolean selfTest() {
        Probe sample = new Probe(UUID.fromString("1fcad437-c5f3-4581-a623-0f74519b235a"));
        byte[] expected = "{\"v\":1,\"type\":\"ping\",\"id\":\"1fcad437-c5f3-4581-a623-0f74519b235a\"}"
                .getBytes(StandardCharsets.US_ASCII);
        byte[] reply = "{\"v\":1,\"type\":\"pong\",\"id\":\"1fcad437-c5f3-4581-a623-0f74519b235a\"}"
                .getBytes(StandardCharsets.US_ASCII);
        return Arrays.equals(sample.ping(), expected) && !sample.accept(expected)
                && sample.accept(reply) && !sample.accept(reply);
    }
}
