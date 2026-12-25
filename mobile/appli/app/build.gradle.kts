plugins {
    id("com.android.application")
}

// Clé de signature hors dépôt (~/.config/eve-mobile/eve.jks) ; mot de passe passé par EVE_SIGNATURE_MDP (outils/construire.sh).
val cle = file(System.getProperty("user.home") + "/.config/eve-mobile/eve.jks")
val mdp: String? = System.getenv("EVE_SIGNATURE_MDP")

android {
    namespace = "fr.eve.mobile"
    compileSdk = 36
    defaultConfig {
        applicationId = "fr.eve.mobile"
        minSdk = 31
        targetSdk = 36
        versionCode = 2
        versionName = "1.0.0"
    }
    signingConfigs {
        if (cle.exists() && mdp != null) create("eve") {
            storeFile = cle
            storePassword = mdp
            keyAlias = "eve"
            keyPassword = mdp
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfigs.findByName("eve")?.let { signingConfig = it }
        }
    }
}
