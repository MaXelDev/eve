package fr.eve.mobile

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.util.Log
import kotlin.math.sqrt

/**
 * Pendant qu'Ève parle, écoute le micro et appelle `entendu` quand l'utilisateur parle par-dessus.
 * Sa propre voix revient aussi dans le micro : l'écho est retiré par le téléphone quand il le peut, et on ne
 * déclenche que sur un son nettement plus fort que l'écho des dernières secondes, pendant 0,3 s.
 */
class Coupure(private val entendu: () -> Unit) {
    @Volatile private var actif = false
    private var fil: Thread? = null

    @SuppressLint("MissingPermission") // le micro est demandé avant toute conversation
    fun demarrer() {
        if (actif) return
        actif = true
        fil = Thread {
            val taux = 16000
            val taille = maxOf(AudioRecord.getMinBufferSize(taux, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), TRAME * 2 * 4)
            val micro = try {
                AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, taux, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, taille)
            } catch (e: Exception) { Log.i(Principale.TAG, "coupure : micro refusé $e"); actif = false; return@Thread }
            Log.i(Principale.TAG, "coupure : écoute (état ${micro.state}, anti-écho ${AcousticEchoCanceler.isAvailable()})")
            val echo = if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(micro.audioSessionId)?.apply { enabled = true } else null
            val tampon = ShortArray(TRAME)
            val niveaux = ArrayDeque<Double>() // une valeur par trame de 20 ms
            var suite = 0
            var trames = 0
            var plusFort = 0.0
            try {
                micro.startRecording()
                while (actif) {
                    if (micro.read(tampon, 0, TRAME) <= 0) continue
                    var somme = 0.0
                    for (x in tampon) somme += x.toDouble() * x
                    val rms = sqrt(somme / TRAME)
                    // Écho de référence : le plus fort des 1,5 s passées, sans les 0,4 s les plus récentes (ta voix y serait déjà).
                    val anciens = niveaux.take(maxOf(0, niveaux.size - 20))
                    val reference = anciens.maxOrNull() ?: Double.MAX_VALUE
                    val fort = niveaux.size >= 40 && rms > maxOf(SEUIL_MIN, reference * RAPPORT)
                    suite = if (fort) suite + 1 else 0
                    plusFort = maxOf(plusFort, rms)
                    if (++trames % 50 == 0) { Log.i(Principale.TAG, "coupure : niveau max ${plusFort.toInt()}, écho ${if (reference == Double.MAX_VALUE) -1 else reference.toInt()}"); plusFort = 0.0 }
                    niveaux.addLast(rms)
                    if (niveaux.size > 95) niveaux.removeFirst()
                    if (suite >= 15) {
                        Log.i(Principale.TAG, "coupure : ${rms.toInt()} contre ${reference.toInt()}")
                        actif = false
                        entendu()
                    }
                }
            } finally {
                echo?.release()
                try { micro.stop() } catch (_: Exception) {}
                micro.release()
            }
        }.apply { isDaemon = true; start() }
    }

    fun arreter() { actif = false }

    companion object {
        const val TRAME = 320 // 20 ms
        const val SEUIL_MIN = 900.0
        const val RAPPORT = 1.8
    }
}
