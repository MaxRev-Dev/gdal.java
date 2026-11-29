plugins { `java-library`; `maven-publish` }

val classifierName = providers.gradleProperty("classifier").orElse("unknown")
sourceSets.main { resources.srcDir(rootProject.layout.buildDirectory.dir("native/resources")) }
tasks.jar { archiveClassifier = classifierName }
publishing {
    publications {
        create<MavenPublication>("maven") {
            artifactId = "gdal-natives"
            artifact(tasks.jar)
        }
    }
    repositories { maven { url = uri(rootProject.layout.buildDirectory.dir("repo")) } }
}
