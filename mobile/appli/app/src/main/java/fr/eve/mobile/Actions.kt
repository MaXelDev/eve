package fr.eve.mobile

import android.app.Activity
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.BatteryManager
import android.provider.AlarmClock
import android.provider.ContactsContract
import android.provider.Settings
import android.telephony.SmsManager
import android.view.KeyEvent
import java.text.Normalizer

/** Commandes `tel …` reçues du pont. Rend une phrase courte pour Claude. Appelé sur le fil principal. */
class Actions(private val activite: Activity, private val nouvelleVitesse: (Float) -> Unit, private val choixVoix: (String) -> String) {
    private val audio = activite.getSystemService(AudioManager::class.java)

    fun executer(args: List<String>): String = try {
        val (action, reste) = args.firstOrNull() to args.drop(1)
        when (action) {
            "reveil" -> reveil(reste)
            "minuteur" -> minuteur(reste)
            "torche" -> torche(reste.firstOrNull() == "on")
            "volume" -> volume(reste.firstOrNull() ?: "")
            "silencieux" -> silencieux(reste.firstOrNull() == "on")
            "deranger" -> deranger(reste.firstOrNull() == "on")
            "musique" -> musique(reste.firstOrNull() ?: "")
            "ouvrir" -> ouvrir(reste.joinToString(" "))
            "itineraire" -> lancer(Intent(Intent.ACTION_VIEW, Uri.parse("google.navigation:q=" + Uri.encode(reste.joinToString(" ")))), "Navigation lancée.")
            "wifi" -> panneau(Settings.Panel.ACTION_WIFI, "Wi-Fi")
            "bluetooth" -> panneau(Settings.ACTION_BLUETOOTH_SETTINGS, "Bluetooth")
            "donnees" -> panneau(Settings.Panel.ACTION_INTERNET_CONNECTIVITY, "données mobiles")
            "avion" -> panneau(Settings.ACTION_AIRPLANE_MODE_SETTINGS, "mode avion")
            "etat" -> etat(reste.firstOrNull() ?: "")
            "vitesse" -> vitesse(reste.firstOrNull() ?: "")
            "voix" -> choixVoix(reste.firstOrNull() ?: "liste")
            "appeler" -> appeler(reste.firstOrNull() ?: "")
            "sms" -> sms(reste.firstOrNull() ?: "", reste.drop(1).joinToString(" "))
            else -> "Action inconnue. Actions : reveil, minuteur, torche, volume, silencieux, deranger, musique, ouvrir, itineraire, wifi, bluetooth, donnees, avion, etat, vitesse, voix, appeler, sms."
        }
    } catch (e: SecurityException) {
        "Permission manquante : ouvre Ève une fois et accepte les autorisations."
    } catch (e: Exception) {
        "Échec : ${e.message}"
    }

    private fun lancer(intent: Intent, reussite: String): String {
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        activite.startActivity(intent)
        return reussite
    }

