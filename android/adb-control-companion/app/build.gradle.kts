import java.util.Properties

plugins {
    id("com.android.application")
}

val keystorePropertiesFile = rootProject.file("keystore.properties")
val keystoreProperties = Properties().apply {
    if (keystorePropertiesFile.isFile) {
        keystorePropertiesFile.inputStream().use { load(it) }
    }
}

fun signingProperty(name: String): String? =
    keystoreProperties.getProperty(name)?.takeIf(String::isNotBlank)

val releaseKeystore = signingProperty("storeFile")?.let(rootProject::file)
val releaseStorePassword = signingProperty("storePassword")
val releaseKeyAlias = signingProperty("keyAlias")
val releaseKeyPassword = signingProperty("keyPassword")
val hasReleaseSigning =
    releaseKeystore?.isFile == true &&
        listOf(releaseStorePassword, releaseKeyAlias, releaseKeyPassword).all {
            !it.isNullOrBlank()
        }

android {
    namespace = "dev.jaxson.adbcontrol.companion"
    compileSdk = 36

    defaultConfig {
        applicationId = "dev.jaxson.adbcontrol.companion"
        minSdk = 26
        targetSdk = 36
        versionCode = 4
        versionName = "0.2.2"
    }

    if (hasReleaseSigning) {
        signingConfigs {
            create("release") {
                storeFile = releaseKeystore
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {
        debug {
            isDebuggable = true
        }
        release {
            isDebuggable = false
            isMinifyEnabled = false
            if (hasReleaseSigning) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20260719")
}

tasks.configureEach {
    if (name == "packageRelease") {
        doFirst {
            check(hasReleaseSigning) {
                "Release signing requires storeFile, storePassword, keyAlias, and keyPassword " +
                    "in ${keystorePropertiesFile.path}, plus the referenced keystore file."
            }
        }
    }
}
