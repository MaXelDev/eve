package fr.eve.mobile

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.SystemClock
import android.view.View
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin

/** Réacteur animé : même dessin que sur le PC (eve/visuel.py), qui suit le micro et la voix. */
class Reacteur(context: Context) : View(context) {
    enum class Etat(val couleur: FloatArray, val vitesse: Float) {
        ECOUTE(floatArrayOf(0.30f, 0.85f, 1.00f), 0.6f),
        REFLEXION(floatArrayOf(1.00f, 0.70f, 0.22f), 2.2f),
        PAROLE(floatArrayOf(0.45f, 0.92f, 1.00f), 1.0f),
        CONFIRMATION(floatArrayOf(1.00f, 0.40f, 0.18f), 0.8f),
        REPONSE(floatArrayOf(0.45f, 0.92f, 1.00f), 0.5f),
    }

    var etat = Etat.ECOUTE
        set(v) { field = v; micro = 0f }
    var micro = 0f // 0 à 1
    var parle = false // la voix lit une phrase
    private var niveau = 0f
    private var angle = 0f
    private var vitesse = 0.6f
    private val couleur = Etat.ECOUTE.couleur.copyOf()
    private val debut = SystemClock.uptimeMillis()
    private var avant = debut
    private var fin = 0L
    private var apresFin: (() -> Unit)? = null
    private val trait = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val plein = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val boite = RectF()

    /** Fait disparaître le réacteur, puis appelle `ensuite`. */
    fun disparaitre(ensuite: () -> Unit) {
        fin = SystemClock.uptimeMillis()
        apresFin = ensuite
    }

    private fun adoucir(x: Float) = 1 - (1 - x.coerceIn(0f, 1f)).pow(3)

    private fun encre(p: Paint, alpha: Float, presence: Float) {
        p.shader = null
        p.color = Color.argb((alpha * presence).coerceIn(0f, 1f), couleur[0], couleur[1], couleur[2])
    }

