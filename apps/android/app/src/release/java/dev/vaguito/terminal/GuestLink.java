package dev.vaguito.terminal;

import java.io.Closeable;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.UUID;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLHandshakeException;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** The complete leaf fingerprint is supplied out of band by the operator. */
final class GuestLink implements Closeable {
    private final InetSocketAddress address;
    private final SSLContext context;
    private byte[] credentials;
    private volatile boolean closed;
    private volatile Socket active;

    static final class Denied extends IOException {
        private static final long serialVersionUID = 1L;
    }

    GuestLink(String endpoint, int port) throws GeneralSecurityException {
        if (!endpoint.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}x[0-9a-f]{64}")) {
            throw new IllegalArgumentException();
        }
        String[] parts = endpoint.split("x");
        for (String octet : parts[0].split("\\.")) {
            if (Integer.parseInt(octet) > 255) throw new IllegalArgumentException();
        }
        address = new InetSocketAddress(parts[0], port);
        byte[] pin = new byte[32];
        for (int i = 0; i < pin.length; i++) {
            pin[i] = (byte) Integer.parseInt(parts[1].substring(2*i, 2*i+2), 16);
        }
        context = SSLContext.getInstance("TLSv1.2");
        context.init(null, new TrustManager[] { new LeafPin(pin) }, null);
    }

    private static final class LeafPin implements X509TrustManager {
        private final byte[] expected;
        LeafPin(byte[] pin) { expected = pin; }
        @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        @Override public void checkClientTrusted(X509Certificate[] chain, String auth)
                throws CertificateException { throw new CertificateException(); }
        @Override public void checkServerTrusted(X509Certificate[] chain, String auth)
                throws CertificateException {
            if (chain == null || chain.length != 1) throw new CertificateException();
            try {
                chain[0].checkValidity();
                byte[] digest = MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                if (!MessageDigest.isEqual(expected, digest)) throw new CertificateException();
            } catch (GeneralSecurityException e) {
                throw new CertificateException(e);
            }
        }
    }

    void pair(String code) throws IOException {
        if (!code.matches("[0-9]{12}") || credentials != null) throw new IllegalArgumentException();
        byte[] value = send(code);
        synchronized (this) {
            if (closed || value.length != 96) {
                Arrays.fill(value, (byte) 0);
                throw new Denied();
            }
            credentials = value;
        }
    }

    void ping() throws IOException { send(null); }

    private byte[] send(String code) throws IOException {
        try (SSLSocket socket = (SSLSocket) context.getSocketFactory().createSocket()) {
            active = socket;
            if (closed) throw new Denied();
            socket.setEnabledProtocols(new String[]{"TLSv1.2"});
            socket.connect(address, 4000);
            socket.setSoTimeout(5000);
            socket.startHandshake();
            DataOutputStream out = new DataOutputStream(socket.getOutputStream());
            DataInputStream in = new DataInputStream(socket.getInputStream());
            UUID id = UUID.randomUUID();
            Probe probe = new Probe(id);
            if (code != null) {
                out.writeBytes("VP1" + code);
            } else {
                out.writeBytes("VG1");
                byte[] copy;
                synchronized (this) {
                    if (credentials == null || closed) throw new Denied();
                    copy = credentials.clone();
                }
                try { out.write(copy); } finally { Arrays.fill(copy, (byte) 0); }
                out.writeLong(id.getMostSignificantBits());
                out.writeLong(id.getLeastSignificantBits());
                byte[] frame = probe.ping();
                out.writeShort(frame.length);
                out.write(frame);
            }
            out.flush();
            int size = in.readUnsignedShort();
            if (size == 0 || size > 256) throw new Denied();
            byte[] reply = new byte[size];
            in.readFully(reply);
            if (code == null && !probe.accept(reply)) throw new Denied();
            return reply;
        } catch (SSLHandshakeException e) {
            throw new Denied();
        } finally {
            active = null;
        }
    }

    @Override public synchronized void close() {
        closed = true;
        if (credentials != null) Arrays.fill(credentials, (byte) 0);
        credentials = null;
        Socket socket = active;
        if (socket != null) {
            try { socket.close(); } catch (IOException ignored) { /* already stopped */ }
        }
    }
}