    private fun reveil(r: List<String>): String {
        val heure = r.getOrNull(0)?.toIntOrNull() ?: return "Donne l'heure : tel reveil HEURE MINUTES \"nom\"."
        val minute = r.getOrNull(1)?.toIntOrNull() ?: 0
        if (heure !in 0..23 || minute !in 0..59) return "Heure invalide."
        val i = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, heure).putExtra(AlarmClock.EXTRA_MINUTES, minute)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        r.getOrNull(2)?.let { i.putExtra(AlarmClock.EXTRA_MESSAGE, it) }
        return lancer(i, "Réveil réglé à %d h %02d.".format(heure, minute))
    }

    private fun minuteur(r: List<String>): String {
        val minutes = r.getOrNull(0)?.replace(',', '.')?.toDoubleOrNull() ?: return "Donne la durée en minutes."
        val i = Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, (minutes * 60).toInt()).putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        r.getOrNull(1)?.let { i.putExtra(AlarmClock.EXTRA_MESSAGE, it) }
        return lancer(i, "Minuteur lancé.")
    }

    private fun torche(allumer: Boolean): String {
        val cm = activite.getSystemService(CameraManager::class.java)
        val id = cm.cameraIdList.first { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
        cm.setTorchMode(id, allumer)
        return if (allumer) "Torche allumée." else "Torche éteinte."
    }

    private fun volume(v: String): String {
        val flux = AudioManager.STREAM_MUSIC
        when (v) {
            "plus" -> audio.adjustStreamVolume(flux, AudioManager.ADJUST_RAISE, 0)
            "moins" -> audio.adjustStreamVolume(flux, AudioManager.ADJUST_LOWER, 0)
            else -> {
                val pourcent = v.toIntOrNull()?.coerceIn(0, 100) ?: return "Donne un nombre de 0 à 100, plus ou moins."
                audio.setStreamVolume(flux, Math.round(pourcent / 100f * audio.getStreamMaxVolume(flux)), 0)
            }
        }
        return "Volume à ${100 * audio.getStreamVolume(flux) / audio.getStreamMaxVolume(flux)} %."
    }

    /** Vitesse de la voix d'Ève, gardée pour les prochaines conversations. */
    private fun vitesse(v: String): String {
        val prefs = activite.getSharedPreferences("eve", Context.MODE_PRIVATE)
        val actuelle = prefs.getFloat("vitesse", Principale.VITESSE)
        val nouvelle = when (v) {
            "plus" -> actuelle + 0.15f
            "moins" -> actuelle - 0.15f
            "normale" -> Principale.VITESSE
            else -> (v.toIntOrNull() ?: return "Choisis plus, moins, normale ou un pourcentage.") / 100f
        }.coerceIn(0.6f, 2.5f)
        prefs.edit().putFloat("vitesse", nouvelle).apply()
        nouvelleVitesse(nouvelle)
        return "Vitesse de la voix : ${Math.round(nouvelle * 100)} %."
    }

    private fun accesDnd(): Boolean = activite.getSystemService(NotificationManager::class.java).isNotificationPolicyAccessGranted

    private fun silencieux(oui: Boolean): String {
        if (!accesDnd()) return panneau(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS, "accès Ne pas déranger (à autoriser pour Ève)")
        audio.ringerMode = if (oui) AudioManager.RINGER_MODE_SILENT else AudioManager.RINGER_MODE_NORMAL
        return if (oui) "Mode silencieux." else "Sonnerie rétablie."
    }

    private fun deranger(oui: Boolean): String {
        val nm = activite.getSystemService(NotificationManager::class.java)
        if (!accesDnd()) return panneau(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS, "accès Ne pas déranger (à autoriser pour Ève)")
        nm.setInterruptionFilter(if (oui) NotificationManager.INTERRUPTION_FILTER_PRIORITY else NotificationManager.INTERRUPTION_FILTER_ALL)
        return if (oui) "Ne pas déranger activé." else "Ne pas déranger désactivé."
    }

    private fun musique(quoi: String): String {
        val touche = mapOf(
            "pause" to KeyEvent.KEYCODE_MEDIA_PAUSE, "lecture" to KeyEvent.KEYCODE_MEDIA_PLAY,
            "suivant" to KeyEvent.KEYCODE_MEDIA_NEXT, "precedent" to KeyEvent.KEYCODE_MEDIA_PREVIOUS,
        )[quoi] ?: return "Choisis pause, lecture, suivant ou precedent."
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, touche))
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, touche))
        return "C'est fait."
    }

    private fun ouvrir(nom: String): String {
        val pm = activite.packageManager
        val applis = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
            .map { it.loadLabel(pm).toString() to it.activityInfo.packageName }
        val cherche = simple(nom).ifEmpty { return "Donne le nom de l'appli." }
        val trouvee = applis.firstOrNull { simple(it.first) == cherche } ?: applis.firstOrNull { simple(it.first).contains(cherche) }
            ?: return "Introuvable. Applis : " + applis.map { it.first }.sorted().joinToString(", ")
        val i = pm.getLaunchIntentForPackage(trouvee.second) ?: return "Impossible d'ouvrir ${trouvee.first}."
        return lancer(i, "${trouvee.first} ouverte.")
    }

    private fun panneau(action: String, nom: String): String =
        lancer(Intent(action), "Je ne peux pas le faire moi-même : j'ai ouvert le réglage $nom, l'utilisateur touche l'interrupteur.")

    private fun etat(quoi: String): String = when (quoi) {
        "batterie" -> {
            val bm = activite.getSystemService(BatteryManager::class.java)
            "Batterie à ${bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)} %" + if (bm.isCharging) ", en charge." else "."
        }
        "reseau" -> {
            val cm = activite.getSystemService(ConnectivityManager::class.java)
            val c = cm.getNetworkCapabilities(cm.activeNetwork)
            when {
                c == null -> "Pas de connexion."
                c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Connecté en Wi-Fi."
                c.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Connecté en données mobiles."
                else -> "Connecté."
            }
        }
        else -> "Choisis batterie ou reseau."
    }

    /** Numéro d'un contact par son nom, ou la liste des noms proches. */
    private fun numero(nom: String): Pair<String?, String> {
        if (activite.checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED)
            return null to "Permission des contacts manquante."
        val trouves = mutableListOf<Pair<String, String>>()
        activite.contentResolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
            null, null, null,
        )?.use { c -> while (c.moveToNext()) trouves += c.getString(0).orEmpty() to c.getString(1).orEmpty() }
        val cherche = simple(nom).ifEmpty { return null to "Aucun contact « $nom »." }
        // « Paul » vaut pour « Paul Martin », jamais pour « Jean-Paul » : l'utilisateur a dit oui à « Paul ».
        val exacts = trouves.filter { simple(it.first) == cherche }.ifEmpty { trouves.filter { simple(it.first).startsWith("$cherche ") } }
        val noms = exacts.map { it.first }.distinct()
        val proches = if (noms.isEmpty()) trouves.map { it.first }.filter { simple(it).contains(cherche) }.distinct() else emptyList()
        if (proches.isNotEmpty())
            return null to "Aucun contact « $nom » exactement. Proches : ${proches.take(6).joinToString(", ")}. Demande lequel, puis refais avec son nom complet."
        return when {
            noms.size == 1 -> exacts.first().second to noms.first()
            noms.isEmpty() -> null to "Aucun contact « $nom »."
            else -> null to "Plusieurs contacts : ${noms.take(6).joinToString(", ")}. Demande lequel."
        }
    }

    private fun appeler(nom: String): String {
        val (num, qui) = numero(nom)
        num ?: return qui
        return lancer(Intent(Intent.ACTION_CALL, Uri.parse("tel:" + Uri.encode(num))), "Appel de $qui lancé.")
    }

    private fun sms(nom: String, texte: String): String {
        if (texte.isBlank()) return "Message vide."
        val (num, qui) = numero(nom)
        num ?: return qui
        val sm = activite.getSystemService(SmsManager::class.java)
        sm.sendMultipartTextMessage(num, null, sm.divideMessage(texte), null, null)
        return "SMS envoyé à $qui."
    }

    companion object {
        fun simple(s: String) = Normalizer.normalize(s.lowercase(), Normalizer.Form.NFD).replace(Regex("\\p{M}"), "").replace(Regex("[^a-z0-9]+"), " ").trim()
    }
}
