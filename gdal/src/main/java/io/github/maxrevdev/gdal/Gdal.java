package io.github.maxrevdev.gdal;

import org.gdal.gdal.gdal;
import org.gdal.ogr.ogr;

/** Configures the bundled GDAL and PROJ data and registers all drivers. */
public final class Gdal {
    private static boolean configured;
    private Gdal() { }

    public static synchronized void configureAll() {
        if (configured) return;
        GdalNatives.load();
        gdal.AllRegister();
        ogr.RegisterAll();
        configured = true;
    }
}
