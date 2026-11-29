package io.github.maxrevdev.gdal;

import java.nio.charset.StandardCharsets;
import java.nio.file.Paths;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class PlatformTest {
    @Test void mapsSupportedArchitectures() {
        assertEquals("linux-x86_64", GdalNatives.classifier("Linux", "amd64"));
        assertEquals("linux-aarch64", GdalNatives.classifier("Linux", "aarch64"));
        assertEquals("osx-aarch64", GdalNatives.classifier("Mac OS X", "arm64"));
        assertEquals("osx-x86_64", GdalNatives.classifier("Mac OS X", "x86_64"));
        assertEquals("windows-x86_64", GdalNatives.classifier("Windows 11", "amd64"));
        assertThrows(IllegalStateException.class, () -> GdalNatives.classifier("Windows", "arm64"));
    }

    @Test void unsupportedPlatformErrorReportsTheOsAndArchitecture() throws Exception {
        String java = Paths.get(System.getProperty("java.home"), "bin", "java").toString();
        Process process = new ProcessBuilder(java, "-Dos.arch=riscv64", "-Dgdal.native.path=",
            "-cp", System.getProperty("test.classpath"), PlainBindingsProcess.class.getName(), "unavailable")
            .redirectErrorStream(true).start();
        assertTrue(process.waitFor(30, TimeUnit.SECONDS));
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        assertEquals(0, process.exitValue(), output);
        assertTrue(output.contains("Unable to prepare GDAL natives: Unsupported GDAL platform: "
            + System.getProperty("os.name") + " / riscv64"), output);
    }
}
