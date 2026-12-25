package fr.eve.mobile

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import android.view.WindowManager
import org.json.JSONObject
import java.util.Locale
import kotlin.concurrent.thread

/** Une conversation : écouter, envoyer au pont, lire la réponse, exécuter les actions, puis réécouter. */
class Principale : Activity() {
    private lateinit var reacteur: Reacteur
    private lateinit var pont: Pont
    private lateinit var actions: Actions
    private var voix: TextToSpeech? = null
    private var voixPrete = false
    private val enAttente = mutableListOf<String>() // phrases reçues avant que la voix soit prête
    private var phrasesEnCours = 0
    private val quandMuette = mutableListOf<() -> Unit>()
    private var micro: SpeechRecognizer? = null
    private var microLocal = true // reconnaissance sur l'appareil, sinon celle du réseau
    private var pontPret: Thread? = null
    private var pontOk = false
    private var demandeEnCours = false
    private var coupe = false // l'utilisateur a coupé la parole : on ignore la suite de la réponse
    private var visible = false
    private var fini = false
    private val coupure = Coupure { runOnUiThread { couper() } } // parler par-dessus Ève lui coupe la parole

    override fun onCreate(etat: Bundle?) {
        super.onCreate(etat)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        reacteur = Reacteur(this)
        reacteur.setOnClickListener { couper() }
        setContentView(reacteur)
        modeAppel(true)
        pont = Pont(this)
        actions = Actions(this, { voix?.setSpeechRate(it) }, ::choisirVoix)
        voix = TextToSpeech(this) { statut ->
            if (statut == TextToSpeech.SUCCESS) {
                voix?.language = Locale.FRANCE
                // Voix jouée comme un appel en haut-parleur : l'anti-écho du téléphone la retire du micro, et on peut lui couper la parole.
                voix?.setAudioAttributes(android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build())
                voix?.setSpeechRate(vitesse())
                prefs().getString("voix", null)?.let { nom -> voixFrancaises().firstOrNull { it.name == nom }?.let { voix?.voice = it } }
                Log.i(TAG, "voix : ${voix?.voice?.name} parmi ${voixFrancaises().map { it.name }}")
                voixPrete = true
                enAttente.toList().also { enAttente.clear() }.forEach(::dire)
                verifierMuette()
            }
        }
        voix?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String) = runOnUiThread { reacteur.parle = true; coupure.demarrer() }
            override fun onDone(id: String) = runOnUiThread { finPhrase() }
            @Deprecated("Ancienne signature") override fun onError(id: String) = runOnUiThread { finPhrase() }
            override fun onStop(id: String, interrompu: Boolean) = runOnUiThread { finPhrase() }
        })
        val manquantes = PERMISSIONS.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (manquantes.isEmpty()) commencer() else requestPermissions(manquantes.toTypedArray(), 1)
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, resultats: IntArray) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) commencer()
        else { dire("J'ai besoin du micro pour t'écouter."); quandMuette { finir() } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        // Nouvel appui pendant qu'Ève parle : elle se tait et écoute.
        if (reacteur.parle || demandeEnCours) couper()
    }

    override fun onResume() { super.onResume(); visible = true }
    override fun onPause() { super.onPause(); visible = false }

    override fun onDestroy() {
        fini = true
        modeAppel(false)
        coupure.arreter()
        if (demandeEnCours) thread { pont.interrompre() }
        micro?.destroy()
        voix?.shutdown()
        super.onDestroy()
    }

    private fun commencer() {
        pontPret = thread { pontOk = pont.pret() } // Claude démarre pendant que l'utilisateur parle
        // Essai sans parler (adb) : la demande écrite n'est acceptée qu'avec le jeton secret du pont.
        val essai = intent.getStringExtra("demande")
        if (essai != null && intent.getStringExtra("jeton") == pont.jeton) { envoyer(essai); return }
        ecouter(Reacteur.Etat.ECOUTE) { texte ->
            if (texte.isBlank()) { dire("Je n'ai rien entendu."); quandMuette { finir() } } else envoyer(texte)
        }
    }

    // ---- Voix ----

    private fun prefs() = getSharedPreferences("eve", MODE_PRIVATE)
    private fun vitesse() = prefs().getFloat("vitesse", VITESSE)

    /** Voix françaises de femme installées sur le téléphone, celles qui marchent hors ligne d'abord. */
    private fun voixFrancaises() = voix?.voices.orEmpty()
        .filter { it.locale.language == "fr" && "notInstalled" !in it.features.orEmpty() }
        // Voix de femme seulement : chez Google, « frb » et « frd » sont des voix d'homme, « fr-FR-language » double une autre.
        .filterNot { v -> listOf("-frb-", "-frd-", "-language").any { it in v.name } }
        .sortedWith(compareBy({ it.isNetworkConnectionRequired }, { it.name }))

    /** `tel voix liste`, `suivante` ou un numéro : change la voix et la garde pour la suite. */
    private fun choisirVoix(choix: String): String {
        val liste = voixFrancaises()
        if (liste.isEmpty()) return "Aucune voix française installée."
        val actuelle = liste.indexOfFirst { it.name == voix?.voice?.name }
        val i = when (choix) {
            "liste" -> return "${liste.size} voix françaises, la ${actuelle + 1} est utilisée. Propose « suivante » ou un numéro."
            "suivante" -> (actuelle + 1) % liste.size
            else -> (choix.toIntOrNull() ?: return "Choisis liste, suivante ou un numéro.") - 1
        }
        val v = liste.getOrNull(i) ?: return "Il n'y a que ${liste.size} voix."
        voix?.voice = v
        prefs().edit().putString("voix", v.name).apply()
        return "Voix ${i + 1} sur ${liste.size}" + if (v.isNetworkConnectionRequired) ", qui demande Internet." else "."
    }

    private fun dire(phrase: String) {
        if (coupe || fini) return
        if (!voixPrete) { enAttente += phrase; return }
        phrasesEnCours++
        voix?.speak(phrase, TextToSpeech.QUEUE_ADD, null, "p${System.nanoTime()}")
    }

    private fun finPhrase() {
        phrasesEnCours = maxOf(0, phrasesEnCours - 1)
        if (phrasesEnCours == 0) { reacteur.parle = false; coupure.arreter() }
        verifierMuette()
    }

    private fun quandMuette(f: () -> Unit) { quandMuette += f; verifierMuette() }

    private fun verifierMuette() {
        if (phrasesEnCours > 0 || enAttente.isNotEmpty()) return
        val a = quandMuette.toList()
        quandMuette.clear()
        a.forEach { it() }
    }

    // ---- Écoute ----

    private fun ecouter(mode: Reacteur.Etat, suite: (String) -> Unit) {
        if (fini) return
        reacteur.etat = mode
        val m = micro ?: (if (microLocal && SpeechRecognizer.isOnDeviceRecognitionAvailable(this))
            SpeechRecognizer.createOnDeviceSpeechRecognizer(this)
        else SpeechRecognizer.createSpeechRecognizer(this)).also { micro = it }
        var rendu = false
        fun rendre(t: String) { Log.i(TAG, "entendu ($mode) : « $t »"); if (!rendu) { rendu = true; reacteur.micro = 0f; suite(t) } }
        m.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(p: Bundle?) {}
            override fun onBeginningOfSpeech() {}
            override fun onRmsChanged(db: Float) { reacteur.micro = ((db + 2) / 12).coerceIn(0f, 1f) }
            override fun onBufferReceived(b: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onPartialResults(r: Bundle?) {}
            override fun onEvent(t: Int, p: Bundle?) {}
            override fun onResults(r: Bundle?) =
                rendre(r?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty())
            override fun onError(code: Int) {
                Log.i(TAG, "écoute : erreur $code (sur l'appareil : $microLocal)")
                val langue = code == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE || code == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED
                if (langue && microLocal && !rendu) {
                    // Pas de modèle français sur l'appareil : on le télécharge, et en attendant on écoute par le réseau.
                    rendu = true
                    microLocal = false
                    try { m.triggerModelDownload(intention(true)) } catch (e: Exception) { Log.i(TAG, "téléchargement : $e") }
                    m.destroy(); micro = null
                    ecouter(mode, suite)
                } else if (langue && !rendu) {
                    rendu = true
                    dire("Il me manque le français pour t'écouter. Vérifie ta connexion, ou télécharge le français dans les réglages de reconnaissance vocale de Google.")
                    quandMuette { finir() }
                } else rendre("")
            }
        })
        m.startListening(intention(microLocal))
    }

    private fun intention(horsLigne: Boolean) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "fr-FR")
        .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, horsLigne)
        .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)
        .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)

    // ---- Échange avec le pont ----

    private fun envoyer(texte: String) {
        reacteur.etat = Reacteur.Etat.REFLEXION
        demandeEnCours = true
        coupe = false
        thread {
            pontPret?.join()
            var terminer = false
            Log.i(TAG, "pont prêt : $pontOk")
            val ok = pontOk && pont.demander(texte) { e -> runOnUiThread { evenement(e) }; if (e.optBoolean("terminer")) terminer = true }
            runOnUiThread {
                demandeEnCours = false
                if (!ok) {
                    coupe = false
                    dire(if (pontOk) "Désolée, la réponse s'est interrompue." else "Je n'arrive pas à joindre Termux. Ouvre Termux une fois, puis réessaie.")
                    quandMuette { finir() }
                    return@runOnUiThread
                }
                quandMuette {
                    coupe = false
                    when {
                        terminer -> finir()
                        !visible -> finir() // une autre appli a été ouverte : la conversation s'arrête là
                        else -> ecouter(Reacteur.Etat.ECOUTE) { suite -> if (suite.isBlank()) finir() else envoyer(suite) }
                    }
                }
            }
        }
    }

    private fun evenement(e: JSONObject) {
        when {
            e.has("etat") -> if (!coupe) reacteur.etat = when (e.getString("etat")) {
                "confirmation" -> Reacteur.Etat.CONFIRMATION
                "reponse" -> Reacteur.Etat.REPONSE
                else -> Reacteur.Etat.REFLEXION
            }
            e.has("dire") -> { Log.i(TAG, "dit : ${e.getString("dire")}"); dire(e.getString("dire")) }
            e.has("action") -> {
                val id = e.getString("id")
                val resultat = actions.executer(Pont.liste(e.getJSONArray("action")))
                Log.i(TAG, "action ${e.getJSONArray("action")} : $resultat")
                thread { pont.repondre(id, resultat) }
            }
            e.has("ecouter") -> {
                val id = e.getString("id")
                if (coupe) { thread { pont.repondre(id, "") }; return }
                dire(e.getString("ecouter"))
                quandMuette { ecouter(Reacteur.Etat.CONFIRMATION) { r -> thread { pont.repondre(id, r) } } }
            }
        }
    }

    /** Coupe la parole : Ève se tait, arrête la réponse, et écoute. */
    private fun couper() {
        if (!reacteur.parle && !demandeEnCours) return
        coupe = true
        enAttente.clear()
        quandMuette.clear()
        voix?.stop()
        phrasesEnCours = 0
        reacteur.parle = false
        coupure.arreter()
        if (demandeEnCours) thread { pont.interrompre() }
        else { coupe = false; ecouter(Reacteur.Etat.ECOUTE) { t -> if (t.isBlank()) finir() else envoyer(t) } }
    }

    /** Mode « appel » le temps de la conversation, sur le haut-parleur (sinon le son partirait dans l'écouteur). */
    private fun modeAppel(oui: Boolean) {
        val audio = getSystemService(android.media.AudioManager::class.java)
        if (oui) {
            audio.mode = android.media.AudioManager.MODE_IN_COMMUNICATION
            audio.availableCommunicationDevices.firstOrNull { it.type == android.media.AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                ?.let { audio.setCommunicationDevice(it) }
        } else {
            audio.clearCommunicationDevice()
            audio.mode = android.media.AudioManager.MODE_NORMAL
        }
    }

    private fun finir() {
        if (fini) return
        Log.i(TAG, "fin de la conversation")
        micro?.cancel()
        reacteur.disparaitre { finishAndRemoveTask() }
    }

    companion object {
        const val TAG = "Eve"
        const val VITESSE = 1.35f
        val PERMISSIONS = listOf(
            Manifest.permission.RECORD_AUDIO, Manifest.permission.READ_CONTACTS, Manifest.permission.CALL_PHONE,
            Manifest.permission.SEND_SMS, Manifest.permission.POST_NOTIFICATIONS, "com.termux.permission.RUN_COMMAND",
        )
    }
}
