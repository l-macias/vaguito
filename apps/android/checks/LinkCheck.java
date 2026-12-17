package dev.vaguito.terminal;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

public final class LinkCheck {
    public static void main(String[] args) throws Exception {
        BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.US_ASCII));
        String endpoint = input.readLine();
        int port = Integer.parseInt(input.readLine());
        String code = input.readLine();
        try (GuestLink wrong = new GuestLink("127.0.0.1x" + "0".repeat(64), port)) {
            wrong.pair(code);
            throw new AssertionError("Wrong certificate accepted");
        } catch (GuestLink.Denied expected) {
            // No code transmitted.
        }
        try (GuestLink right = new GuestLink(endpoint, port)) {
            right.pair(code);
            right.ping();
            right.ping();
        }
    }
}
