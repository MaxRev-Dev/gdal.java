package io.github.maxrevdev.gdal;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.gdal.gdal.Dataset;
import org.gdal.gdal.gdal;
import org.gdal.ogr.DataSource;
import org.gdal.ogr.Feature;
import org.gdal.ogr.FieldDefn;
import org.gdal.ogr.Layer;
import org.gdal.ogr.ogr;
import org.gdal.osr.CoordinateTransformation;
import org.gdal.osr.SpatialReference;
import org.gdal.osr.osrConstants;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class SmokeTest {
    @BeforeAll static void configure() { Gdal.configureAll(); }

    @Test void versionAndDriversMatchBundle() throws Exception {
        String root = "META-INF/gdal-java/" + System.getProperty("bundle.version") + "/"
            + GdalNatives.classifier(System.getProperty("os.name"), System.getProperty("os.arch"));
        try (InputStream input = getClass().getClassLoader().getResourceAsStream(root + "/manifest.json")) {
            assertNotNull(input);
            String manifest = new String(input.readAllBytes(), StandardCharsets.UTF_8);
            java.util.regex.Matcher matcher = java.util.regex.Pattern.compile("\"gdalVersion\"\\s*:\\s*\"([^\"]+)\"").matcher(manifest);
            assertTrue(matcher.find());
            assertEquals(matcher.group(1), gdal.VersionInfo("RELEASE_NAME"));
        }
        assertTrue(gdal.GetDriverCount() > 100);
        for (String name : new String[] {"GTiff", "GPKG", "AVIF"}) assertNotNull(gdal.GetDriverByName(name), name);
    }

    @Test void transformsCoordinatesUsingBundledProjData() {
        SpatialReference source = new SpatialReference();
        SpatialReference target = new SpatialReference();
        assertEquals(0, source.ImportFromEPSG(4326));
        assertEquals(0, target.ImportFromEPSG(3857));
        source.SetAxisMappingStrategy(osrConstants.OAMS_TRADITIONAL_GIS_ORDER);
        double[] point = CoordinateTransformation.CreateCoordinateTransformation(source, target).TransformPoint(1, 1);
        assertEquals(111319.49, point[0], 1);
        assertEquals(111325.14, point[1], 1);
    }

    @Test void writesAndReadsVirtualTiff() {
        String path = "/vsimem/gdal-java-test.tif";
        Dataset dataset = gdal.GetDriverByName("GTiff").Create(path, 2, 2, 1);
        assertNotNull(dataset);
        assertEquals(0, dataset.GetRasterBand(1).WriteRaster(0, 0, 2, 2, new byte[] {1, 2, 3, 4}));
        dataset.delete();
        dataset = gdal.Open(path);
        assertNotNull(dataset);
        byte[] pixels = new byte[4];
        assertEquals(0, dataset.GetRasterBand(1).ReadRaster(0, 0, 2, 2, pixels));
        assertArrayEquals(new byte[] {1, 2, 3, 4}, pixels);
        dataset.delete();
        gdal.Unlink(path);
    }

    @Test void writesAndReadsGeoPackage() throws Exception {
        java.nio.file.Path path = java.nio.file.Files.createTempDirectory("gdal-java-gpkg").resolve("test.gpkg");
        DataSource ds = ogr.GetDriverByName("GPKG").CreateDataSource(path.toString());
        assertNotNull(ds);
        Layer layer = ds.CreateLayer("items");
        assertEquals(0, layer.CreateField(new FieldDefn("name", ogr.OFTString)));
        Feature feature = new Feature(layer.GetLayerDefn());
        feature.SetField("name", "example");
        assertEquals(0, layer.CreateFeature(feature));
        feature.delete();
        ds.delete();
        ds = ogr.Open(path.toString());
        assertNotNull(ds);
        layer = ds.GetLayerByName("items");
        assertEquals(1, layer.GetFeatureCount());
        assertEquals("example", layer.GetNextFeature().GetFieldAsString("name"));
        ds.delete();
        java.nio.file.Files.delete(path);
        java.nio.file.Files.delete(path.getParent());
    }
}
