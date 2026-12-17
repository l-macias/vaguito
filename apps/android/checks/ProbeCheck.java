import dev.vaguito.terminal.Probe;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

public final class ProbeCheck {
    public static void main(String[] args) {
        if (!Probe.selfTest()) throw new AssertionError("ADR-0034");
        UUID id = UUID.randomUUID();
        Probe probe = new Probe(id);
        byte[] response = ("{\"v\":1,\"type\":\"pong\",\"id\":\"" + id + "\"}")
                .getBytes(StandardCharsets.US_ASCII);
        if (probe.accept(null) || probe.accept(new byte[257]) || probe.accept(probe.ping())
                || new Probe(UUID.randomUUID()).accept(response)
                || !probe.accept(response) || probe.accept(response)) {
            throw new AssertionError("Correlation or replay failed");
        }
        try {
            new Probe(new UUID(0, 0));
            throw new AssertionError("Nil UUID");
        } catch (IllegalArgumentException expected) {
            System.out.println("Probe v1 OK");
        }
    }
}
