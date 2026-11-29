plugins { java }
val bundleVersion = providers.gradleProperty("bundleVersion").get()
repositories {
    maven { url = uri("../build/repo"); metadataSources { mavenPom(); artifact() } }
    mavenCentral()
}
sourceSets.test { java.srcDir("../gdal/src/test/java") }
dependencies {
    testImplementation("io.github.maxrev-dev:gdal-all:$bundleVersion")
    testImplementation("org.junit.jupiter:junit-jupiter:5.11.4")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}
tasks.withType<JavaCompile>().configureEach { options.release = 11 }
tasks.test {
    useJUnitPlatform()
    systemProperty("bundle.version", bundleVersion.removeSuffix("-SNAPSHOT"))
    systemProperty("test.classpath", sourceSets.test.get().runtimeClasspath.asPath)
}
