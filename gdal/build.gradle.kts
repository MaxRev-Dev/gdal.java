plugins { `java-library`; `maven-publish` }
tasks.withType<GenerateModuleMetadata>().configureEach { enabled = false }

java {
    sourceCompatibility = JavaVersion.VERSION_11
    targetCompatibility = JavaVersion.VERSION_11
    withSourcesJar()
    withJavadocJar()
}

val generatedDir = rootProject.layout.buildDirectory.dir("native/generated")
sourceSets.main { java.srcDir(generatedDir) }
val versionResources = layout.buildDirectory.dir("generated/version")
val generateVersion by tasks.registering {
    outputs.dir(versionResources)
    inputs.property("bundleVersion", project.version.toString())
    doLast {
        val file = versionResources.get().file("META-INF/gdal-java/version.properties").asFile
        file.parentFile.mkdirs()
        file.writeText("version=${project.version.toString().removeSuffix("-SNAPSHOT")}\n")
    }
}
sourceSets.main { resources.srcDir(versionResources) }
tasks.processResources { dependsOn(generateVersion) }
tasks.named("sourcesJar") { dependsOn(generateVersion) }
tasks.withType<JavaCompile>().configureEach { options.release = 11 }
tasks.withType<Javadoc>().configureEach {
    (options as StandardJavadocDocletOptions).addStringOption("Xdoclint:none", "-quiet")
    (options as StandardJavadocDocletOptions).addBooleanOption("notimestamp", true)
}
dependencies {
    testImplementation("org.junit.jupiter:junit-jupiter:5.11.4")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
    testRuntimeOnly(files(rootProject.layout.buildDirectory.dir("native/resources")))
}
tasks.test {
    useJUnitPlatform()
    systemProperty("test.classpath", sourceSets.test.get().runtimeClasspath.asPath)
    systemProperty("bundle.version", project.version.toString().removeSuffix("-SNAPSHOT"))
}
publishing {
    publications { create<MavenPublication>("maven") { from(components["java"]); artifactId = "gdal" } }
    repositories { maven { url = uri(rootProject.layout.buildDirectory.dir("repo")) } }
}
