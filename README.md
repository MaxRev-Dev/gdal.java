# GDAL for Java with bundled natives

This project packages the upstream `org.gdal.*` Java bindings and native GDAL
libraries for Java applications. It consumes native bundles produced by the
sibling [gdal.netcore](https://github.com/MaxRev-Dev/gdal.netcore) project; it
does not build GDAL and does not require an installed GDAL at runtime.

**Status:** bootstrap in progress. The coordinates below are usable with the
local Maven repository produced by the build and with Maven Central after the
first release is published.

## Install

Use Java 11 or later. Replace the version with a published bundle version.

Gradle:

```kotlin
dependencies {
    implementation("io.github.maxrev-dev:gdal-all:3.13.3.653")
}
```

Maven:

```xml
<dependency>
  <groupId>io.github.maxrev-dev</groupId>
  <artifactId>gdal-all</artifactId>
  <version>3.13.3.653</version>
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
`3.13.3.653`; `-SNAPSHOT` may be appended for non-release builds. GDAL source
and headers must match the version recorded in the bundle manifest.

## Build locally

Prerequisites: Java 11+, Python 3.9+, CMake, a C/C++ toolchain, and exactly
SWIG 4.4.1. The Gradle wrapper downloads Gradle 8.14.3 and verifies its checksum.
On Unix, `SWIG_INSTALL_PREFIX=/your/prefix ci/install-swig-unix.sh` builds the
pinned SWIG release; put `/your/prefix/bin` on `PATH`.
`shared/gdal-source.lock` pins the upstream GDAL source archive checksum;
updating GDAL requires adding the new version and verified checksum there.

First acquire the platform bundle from a local directory or archive, or from a
public gdal.netcore release:

```sh
python3 scripts/bundle.py --local /path/to/bundle-or-tar.gz --rid osx-arm64 --output build/bundle
python3 scripts/bundle.py --release 3.13.3.653 --rid osx-arm64 --output build/bundle
```

Use the RID for your machine (`linux-x64`, `linux-arm64`, `osx-x64`,
`osx-arm64`, or `win-x64`). The release form downloads the asset over HTTPS
without authentication.

Generate bindings from the GDAL tag in the manifest, build JNI against the
bundle, stage the resources, and test (example for macOS ARM64):

```sh
python3 scripts/build.py --bundle build/bundle --build build/native
python3 scripts/package.py --bundle build/bundle --jni build/native/cmake/libgdalalljni.dylib --output build/native/resources
./gradlew :gdal:test :gdal-natives:nativeJar -PbundleVersion=3.13.3.653 -Pclassifier=osx-aarch64
```

On Linux the JNI filename is `libgdalalljni.so`; on Windows it is
`gdalalljni.dll`, typically under `build/native/cmake/Release`. Build each
classifier on its native platform. On Windows also pass
`--bootstrap build/native/cmake/Release/gdalbootstrap.dll` to `package.py`.
`scripts/ci-fetch.py` and `scripts/ci-build.py` automate these steps with
`BUNDLE_RID` set and `BUNDLE_VERSION` set to the value in
`gdal-native.version`. The build publishes to the local `build/repo` Maven
repository. All five classifier jars must be assembled there before testing
`gdal-all` as a consumer.

CI reads the bundle version from `gdal-native.version` and downloads the five
assets from the matching public `native-v<version>` release without a token.
Each archive is checked against `gdal-native.sha256` before extraction. To
update, change the one-line version file, run `python3 scripts/update_bundle_lock.py`
to import the release's `SHA256SUMS`, and review and commit both files. Until
the matching assets and reviewed pins exist, native build jobs cannot complete.

## Publishing to Maven Central

The manual **Publish to Maven Central** workflow runs only on `main` and accepts
a successful main-branch `Build and test` workflow run ID for the exact
checked-out commit. It downloads that
run's Maven repository, repeats the published-artifact consumer test on all
five platforms, then validates and signs the artifacts in the `release`
environment. Its `dry_run` input defaults to true: this creates and validates
the signed Central Portal bundle without uploading. With `dry_run` disabled,
the default `USER_MANAGED` mode uploads to the Central Portal API and stops
when the deployment is validated, printing its deployment ID. To publish that
deployment, rerun the workflow on `main` with the `deployment_id` input set and
`dry_run` disabled; that path skips the build and upload. Alternatively, choose
`AUTOMATIC` for an upload that publishes after validation.

Configure `SIGNING_KEY` and `SIGNING_PASSWORD` for the `release` environment,
and make the signing public key available to Maven Central. The upload step
uses `MAVEN_CENTRAL_USERNAME` and `MAVEN_CENTRAL_PASSWORD` user-token secrets;
dry runs need only the signing secrets. The signing key is supplied to Gradle
in memory, and signature verification uses a temporary memory-backed keyring.
Use a successful push or manually dispatched CI run, not a pull-request merge
ref; both the run and release workflow must use the same commit.

CI currently builds Linux JNI on Ubuntu 22.04 for the glibc 2.35 floor. Before
the April 2027 retirement of the 22.04 runner image, move those builds into an
Ubuntu 22.04 container on supported 24.04 runners while retaining that floor.
