import java.util.Properties

plugins {
    id("com.android.application")
}

// Clé de signature hors dépôt : ~/.config/eve-mobile/signature.properties (storeFile, storePassword, keyAlias, keyPassword).
val signature = Properties().apply {
    val f = file(System.getProperty("user.home") + "/.config/eve-mobile/signature.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "fr.eve.mobile"
    compileSdk = 36
    defaultConfig {
        applicationId = "fr.eve.mobile"
        minSdk = 31
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }
    signingConfigs {
        if (signature.isNotEmpty()) create("eve") {
            storeFile = file(signature.getProperty("storeFile"))
            storePassword = signature.getProperty("storePassword")
            keyAlias = signature.getProperty("keyAlias")
            keyPassword = signature.getProperty("keyPassword")
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            if (signature.isNotEmpty()) signingConfig = signingConfigs.getByName("eve")
        }
    }
}
