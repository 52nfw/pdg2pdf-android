plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

android {
    namespace = "com.pdg2pdf.android"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.pdg2pdf.android"
        minSdk = 24
        targetSdk = 36
        versionCode = 35
        versionName = "1.23.0"

        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}

// 构建前把桌面版引擎源码同步进 APK：避免改了 pdg2pdf/ 却没进包（v1.12 就栽在这上面）
val upstreamPython = rootProject.file("../pdg2pdf/pdg2pdf")
val syncPdg2pdfEngine = tasks.register<Sync>("syncPdg2pdfEngine") {
    onlyIf { upstreamPython.isDirectory }
    from(upstreamPython) { include("*.py"); include("*.txt") }
    into(layout.projectDirectory.dir("src/main/python/pdg2pdf"))
}
tasks.matching { it.name == "preBuild" }.configureEach { dependsOn(syncPdg2pdfEngine) }
tasks.matching { it.name == "mergeDebugPythonSources" || it.name == "mergeReleasePythonSources" }
    .configureEach { dependsOn(syncPdg2pdfEngine) }

chaquopy {
    defaultConfig {
        version = "3.12"
        pip {
            install("pillow")
            install("pypdf>=5")
        }
    }
}
