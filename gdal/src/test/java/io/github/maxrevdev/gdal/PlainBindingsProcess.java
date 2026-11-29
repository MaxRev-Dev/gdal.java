package io.github.maxrevdev.gdal;

import org.gdal.gdal.gdal;
import org.gdal.osr.SpatialReference;

/** Exercise the upstream entry point without using the convenience facade. */
public final class PlainBindingsProcess {
    public static void main(String[] args) {
        if (args.length > 0 && args[0].equals("unavailable")) {
            if (org.gdal.gdal.gdalJNI.isAvailable()) throw new AssertionError("Expected unavailable native library");
            return;
        }
        String data = gdal.GetConfigOption("GDAL_DATA");
        if (data == null || !data.endsWith("share" + java.io.File.separator + "gdal"))
            throw new AssertionError("Bundled GDAL_DATA was not configured: " + data);
        SpatialReference reference = new SpatialReference();
        if (reference.ImportFromEPSG(4326) != 0) throw new AssertionError("Bundled PROJ data unavailable");
    }
}
