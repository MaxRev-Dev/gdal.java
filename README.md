# GDAL for Java

Use the upstream `org.gdal.*` Java bindings with native GDAL and PROJ libraries
from the same release. A separate GDAL installation is unnecessary.

## Install

Use Java 11 or later. Add `io.github.maxrev-dev:gdal` and one
`io.github.maxrev-dev:gdal-natives` runtime dependency for each platform
where you run the application, including developer machines. Use the same
version for all GDAL dependencies. The examples use version `3.13.4.708`.
See [Maven Central](https://central.sonatype.com/artifact/io.github.maxrev-dev/gdal/versions)
for published versions.

The examples install Linux x86-64 only. Uncomment the second runtime
dependency to use the same application on both x86-64 and ARM64, for example
in a multi-architecture Docker image.

**Gradle Kotlin DSL**

```kotlin
repositories { mavenCentral() }

dependencies {
    implementation("io.github.maxrev-dev:gdal:3.13.4.708")
    runtimeOnly("io.github.maxrev-dev:gdal-natives:3.13.4.708:linux-x86_64")
    // runtimeOnly("io.github.maxrev-dev:gdal-natives:3.13.4.708:linux-aarch64")
}
```

**Gradle Groovy DSL**

```groovy
repositories { mavenCentral() }

dependencies {
    implementation 'io.github.maxrev-dev:gdal:3.13.4.708'
    runtimeOnly 'io.github.maxrev-dev:gdal-natives:3.13.4.708:linux-x86_64'
    // runtimeOnly 'io.github.maxrev-dev:gdal-natives:3.13.4.708:linux-aarch64'
}
```

**Maven**

```xml
<dependencies>
  <dependency>
    <groupId>io.github.maxrev-dev</groupId>
    <artifactId>gdal</artifactId>
    <version>3.13.4.708</version>
  </dependency>
  <dependency>
    <groupId>io.github.maxrev-dev</groupId>
    <artifactId>gdal-natives</artifactId>
    <version>3.13.4.708</version>
    <classifier>linux-x86_64</classifier>
    <scope>runtime</scope>
  </dependency>
  <!--
  <dependency>
    <groupId>io.github.maxrev-dev</groupId>
    <artifactId>gdal-natives</artifactId>
    <version>3.13.4.708</version>
    <classifier>linux-aarch64</classifier>
    <scope>runtime</scope>
  </dependency>
  -->
</dependencies>
```

When resolving runtime dependencies, Maven and Gradle download only the
native classifiers you declare. At startup, the loader selects the classifier
that matches the running JVM's OS and architecture. If that classifier is
missing from the runtime classpath, `Gdal.configureAll()` reports which one
to add.

### Supported platforms

| Classifier | OS | JVM architecture | Approx. JAR size |
| --- | --- | --- | --- |
| `linux-x86_64` | Linux, glibc 2.35+ | x86-64 | 60 MB |
| `linux-aarch64` | Linux, glibc 2.35+ | ARM64 | 56 MB |
| `osx-x86_64` | macOS 15+ | x86-64 (Intel) | 51 MB |
| `osx-aarch64` | macOS 15+ | ARM64 (Apple silicon) | 46 MB |
| `windows-x86_64` | Windows | x86-64 | 48 MB |

Linux bundles require glibc. Ubuntu 22.04 and Debian 12 meet the requirement.
Alpine and other musl-based distributions are unsupported. For both macOS
classifiers in `3.13.4.708`, the bundled GDAL and PROJ libraries target
macOS 11.0, and the Java JNI library requires macOS 15.0 or later.

Driver availability depends on the platform. See the
[gdal.netcore driver lists for this bundle](https://github.com/MaxRev-Dev/gdal.netcore/blob/native-v3.13.4.708/tests/gdal-formats/supported_drivers.md).

### All platforms

For all five platforms, replace the dependencies above with
`io.github.maxrev-dev:gdal-all:3.13.4.708`. Its Maven POM pulls in the
Java bindings and all five native JARs, about 260 MB of downloads.

In either Gradle DSL, use `implementation("io.github.maxrev-dev:gdal-all:3.13.4.708")`.
In Maven, use the same `groupId` and `version` as above and set the
`artifactId` to `gdal-all` in a single dependency.

### Package equivalents for gdal.netcore users

| gdal.netcore NuGet package | Java artifact under `io.github.maxrev-dev` |
| --- | --- |
| `MaxRev.Gdal.Core` | `gdal` |
| Per-RID runtime packages, such as `MaxRev.Gdal.LinuxRuntime.Minimal.arm64` | `gdal-natives` with the matching classifier, such as `linux-aarch64` |
| `MaxRev.Gdal.Universal` | `gdal-all` |

## Quick start

Call `Gdal.configureAll()` during application startup. It loads the native
libraries, configures the data paths, and registers the available GDAL and OGR
drivers. Then use the upstream `org.gdal.*` classes.

### Inspect a raster

Save as `RasterInfo.java` and pass a raster file path as the first argument.

```java
import io.github.maxrevdev.gdal.Gdal;
import org.gdal.gdal.Dataset;
import org.gdal.gdal.gdal;

public class RasterInfo {
    public static void main(String[] args) {
        Gdal.configureAll();
        Dataset raster = gdal.Open(args[0]);
        if (raster == null) {
            throw new IllegalArgumentException("Cannot open raster: " + args[0]);
        }
        try {
            System.out.printf("Size %d x %d pixels, band count %d%n",
                raster.GetRasterXSize(), raster.GetRasterYSize(), raster.GetRasterCount());
        } finally {
            raster.delete();
        }
    }
}
```

### Transform coordinates

Save as `Reproject.java`. This converts a WGS 84 longitude and latitude to
Web Mercator coordinates in metres. The axis mapping sets the input order to
longitude, then latitude.

```java
import io.github.maxrevdev.gdal.Gdal;
import org.gdal.osr.CoordinateTransformation;
import org.gdal.osr.SpatialReference;
import org.gdal.osr.osrConstants;

public class Reproject {
    public static void main(String[] args) {
        Gdal.configureAll();
        SpatialReference source = new SpatialReference();
        SpatialReference target = new SpatialReference();
        try {
            if (source.ImportFromEPSG(4326) != 0 || target.ImportFromEPSG(3857) != 0) {
                throw new IllegalStateException("Cannot load coordinate reference systems");
            }
            source.SetAxisMappingStrategy(osrConstants.OAMS_TRADITIONAL_GIS_ORDER);

            CoordinateTransformation transform =
                CoordinateTransformation.CreateCoordinateTransformation(source, target);
            if (transform == null) {
                throw new IllegalStateException("Cannot create coordinate transformation");
            }
            try {
                double[] point = transform.TransformPoint(-0.1276, 51.5072);
                System.out.printf("x = %.2f m, y = %.2f m%n", point[0], point[1]);
            } finally {
                transform.delete();
            }
        } finally {
            target.delete();
            source.delete();
        }
    }
}
```

## How native loading works

The loader reads the bundle version from `gdal` and looks up resources for the
JVM's platform using `os.name` and `os.arch`. It checks the SHA-256 digest of
each indexed file before reusing a cached bundle. If a file is missing or
its checksum differs, the loader extracts into a temporary sibling
directory, verifies the files, and moves the verified directory into place.
A file lock per version and classifier coordinates extraction across
processes that share a cache.

`Gdal.configureAll()` is synchronized. After a successful call, later calls
return immediately. The bindings' JNI initializer can also load the native
libraries and set the data paths. Call `Gdal.configureAll()` to register the
drivers and get loader errors directly.

| JVM system property | How the loader uses it |
| --- | --- |
| `os.name`, `os.arch` | Select a classifier. On Windows, `os.name` also enables the DLL loading step. |
| `user.home` | Preferred cache at `<user.home>/.cache/gdal-java/<version>/<classifier>`. |
| `java.io.tmpdir`, `user.name` | If the home cache base is unavailable or unwritable, uses `<java.io.tmpdir>/gdal-java-<user>/<version>/<classifier>`. The loader sanitizes `user.name` for the directory name, checks the temporary cache's owner, and requires permissions `0700` on POSIX filesystems. |
| `gdal.native.path` | An existing native runtime directory. For example, `-Dgdal.native.path=/opt/gdal-java` loads from that directory and skips classpath selection, extraction, and checksum verification. |

For `gdal.native.path`, use a directory with the matching Java JNI library
and its dependencies under `lib/`, including `gdalbootstrap.dll` on Windows.
Keep `share/gdal/` and `share/proj/` next to `lib/`. You can use the
corresponding classifier's extracted contents as that directory.

The loader reads no environment variables. It sets GDAL's `GDAL_DATA` and
`PROJ_DATA` configuration options to the selected directory's `share/gdal`
and `share/proj` paths and sets the OSR PROJ search path to `share/proj`.
You can leave the `GDAL_DATA`, `PROJ_DATA`, and legacy `PROJ_LIB`
environment variables unset.

## Versioning

The Maven artifact version is `GDAL_VERSION.N`, the version of the
gdal.netcore native bundle. Version `3.13.4.708` includes GDAL 3.13.4 and
PROJ 9.9.0, and `708` is the bundle build number. The matching archives are
published under the `native-v<version>` tag, for example
[`native-v3.13.4.708`](https://github.com/MaxRev-Dev/gdal.netcore/releases/tag/native-v3.13.4.708).

## Troubleshooting

| Error or symptom | What to check |
| --- | --- |
| `Unsupported GDAL platform` | Check the OS and architecture reported by the running JVM against the table above. |
| `Missing classpath resource ...; add the matching gdal-natives classifier` | Add the classifier named in the error to the runtime classpath and use the same version as `gdal`. An Intel JVM running under Rosetta selects `osx-x86_64`. |
| `Cannot load GDAL JNI from ...` | Read the cause for the OS loader error. On Linux, use a base image or OS with glibc 2.35 or newer. On macOS, check the minimum version above. With `gdal.native.path`, check the JNI library and its dependencies in `lib/`. |
| `Unable to prepare GDAL natives` with a permissions error | Make the home cache writable, including any existing version directory and lock file. If the loader falls back to `java.io.tmpdir`, the Java user must be able to create files there and own the `gdal-java-<user>` directory. On POSIX filesystems that directory must have mode `0700`. |
| Works in the IDE, fails in a shaded or fat JAR | Keep the `META-INF/gdal-java/` resources at their original classpath locations, including `version.properties` from `gdal` and the full version and classifier directory from each native JAR. Preserve the files for checksum verification and keep the original `org.gdal.*` and `io.github.maxrevdev.gdal` package names for JNI symbol lookup. |

## Maintainers

- [Build from source](docs/building.md)
- [Release to Maven Central](docs/releasing.md)
