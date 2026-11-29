plugins { base }

allprojects {
    group = "io.github.maxrev-dev"
    version = providers.gradleProperty("bundleVersion").orElse("0.0.0-SNAPSHOT").get()
    repositories { mavenCentral() }
}
