package io.github.maxrevdev.gdal;

import java.nio.file.Path;
import org.gdal.gdal.gdal;
import org.gdal.ogr.ogr;
import org.gdal.osr.osr;

/** Configures the bundled GDAL and PROJ data and registers all drivers. */
public final class Gdal {
    private static boolean configured;
    private Gdal() { }

    public static synchronized void configureAll() {
        if (configured) return;
        Path root = GdalNatives.root();
        gdal.SetConfigOption("GDAL_DATA", root.resolve("share/gdal").toString());
        gdal.SetConfigOption("PROJ_DATA", root.resolve("share/proj").toString());
        osr.SetPROJSearchPaths(new java.util.Vector<>(java.util.Collections.singletonList(root.resolve("share/proj").toString())));
        gdal.AllRegister();
        ogr.RegisterAll();
        configured = true;
    }
}
