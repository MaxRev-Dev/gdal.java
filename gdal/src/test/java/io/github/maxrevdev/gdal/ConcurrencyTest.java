package io.github.maxrevdev.gdal;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ConcurrencyTest {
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
