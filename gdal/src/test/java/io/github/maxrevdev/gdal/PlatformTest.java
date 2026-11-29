package io.github.maxrevdev.gdal;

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
}
