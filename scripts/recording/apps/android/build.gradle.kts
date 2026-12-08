import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application") version "8.7.3"
    kotlin("android") version "2.1.21"
    id("org.jetbrains.kotlin.plugin.compose") version "2.1.21"
}

android {
    namespace = "com.example.coffeeshop"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.example.coffeeshop"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildFeatures {
        compose = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

val localazeGenerator by configurations.creating

dependencies {
    implementation("com.localaze:localaze-android:0.4.0")
    localazeGenerator("com.localaze:localaze-generator:0.4.0")

    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
}

// LOCALAZE_KEY=… ./gradlew generateLocalaze writes Localaze.g.kt and the
// catalogs from the release pinned in gradle.properties.
tasks.register<JavaExec>("generateLocalaze") {
    classpath = localazeGenerator
    mainClass.set("dev.sharpy.localaze.generator.MainKt")
    // The key comes from LOCALAZE_KEY in the environment, which the task
    // inherits. Not an argument: those show in the process list.
    args(
        "--version", providers.gradleProperty("localaze.version").get(),
        "--base-url", "http://127.0.0.1:8793", // the demo server, on this machine
        "--package", "com.example.coffeeshop",
        "--out", "src/main/kotlin/Localaze.g.kt",
        "--assets", "src/main/assets/localaze",
    )
}
