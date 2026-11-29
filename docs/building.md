# Build GDAL for Java from source

This build generates the upstream Java bindings and compiles JNI against a
prebuilt GDAL and PROJ SDK. See the
[gdal.netcore native bundle format](https://github.com/MaxRev-Dev/gdal.netcore/blob/native-v3.13.3.653/docs/native-bundles.md).

## Prerequisites

- JDK 11 or later, Python 3.9 or later, CMake 3.16 or later, and a C/C++ toolchain.
- SWIG 4.4.1 on `PATH`. The Unix installer uses `curl`, `make`, and the
  PCRE2 development files. Run
  `SWIG_INSTALL_PREFIX=/path/to/swig ci/install-swig-unix.sh` and add
  `/path/to/swig/bin` to `PATH`. On Windows, install the SWIG archive pinned
  in [`shared/swigwin.lock`](../shared/swigwin.lock). See the
  [CI workflow](../.github/workflows/ci.yml) for the download and checksum check.

The wrapper downloads Gradle 8.14.3 and verifies its checksum.

## Build and test one classifier

Build on the target platform. Set `BUNDLE_RID` to one of `linux-x64`,
`linux-arm64`, `osx-x64`, `osx-arm64`, or `win-x64`. Run from the repository
root. This example builds for macOS on Apple silicon.

```sh
export BUNDLE_RID=osx-arm64
export BUNDLE_VERSION="$(cat gdal-native.version)"
python3 scripts/ci-fetch.py
python3 scripts/ci-build.py
```

On Windows PowerShell, set `$env:BUNDLE_RID = 'win-x64'` and
`$env:BUNDLE_VERSION = (Get-Content gdal-native.version -Raw).Trim()`.
Run both scripts with `python`.

The fetch script downloads the matching public release archive, checks its
SHA-256 against `gdal-native.sha256`, verifies the bundle manifest and its
file checksums, and stages the SDK in `build/bundle`. To use an existing
bundle directory or archive, replace the fetch step with
`python3 scripts/bundle.py --local /path/to/bundle-or-tar.gz --rid "$BUNDLE_RID" --output build/bundle`.
Set `BUNDLE_VERSION` to the version in that bundle's manifest.

The build script verifies the version and RID, then generates bindings from
the upstream GDAL version in the bundle manifest. It builds JNI, packages
the native resources, runs the Java tests, and publishes to the local Maven
repository in `build/repo`. It also copies the classifier JAR to
`build/native-jar`.

For local snapshot builds, append `-SNAPSHOT` to `BUNDLE_VERSION` when
running the build script. The native resources still use the bundle version
without the suffix.

## Test the aggregate

Build each classifier on its target platform. Copy the five classifier JARs
into `build/native-jars` on the machine with the local Maven repository.
Use JARs built from the same source and with the same `BUNDLE_VERSION`.
Publish them together and test the application as a consumer of `gdal-all`.

```sh
./gradlew :gdal-natives:publish -PbundleVersion="$BUNDLE_VERSION" -PnativeJarDir=build/native-jars
./gradlew -p consumer test -PbundleVersion="$BUNDLE_VERSION"
```

On Windows, use `gradlew.bat` and substitute `$env:BUNDLE_VERSION`.
CI uses Ubuntu 22.04 for Linux JNI builds to keep the glibc 2.35 baseline.

## Update the native bundle

1. Set [`gdal-native.version`](../gdal-native.version) to the version of the
   public `native-v<version>` release in gdal.netcore.
2. Run `python3 scripts/update_bundle_lock.py` to import the release's
   `SHA256SUMS`. Review the changes to
   [`gdal-native.sha256`](../gdal-native.sha256).
3. If the upstream GDAL version changed, add the version and verified
   upstream source archive SHA-256 to
   [`shared/gdal-source.lock`](../shared/gdal-source.lock).
4. Commit the version and lock file changes together.
