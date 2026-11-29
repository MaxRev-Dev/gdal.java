import org.gradle.api.publish.PublishingExtension
import org.gradle.api.publish.maven.MavenPublication
import org.gradle.plugins.signing.SigningExtension
import org.gradle.plugins.signing.Sign

plugins { base; signing }

allprojects {
    group = "io.github.maxrev-dev"
    version = providers.gradleProperty("bundleVersion").orElse("0.0.0-SNAPSHOT").get()
    repositories { mavenCentral() }
}

if (providers.gradleProperty("signRepository").orNull == "true") {
    val key = System.getenv("SIGNING_KEY")?.takeIf { it.isNotBlank() } ?: error("SIGNING_KEY is required")
    val password = System.getenv("SIGNING_PASSWORD") ?: error("SIGNING_PASSWORD is required")
    signing { useInMemoryPgpKeys(key, password) }
    val releaseVersion = providers.gradleProperty("bundleVersion").get()
    val releaseFiles = fileTree(layout.buildDirectory.dir("repo/io/github/maxrev-dev")) {
        include("**/$releaseVersion/*.jar", "**/$releaseVersion/*.pom")
    }
    tasks.register<Sign>("signCentralRepository") {
        sign(*releaseFiles.files.toTypedArray())
    }
}

subprojects {
    apply(plugin = "signing")
    tasks.withType<AbstractArchiveTask>().configureEach {
        isPreserveFileTimestamps = false
        isReproducibleFileOrder = true
    }
    plugins.withId("maven-publish") {
        extensions.configure<PublishingExtension> {
            publications.withType<MavenPublication>().configureEach {
                pom {
                    name = "GDAL Java ${project.name}"
                    description = "Upstream GDAL Java bindings and bundled native libraries"
                    url = "https://github.com/MaxRev-Dev/gdal.java"
                    licenses { license { name = "MIT License"; url = "https://opensource.org/license/mit" } }
                    developers { developer { id = "MaxRev-Dev"; name = "MaxRev-Dev"; url = "https://github.com/MaxRev-Dev" } }
                    scm {
                        url = "https://github.com/MaxRev-Dev/gdal.java"
                        connection = "scm:git:https://github.com/MaxRev-Dev/gdal.java.git"
                        developerConnection = "scm:git:ssh://git@github.com/MaxRev-Dev/gdal.java.git"
                    }
                }
            }
        }
        if (providers.gradleProperty("signArtifacts").orNull == "true") {
            val publishing = extensions.getByType<PublishingExtension>()
            extensions.configure<SigningExtension> {
                useInMemoryPgpKeys(System.getenv("SIGNING_KEY"), System.getenv("SIGNING_PASSWORD"))
                sign(publishing.publications)
            }
        }
    }
}
