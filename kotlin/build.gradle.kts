// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

plugins {
    kotlin("jvm") version "2.0.21"
    `java-library`
    id("com.vanniktech.maven.publish") version "0.34.0"
}

group = "com.gobbodatumlabs"
version = "3.1.0"

repositories {
    mavenCentral()
}

dependencies {
    testImplementation(kotlin("test"))
    testImplementation("org.json:json:20240303")
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

// The licence and the supplemental terms travel inside the jar.
tasks.jar {
    from("..") {
        include("LICENSE", "NOTICE", "EULA.md")
        into("META-INF")
    }
}

tasks.test {
    useJUnitPlatform()
}

// Maven Central: com.gobbodatumlabs:gobbo. The upload is signed and staged by
// .github/workflows/maven-publish.yml; see docs/RELEASING.md.
mavenPublishing {
    publishToMavenCentral()
    if (providers.gradleProperty("signingInMemoryKey").isPresent) {
        signAllPublications()
    }
    coordinates("com.gobbodatumlabs", "gobbo", version.toString())
    pom {
        name.set("Gobbo")
        description.set(
            "Gobbo 9D Voxel Datum and Gobbo STAMP: the Gobbo Voxel from latitude and longitude, " +
                "stamp_id, the STAMP sentence and E-STAMP scoring",
        )
        inceptionYear.set("2026")
        url.set("https://github.com/gobbo-datum-labs/gobbo")
        licenses {
            license {
                name.set("The Apache License, Version 2.0")
                url.set("https://www.apache.org/licenses/LICENSE-2.0.txt")
                distribution.set("repo")
            }
            license {
                name.set("Gobbo SDK Supplemental End User License Agreement")
                url.set("https://github.com/gobbo-datum-labs/gobbo/blob/main/EULA.md")
                distribution.set("repo")
            }
        }
        developers {
            developer {
                id.set("gobbo-datum-labs")
                name.set("Gobbo Datum Labs")
                url.set("https://gobbodatumlabs.com")
            }
        }
        scm {
            url.set("https://github.com/gobbo-datum-labs/gobbo")
            connection.set("scm:git:https://github.com/gobbo-datum-labs/gobbo.git")
            developerConnection.set("scm:git:ssh://git@github.com/gobbo-datum-labs/gobbo.git")
        }
    }
}
