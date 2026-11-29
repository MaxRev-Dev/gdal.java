package io.github.maxrevdev.gdal;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ConcurrencyTest {
    @Test void explicitNativeDirectoryDoesNotExtract() throws Exception {
        GdalNatives.load();
        Path nativeRoot = GdalNatives.root();
        Path home = Files.createTempDirectory("gdal-java-override");
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        Process process = new ProcessBuilder(java, "-Duser.home=" + home, "-Dgdal.native.path=" + nativeRoot,
            "-cp", System.getProperty("test.classpath"), PlainBindingsProcess.class.getName())
            .redirectErrorStream(true).start();
        assertTrue(process.waitFor(180, TimeUnit.SECONDS));
        assertEquals(0, process.exitValue(), new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8));
        assertFalse(Files.exists(home.resolve(".cache/gdal-java")));
    }

    @Test void missingOverrideLeavesUpstreamAvailabilityUsable() throws Exception {
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        Process process = new ProcessBuilder(java, "-Dgdal.native.path=" + Files.createTempDirectory("gdal-java-missing"),
            "-cp", System.getProperty("test.classpath"), PlainBindingsProcess.class.getName(), "unavailable")
            .redirectErrorStream(true).start();
        assertTrue(process.waitFor(30, TimeUnit.SECONDS));
        assertEquals(0, process.exitValue(), new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8));
    }

    @Test void temporaryFallbackIsPrivateAndPerUser() throws Exception {
        Path temporary = Files.createTempDirectory("gdal-java-tmp");
        Path invalidHome = Files.createTempFile("gdal-java-home", ".tmp");
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        Process process = new ProcessBuilder(java, "-Duser.home=" + invalidHome, "-Djava.io.tmpdir=" + temporary,
            "-cp", System.getProperty("test.classpath"), PlainBindingsProcess.class.getName())
            .redirectErrorStream(true).start();
        assertTrue(process.waitFor(180, TimeUnit.SECONDS));
        assertEquals(0, process.exitValue(), new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8));
        String user = System.getProperty("user.name", "unknown").replaceAll("[^A-Za-z0-9_.-]", "_");
        Path cache = temporary.resolve("gdal-java-" + (user.isEmpty() ? "unknown" : user));
        assertTrue(Files.isDirectory(cache));
        if (Files.getFileStore(cache).supportsFileAttributeView("posix"))
            assertEquals(PosixFilePermissions.fromString("rwx------"), Files.getPosixFilePermissions(cache));
    }

    @Test void upstreamBindingsConfigureBundledDataWithoutFacade() throws Exception {
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        ProcessBuilder builder = new ProcessBuilder(java, "-cp", System.getProperty("test.classpath"),
            PlainBindingsProcess.class.getName());
        builder.environment().put("GDAL_DATA", "/nonexistent/gdal-java-data");
        builder.environment().put("PROJ_DATA", "/nonexistent/gdal-java-proj");
        builder.redirectErrorStream(true);
        Process process = builder.start();
        assertTrue(process.waitFor(180, TimeUnit.SECONDS));
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertEquals(0, process.exitValue(), output);
    }

    @Test void twoProcessesAndTwoThreadsShareTheExtractionCache() throws Exception {
        Path home = Files.createTempDirectory("gdal-java-concurrent");
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        ProcessBuilder builder = new ProcessBuilder(java, "-Duser.home=" + home, "-cp",
            System.getProperty("test.classpath"), ConcurrentLoaderProcess.class.getName());
        builder.redirectErrorStream(true);
        Process first = builder.start();
        Process second = builder.start();
        assertTrue(first.waitFor(180, TimeUnit.SECONDS));
        assertTrue(second.waitFor(180, TimeUnit.SECONDS));
        String firstOutput = new String(first.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        String secondOutput = new String(second.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertEquals(0, first.exitValue(), firstOutput);
        assertEquals(0, second.exitValue(), secondOutput);
    }
}
