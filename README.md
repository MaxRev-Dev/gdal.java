# GDAL for Java with bundled natives

This project packages the upstream `org.gdal.*` Java bindings and native GDAL
libraries for Java applications. It consumes native bundles produced by the
sibling [gdal.netcore](https://github.com/MaxRev-Dev/gdal.netcore) project; it
does not build GDAL and does not require an installed GDAL at runtime.

**Status:** bootstrap in progress. Maven Central publication is not enabled yet;
the coordinates below describe the planned artifacts and are also usable with
the local Maven repository produced by the build.

## Install

Use Java 11 or later. Replace the version with a published bundle version.

Gradle:

```kotlin
dependencies {
    implementation("io.github.maxrev-dev:gdal-all:3.13.3.637")
}
```

Maven:

```xml
<dependency>
  <groupId>io.github.maxrev-dev</groupId>
  <artifactId>gdal-all</artifactId>
  <version>3.13.3.637</version>
</dependency>
```

`gdal-all` brings in all five native classifiers. To reduce downloads, depend
on `gdal` and the `gdal-natives` classifier for your target platform instead.

```java
import io.github.maxrevdev.gdal.Gdal;
import org.gdal.gdal.gdal;

Gdal.configureAll();
System.out.println(gdal.VersionInfo("RELEASE_NAME"));
```

Call `Gdal.configureAll()` before using GDAL. It loads native libraries once,
configures the bundled GDAL and PROJ data, and registers drivers. The native
files are verified and extracted to `~/.cache/gdal-java/<version>/<classifier>`
(or the Java temporary directory if the home cache cannot be created). To use
an existing directory containing `lib/` and `share/` instead, set
`-Dgdal.native.path=/absolute/path/to/directory`.
The upstream `org.gdal.*` entry points also load the natives and configure the
data paths automatically; call `Gdal.configureAll()` to register all drivers.

## Platforms and versions

| OS | Architecture | Classifier |
| --- | --- | --- |
| Linux (glibc 2.35+) | x86-64 | `linux-x86_64` |
| Linux (glibc 2.35+) | ARM64 | `linux-aarch64` |
| macOS | x86-64 | `osx-x86_64` |
| macOS | ARM64 | `osx-aarch64` |
| Windows | x86-64 | `windows-x86_64` |

Linux musl distributions, including Alpine, are not supported. The artifact
version is the native bundle version, `GDAL_VERSION.N`, for example
`3.13.3.637`; `-SNAPSHOT` may be appended for non-release builds. GDAL source
and headers must match the version recorded in the bundle manifest.

## Build locally

Prerequisites: Java 11+, Python 3.9+, CMake, a C/C++ toolchain, and exactly
SWIG 4.4.1. The Gradle wrapper downloads Gradle 8.14.3 and verifies its checksum.
To fetch an artifact from GitHub, install and authenticate the GitHub CLI.
On Unix, `SWIG_INSTALL_PREFIX=/your/prefix ci/install-swig-unix.sh` builds the
pinned SWIG release; put `/your/prefix/bin` on `PATH`.
`shared/gdal-source.lock` pins the upstream GDAL source archive checksum;
updating GDAL requires adding the new version and verified checksum there.

First acquire the platform bundle. Choose exactly one of these source forms:

```sh
python3 scripts/bundle.py --local /path/to/bundle-or-tar.gz --rid osx-arm64 --output build/bundle
python3 scripts/bundle.py --release 3.13.3.637 --rid osx-arm64 --output build/bundle
python3 scripts/bundle.py --run 123456789 --rid osx-arm64 --output build/bundle
```

Use the RID for your machine (`linux-x64`, `linux-arm64`, `osx-x64`,
`osx-arm64`, or `win-x64`). The run form downloads the corresponding
`native-bundle-<rid>` workflow artifact from gdal.netcore; cross-repository
artifact access may require a token with Actions read access.

Generate bindings from the GDAL tag in the manifest, build JNI against the
bundle, stage the resources, and test (example for macOS ARM64):

```sh
python3 scripts/build.py --bundle build/bundle --build build/native
python3 scripts/package.py --bundle build/bundle --jni build/native/cmake/libgdalalljni.dylib --output build/native/resources
./gradlew :gdal:test :gdal-natives:nativeJar -PbundleVersion=3.13.3.637 -Pclassifier=osx-aarch64
```

On Linux the JNI filename is `libgdalalljni.so`; on Windows it is
`gdalalljni.dll`, typically under `build/native/cmake/Release`. Build each
classifier on its native platform. On Windows also pass
`--bootstrap build/native/cmake/Release/gdalbootstrap.dll` to `package.py`.
`scripts/ci-fetch.py` and `scripts/ci-build.py` automate these steps when
`BUNDLE_RID` and `BUNDLE_VERSION` are set, with optional `BUNDLE_RUN_ID`. The
build publishes to the local `build/repo` Maven repository. All five
classifier jars must be assembled there before testing `gdal-all` as a consumer.

CI uses the repository variables `NATIVE_BUNDLE_VERSION` and optionally
`NATIVE_BUNDLE_RUN_ID`, or manual workflow inputs. Until compatible bundle
assets exist, native build jobs cannot complete. CI can use an optional
`GDAL_BUNDLE_TOKEN` with cross-repository Actions read access for workflow
artifacts; it is never exposed to pull requests from forks. `release.yml` is a disabled,
manual-only Central Portal skeleton; uploading artifacts is not implemented.
The Gradle signing configuration is opt-in with `-PsignArtifacts=true` and
reads `SIGNING_KEY` and `SIGNING_PASSWORD` from the environment.

CI currently builds Linux JNI on Ubuntu 22.04 for the glibc 2.35 floor. Before
the April 2027 retirement of the 22.04 runner image, move those builds into an
Ubuntu 22.04 container on supported 24.04 runners while retaining that floor.
