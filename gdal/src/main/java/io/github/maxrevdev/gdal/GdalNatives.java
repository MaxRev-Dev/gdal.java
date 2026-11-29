package io.github.maxrevdev.gdal;

import java.io.IOException;
import java.io.InputStream;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Properties;
import java.util.UUID;

/** Loads the packaged JNI library and its native dependencies once per JVM. */
public final class GdalNatives {
    private static Path loadedRoot;

    private GdalNatives() { }

    public static synchronized void load() {
        if (loadedRoot != null) return;
        String classifier = classifier(System.getProperty("os.name"), System.getProperty("os.arch"));
        try {
            String override = System.getProperty("gdal.native.path");
            Path root;
            if (override != null && !override.isEmpty()) {
                root = Paths.get(override).toAbsolutePath();
            } else {
                Properties properties = new Properties();
                try (InputStream input = resource("META-INF/gdal-java/version.properties")) {
                    properties.load(input);
                }
                String version = properties.getProperty("version");
                if (version == null || !version.matches("[A-Za-z0-9._-]+"))
                    throw new IOException("Invalid bundled version");
                String prefix = "META-INF/gdal-java/" + version + "/" + classifier + "/";
                List<Entry> entries = readIndex(prefix);
                Path base = cacheBase().resolve(version);
                Files.createDirectories(base);
                root = base.resolve(classifier);
                try (FileChannel channel = FileChannel.open(base.resolve(classifier + ".lock"),
                        StandardOpenOption.CREATE, StandardOpenOption.WRITE);
                     FileLock ignored = channel.lock()) {
                    if (!valid(root, entries)) {
                        Path temp = base.resolve(classifier + ".tmp-" + UUID.randomUUID());
                        try {
                            Files.createDirectories(temp);
                            for (Entry entry : entries) {
                                Path target = temp.resolve(entry.path);
                                Files.createDirectories(target.getParent());
                                try (InputStream in = resource(prefix + entry.path)) {
                                    Files.copy(in, target);
                                }
                            }
                            if (!valid(temp, entries)) throw new IOException("Native resource checksum mismatch");
                            deleteTree(root);
                            try {
                                Files.move(temp, root, StandardCopyOption.ATOMIC_MOVE);
                            } catch (AtomicMoveNotSupportedException e) {
                                Files.move(temp, root);
                            }
                        } finally {
                            deleteTree(temp);
                        }
                    }
                }
            }
            Path library = root.resolve("lib").resolve(System.mapLibraryName("gdalalljni"));
            try {
                System.load(library.toAbsolutePath().toString());
            } catch (UnsatisfiedLinkError e) {
                throw new IllegalStateException("Cannot load GDAL JNI from " + library
                    + ". Linux bundles require glibc 2.35 or later; musl is unsupported.", e);
            }
            loadedRoot = root;
        } catch (IOException e) {
            throw new IllegalStateException("Unable to prepare GDAL natives for " + classifier + ": " + e.getMessage(), e);
        }
    }

    static synchronized Path root() {
        load();
        return loadedRoot;
    }

    static String classifier(String osName, String archName) {
        String os = osName.toLowerCase(Locale.ROOT);
        String arch = archName.toLowerCase(Locale.ROOT);
        String cpu = arch.equals("amd64") || arch.equals("x86_64") ? "x86_64"
            : arch.equals("aarch64") || arch.equals("arm64") ? "aarch64" : null;
        String platform = os.startsWith("linux") ? "linux" : os.startsWith("mac") || os.startsWith("darwin") ? "osx"
            : os.startsWith("windows") ? "windows" : null;
        if (cpu == null || platform == null || (platform.equals("windows") && !cpu.equals("x86_64")))
            throw new IllegalStateException("Unsupported GDAL platform: " + osName + " / " + archName);
        return platform + "-" + cpu;
    }

    private static Path cacheBase() {
        String home = System.getProperty("user.home");
        if (home != null && !home.isEmpty()) {
            Path cache = Paths.get(home, ".cache", "gdal-java");
            try {
                Files.createDirectories(cache);
                if (Files.isWritable(cache)) return cache;
            } catch (IOException | SecurityException ignored) { }
        }
        return Paths.get(System.getProperty("java.io.tmpdir"), "gdal-java");
    }

    private static InputStream resource(String name) throws IOException {
        InputStream in = GdalNatives.class.getClassLoader().getResourceAsStream(name);
        if (in == null) throw new IOException("Missing classpath resource " + name + "; add the matching gdal-natives classifier");
        return in;
    }

    private static List<Entry> readIndex(String prefix) throws IOException {
        List<Entry> entries = new ArrayList<>();
        boolean hasLoadOrder = false;
        try (InputStream in = resource(prefix + "index.sha256")) {
            String text = new String(in.readAllBytes(), StandardCharsets.UTF_8);
            for (String line : text.split("\\R")) {
                if (line.isEmpty()) continue;
                if (line.startsWith("# load ")) {
                    if (hasLoadOrder || !line.equals("# load lib/" + System.mapLibraryName("gdalalljni")))
                        throw new IOException("Invalid native load order");
                    hasLoadOrder = true;
                    continue;
                }
                if (!line.matches("[0-9a-f]{64}  [A-Za-z0-9_./+@-]+")) throw new IOException("Invalid native index entry");
                String path = line.substring(66);
                Path relative = Paths.get(path);
                if (relative.isAbsolute() || !relative.normalize().equals(relative) || path.startsWith("../"))
                    throw new IOException("Unsafe native index path: " + path);
                entries.add(new Entry(path, line.substring(0, 64)));
            }
        }
        if (entries.isEmpty() || !hasLoadOrder) throw new IOException("Incomplete native index");
        return entries;
    }

    private static boolean valid(Path root, List<Entry> entries) throws IOException {
        for (Entry entry : entries) {
            Path file = root.resolve(entry.path);
            if (!Files.isRegularFile(file) || !sha256(file).equals(entry.digest)) return false;
        }
        return true;
    }

    private static String sha256(Path path) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream in = Files.newInputStream(path)) {
                byte[] buffer = new byte[65536];
                for (int n; (n = in.read(buffer)) != -1;) digest.update(buffer, 0, n);
            }
            StringBuilder result = new StringBuilder();
            for (byte b : digest.digest()) result.append(String.format("%02x", b & 255));
            return result.toString();
        } catch (NoSuchAlgorithmException e) { throw new AssertionError(e); }
    }

    private static void deleteTree(Path path) throws IOException {
        if (!Files.exists(path)) return;
        try (java.util.stream.Stream<Path> paths = Files.walk(path)) {
            for (Path p : (Iterable<Path>) paths.sorted(Comparator.reverseOrder())::iterator) Files.delete(p);
        }
    }

    private static final class Entry {
        final String path;
        final String digest;
        Entry(String path, String digest) { this.path = path; this.digest = digest; }
    }
}