    override fun onDraw(c: Canvas) {
        val maintenant = SystemClock.uptimeMillis()
        val t = (maintenant - debut) / 1000f
        val dt = min(0.1f, (maintenant - avant) / 1000f)
        avant = maintenant
        var presence = adoucir(t / 0.45f)
        if (fin > 0) {
            val f = (maintenant - fin) / 1000f
            presence *= 1 - adoucir(f / 0.35f)
            if (f >= 0.35f) { apresFin?.invoke(); apresFin = null; return }
        }
        var e = etat
        var cible = micro
        if (parle) {
            e = Etat.PAROLE
            cible = 0.45f + 0.35f * sin(t * 11) * sin(t * 4.3f).let { it * it }
        } else if (e == Etat.REFLEXION) cible = 0.25f + 0.15f * sin(t * 5)
        niveau += (cible - niveau) * min(1f, dt * (if (cible > niveau) 22 else 8))
        val fondu = min(1f, dt * 7)
        for (i in 0..2) couleur[i] += (e.couleur[i] - couleur[i]) * fondu
        vitesse += (e.vitesse - vitesse) * fondu
        angle += dt * vitesse

        val r0 = min(width, height) * 0.42f
        val k = r0 / 140f // dessin du PC fait pour un rayon de 140
        val n = niveau
        val a = angle
        c.save()
        c.translate(width / 2f, height / 2f)
        val echelle = (0.75f + 0.25f * presence) * k
        c.scale(echelle, echelle)

        val rgb = Color.rgb(couleur[0], couleur[1], couleur[2])
        fun teinte(alpha: Float) = Color.argb(alpha.coerceIn(0f, 1f), couleur[0], couleur[1], couleur[2])
        plein.shader = RadialGradient(
            0f, 0f, 140f * (0.75f + 0.25f * n),
            intArrayOf(teinte((0.34f + 0.4f * n) * presence), teinte((0.10f + 0.16f * n) * presence), teinte(0f)),
            floatArrayOf(0.07f, 0.45f, 1f), Shader.TileMode.CLAMP,
        )
        c.drawCircle(0f, 0f, 140f, plein)

        fun arc(rayon: Float, depart: Float, longueur: Float, epaisseur: Float, alpha: Float) {
            trait.strokeWidth = epaisseur
            trait.strokeCap = Paint.Cap.BUTT
            encre(trait, alpha, presence)
            boite.set(-rayon, -rayon, rayon, rayon)
            c.drawArc(boite, Math.toDegrees(depart.toDouble()).toFloat(), Math.toDegrees((longueur * presence).toDouble()).toFloat(), false, trait)
        }

        // Graduation extérieure.
        for (grand in listOf(false, true)) {
            trait.strokeWidth = if (grand) 2f else 1f
            trait.strokeCap = Paint.Cap.BUTT
            encre(trait, if (grand) 0.85f else 0.38f, presence)
            for (i in 0 until 72) {
                if ((i % 6 == 0) != grand) continue
                val x = cos(i * PI.toFloat() / 36 + a * 0.15f)
                val y = sin(i * PI.toFloat() / 36 + a * 0.15f)
                val interieur = 140f - if (grand) 9 else 5
                c.drawLine(x * interieur, y * interieur, x * 140f, y * 140f, trait)
            }
        }
        // Anneaux en sens contraires.
        for (i in 0..2) {
            arc(122f, a * 0.7f + i * 2 * PI.toFloat() / 3, 1.45f, 3f, 0.9f)
            arc(122f, a * 0.7f + i * 2 * PI.toFloat() / 3 + 1.6f, 0.28f, 3f, 0.35f)
        }
        arc(115f, -a * 0.9f, 2.3f, 1.2f, 0.7f)
        arc(115f, -a * 0.9f + PI.toFloat(), 1.1f, 1.2f, 0.7f)
        // Couronne sonore.
        trait.strokeCap = Paint.Cap.ROUND
        trait.strokeWidth = 2.6f
        encre(trait, 0.92f, presence)
        for (i in 0 until 64) {
            val onde = 0.55f + 0.45f * sin(t * 9 + i * 1.7f) * sin(t * 5.3f - i * 0.9f)
            val longueur = 2 + 26 * n * onde
            val x = cos(i * PI.toFloat() / 32 - a * 0.2f)
            val y = sin(i * PI.toFloat() / 32 - a * 0.2f)
            c.drawLine(x * 80, y * 80, x * (80 + longueur), y * (80 + longueur), trait)
        }
        // Bobines.
        arc(70f, 0f, 2 * PI.toFloat(), 1.2f, 0.6f)
        for (i in 0 until 10) {
            val milieu = i * PI.toFloat() / 5 + a * 0.25f
            val chemin = android.graphics.Path()
            boite.set(-63f, -63f, 63f, 63f)
            chemin.arcTo(boite, Math.toDegrees((milieu - 0.22f).toDouble()).toFloat(), Math.toDegrees(0.44).toFloat())
            boite.set(-45f, -45f, 45f, 45f)
            chemin.arcTo(boite, Math.toDegrees((milieu + 0.17f).toDouble()).toFloat(), -Math.toDegrees(0.34).toFloat())
            chemin.close()
            encre(plein, 0.28f + 0.45f * n, presence)
            c.drawPath(chemin, plein)
            trait.strokeWidth = 1.2f
            encre(trait, 0.9f, presence)
            c.drawPath(chemin, trait)
        }
        // Cœur, presque blanc au centre.
        arc(37f, -a * 1.4f, 1.7f * PI.toFloat(), 2f, 0.85f)
        val rayon = 25 + 7 * n
        plein.shader = RadialGradient(
            0f, 0f, rayon,
            intArrayOf(
                Color.argb(0.97f * presence, 1f, 1f, 1f),
                Color.argb(0.85f * presence, (1 + couleur[0]) / 2, (1 + couleur[1]) / 2, (1 + couleur[2]) / 2),
                teinte(0f),
            ),
            floatArrayOf(0f, 0.45f, 1f), Shader.TileMode.CLAMP,
        )
        c.drawCircle(0f, 0f, rayon, plein)
        plein.shader = null
        c.restore()
        if (rgb != 0) postInvalidateOnAnimation()
    }
}
