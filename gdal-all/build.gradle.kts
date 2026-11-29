plugins { `java-library`; `maven-publish` }
java { withSourcesJar(); withJavadocJar() }
tasks.withType<GenerateModuleMetadata>().configureEach { enabled = false }

val classifiers = listOf("linux-x86_64", "linux-aarch64", "osx-x86_64", "osx-aarch64", "windows-x86_64")
dependencies { api(project(":gdal")) }
publishing {
    publications {
        create<MavenPublication>("maven") {
            from(components["java"])
            artifactId = "gdal-all"
            pom.withXml {
                val deps = asNode().get("dependencies") as groovy.util.NodeList
                val node = if (deps.isEmpty()) asNode().appendNode("dependencies") else deps[0] as groovy.util.Node
                classifiers.forEach { classifier ->
                    val dependency = node.appendNode("dependency")
                    dependency.appendNode("groupId", project.group.toString())
                    dependency.appendNode("artifactId", "gdal-natives")
                    dependency.appendNode("version", project.version.toString())
                    dependency.appendNode("classifier", classifier)
                    dependency.appendNode("scope", "runtime")
                }
            }
        }
    }
    repositories { maven { url = uri(rootProject.layout.buildDirectory.dir("repo")) } }
}
