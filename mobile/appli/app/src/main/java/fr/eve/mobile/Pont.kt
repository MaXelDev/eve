package fr.eve.mobile

import android.content.Context
import android.content.Intent
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.SecureRandom
import android.util.Base64

/** Client du pont Termux (pont/pont.py), sur 127.0.0.1. Les appels bloquent : jamais sur le fil principal. */
class Pont(private val contexte: Context) {
    private val prefs = contexte.getSharedPreferences("eve", Context.MODE_PRIVATE)
    val jeton: String = prefs.getString("jeton", null) ?: Base64.encodeToString(
        ByteArray(24).also { SecureRandom().nextBytes(it) }, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING,
    ).also { prefs.edit().putString("jeton", it).apply() }

    private fun connexion(chemin: String, delaiLecture: Int): HttpURLConnection =
        (URL("http://127.0.0.1:$PORT$chemin").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            connectTimeout = 1500
            readTimeout = delaiLecture
            setRequestProperty("X-Eve", jeton)
            setRequestProperty("Content-Type", "application/json")
        }

    fun poster(chemin: String, corps: JSONObject): Int {
        val c = connexion(chemin, 10_000)
        return try {
            c.outputStream.use { it.write(corps.toString().toByteArray()) }
            c.responseCode.also { c.inputStream.close() }
        } catch (e: Exception) {
            -1
        } finally {
            c.disconnect()
        }
    }

    /** Lance le pont dans Termux (s'il tourne déjà, il reprend simplement ce jeton). */
    fun demarrer() {
        val i = Intent().setClassName("com.termux", "com.termux.app.RunCommandService")
            .setAction("com.termux.RUN_COMMAND")
            .putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/python3")
            .putExtra("com.termux.RUN_COMMAND_ARGUMENTS", arrayOf("/data/data/com.termux/files/home/eve/pont.py", jeton))
            .putExtra("com.termux.RUN_COMMAND_WORKDIR", "/data/data/com.termux/files/home/eve")
            .putExtra("com.termux.RUN_COMMAND_BACKGROUND", true)
        contexte.startService(i)
    }

    /** Vrai quand le pont répond avec notre jeton ; le lance au besoin. Démarre aussi Claude en avance. */
    fun pret(): Boolean {
        if (poster("/etat", JSONObject()) == 200) return true
        try {
            demarrer()
        } catch (e: Exception) {
            return false
        }
        repeat(40) {
            Thread.sleep(250)
            if (poster("/etat", JSONObject()) == 200) return true
        }
        return false
    }

    /** Envoie une demande et passe chaque événement à `recu`, jusqu'à la fin. Rend false si le pont est injoignable. */
    fun demander(texte: String, recu: (JSONObject) -> Unit): Boolean {
        val c = connexion("/demande", 60_000)
        try {
            c.outputStream.use { it.write(JSONObject().put("texte", texte).toString().toByteArray()) }
            if (c.responseCode != 200) return false
            c.inputStream.bufferedReader().useLines { lignes ->
                for (ligne in lignes) {
                    if (ligne.isBlank()) continue
                    val e = JSONObject(ligne)
                    recu(e)
                    if (e.optBoolean("fin")) break
                }
            }
            return true
        } catch (e: Exception) {
            return false
        } finally {
            c.disconnect()
        }
    }

    fun repondre(id: String, texte: String) = poster("/reponse", JSONObject().put("id", id).put("texte", texte))

    fun interrompre() = poster("/interrompre", JSONObject())

    companion object {
        const val PORT = 8765
        fun liste(a: JSONArray) = List(a.length()) { a.getString(it) }
    }
}
