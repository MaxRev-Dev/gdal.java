plugins { `java-library`; `maven-publish` }

java { withSourcesJar(); withJavadocJar() }
val classifierName = providers.gradleProperty("classifier").orElse("unknown")
val allNativeJars = providers.gradleProperty("nativeJarDir")
val classifiers = listOf("linux-x86_64", "linux-aarch64", "osx-x86_64", "osx-aarch64", "windows-x86_64")
val nativeJar by tasks.registering(Jar::class) {
    archiveClassifier = classifierName
    from(rootProject.layout.buildDirectory.dir("native/resources"))
}
publishing {
    publications {
        create<MavenPublication>("maven") {
            artifactId = "gdal-natives"
            artifact(tasks.jar)
            artifact(tasks.named("sourcesJar"))
            artifact(tasks.named("javadocJar"))
            if (allNativeJars.isPresent) {
                classifiers.forEach { name ->
                    val jar = rootProject.file("${allNativeJars.get()}/gdal-natives-${project.version}-$name.jar")
                    artifact(jar) { classifier = name; extension = "jar" }
                }
            } else artifact(nativeJar)
        }
    }
    repositories { maven { url = uri(rootProject.layout.buildDirectory.dir("repo")) } }
}
