// 手势识别和操作逻辑，纯 Kotlin，不依赖安卓，在电脑上就能测试
plugins {
    kotlin("jvm")
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}

tasks.test {
    // 和电脑版逐帧核对用的数据：android/tools/make_fixtures.py 生成
    systemProperty("fixtures", providers.gradleProperty("fixtures").getOrElse(layout.buildDirectory.file("fixtures.txt").get().asFile.path))
    maxHeapSize = "2g"
    testLogging {
        showStandardStreams = true
        events("failed")
        exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
    }
}
