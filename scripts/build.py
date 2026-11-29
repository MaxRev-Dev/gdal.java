#!/usr/bin/env python3
"""Generate upstream Java bindings and compile their JNI library against a bundle."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

from bundle import validate_bundle


def run(*command, **kwargs):
    print("+", " ".join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), check=True, **kwargs)


def cmake_paths(bundle, generated, library):
    return ["-DGDAL_BUNDLE:PATH=" + bundle.as_posix(),
            "-DGDAL_GENERATED:PATH=" + generated.as_posix(),
            "-DGDAL_LIBRARY:FILEPATH=" + library.as_posix()]


def locked_source_digest(version, lock_file):
    lock = dict(line.split() for line in Path(lock_file).read_text().splitlines() if line.strip())
    if version not in lock:
        raise ValueError("GDAL source version is not pinned in shared/gdal-source.lock: " + version)
    return lock[version]


def verify_source_archive(archive, version, lock_file):
    expected = locked_source_digest(version, lock_file)
    actual = hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("GDAL source archive checksum mismatch")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--swig", default="swig")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    build = args.build.resolve()
    manifest = json.loads((bundle / "manifest.json").read_text())
    validate_bundle(bundle, manifest["rid"])
    version = manifest["gdalVersion"]
    import re
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("invalid GDAL version")
    swig_version = subprocess.check_output([args.swig, "-version"], text=True)
    if not re.search(r"\bSWIG Version 4\.4\.1\b", swig_version):
        raise ValueError("SWIG 4.4.1 is required; got " + swig_version.strip())
    build.mkdir(parents=True, exist_ok=True)
    archive = build / ("gdal-" + version + ".tar.gz")
    lock_file = Path(__file__).resolve().parent.parent / "shared/gdal-source.lock"
    source_digest = locked_source_digest(version, lock_file)
    source = build / ("gdal-" + version + "-" + source_digest)
    if not archive.exists():
        urllib.request.urlretrieve("https://codeload.github.com/OSGeo/gdal/tar.gz/refs/tags/v" + version, archive)
    verify_source_archive(archive, version, lock_file)
    if not source.is_dir():
        with tempfile.TemporaryDirectory(dir=build) as temporary:
            with tarfile.open(archive) as tar:
                for member in tar.getmembers():
                    path = Path(member.name)
                    if (path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir())
                            or not path.parts or path.parts[0] != "gdal-" + version):
                        raise ValueError("unsafe GDAL source archive")
                tar.extractall(temporary)
            os.replace(Path(temporary) / ("gdal-" + version), source)
    generated = build / "generated"
    if generated.exists():
        shutil.rmtree(generated)
    for name in ("gdalconst", "gdal", "ogr", "osr", "gnm"):
        output = generated / "org/gdal" / name
        output.mkdir(parents=True)
        extension = "c" if name == "gdalconst" else "cpp"
        run(args.swig, "-Wall", "-I" + str(source / "swig/include"),
            "-I" + str(source / "swig/include/java"), "-I" + str(source / "gdal"),
            *([] if name == "gdalconst" else ["-c++"]), "-java", "-outdir", output,
            "-package", "org.gdal." + name, "-o", output / (name + "_wrap." + extension),
            source / "swig/include" / (name + ".i"))
    # Upstream's static initializer uses java.library.path. Route it through our
    # extractor while preserving the public org.gdal API and isAvailable().
    jni = generated / "org/gdal/gdal/gdalJNI.java"
    content = jni.read_text()
    old = 'System.loadLibrary("gdalalljni");'
    if content.count(old) != 1:
        raise ValueError("upstream JNI loader changed; review generation")
    jni.write_text(content.replace(old, "io.github.maxrevdev.gdal.GdalNatives.load();"))
    cmake_build = build / "cmake"
    library = bundle / "lib" / manifest["linkNames"]["gdal"]
    run("cmake", "-S", Path(__file__).resolve().parent.parent / "native", "-B", cmake_build,
        *cmake_paths(bundle, generated, library), "-DCMAKE_BUILD_TYPE=Release")
    run("cmake", "--build", cmake_build, "--config", "Release", "--parallel")


if __name__ == "__main__":
    main()
