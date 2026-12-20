#!/usr/bin/python3
"""Réacteur animé, affiché au-dessus des fenêtres sans prendre ni la souris ni le clavier.

Processus séparé, lancé par eve.retour avec le Python du système (GTK 3, Cairo).
Reçoit une ligne JSON par événement et disparaît quand son entrée se ferme :
  {"etat": "ecoute|reflexion|confirmation|reponse", "texte": "…"}
  {"niveau": 0 à 100}                      volume du micro
  {"voix": [0 à 100, …], "texte": "…"}     volume de la phrase lue, une valeur par 50 ms
"""
import json
import math
import os
import sys
import time
from math import cos, pi, sin

import cairo

LARGEUR, HAUTEUR = 460, 440
CX, CY, RAYON = LARGEUR / 2, 165, 140
PAS_VOIX = 0.05
APPARITION, DISPARITION = 0.45, 0.35
#        couleur,          vitesse, titre
ETATS = {
    "ecoute": ((0.30, 0.85, 1.00), 0.6, "ÉCOUTE"),
    "reflexion": ((1.00, 0.70, 0.22), 2.2, "ANALYSE"),
    "parole": ((0.45, 0.92, 1.00), 1.0, "EVE"),
    "confirmation": ((1.00, 0.40, 0.18), 0.8, "CONFIRMER ?"),
    "reponse": ((0.45, 0.92, 1.00), 0.5, "EVE"),
}


def adoucir(x):
    x = min(1, max(0, x))
    return 1 - (1 - x) ** 3


class Scene:
    """État de l'animation, indépendant de la fenêtre : se dessine aussi dans une image."""

    def __init__(self, maintenant, mouvement=True):
        self.debut = self.avant = maintenant
        self.fin = None
        self.mouvement = mouvement
        self.etat = "ecoute"
        self.texte = ""
        self.texte_etat = ""
        self.niveau_micro = 0.0
        self.niveau = 0.0
        self.angle = 0.0
        self.vitesse = 0.6
        self.couleur = ETATS["ecoute"][0]
        self.phrases = []  # (début, niveaux, texte)
        self.fond = self._preparer_fond()
        self.legende, self.cle_legende = None, None

    @staticmethod
    def _preparer_fond():
        """Fond sombre : lisible sur un bureau clair comme sur un bureau sombre."""
        rayon = RAYON + 22
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2 * rayon, 2 * rayon)
        degrade = cairo.RadialGradient(rayon, rayon, 0, rayon, rayon, rayon)
        degrade.add_color_stop_rgba(0, 0.01, 0.04, 0.07, 0.95)
        degrade.add_color_stop_rgba(0.86, 0.01, 0.04, 0.07, 0.88)
        degrade.add_color_stop_rgba(1, 0.01, 0.04, 0.07, 0)
        c = cairo.Context(image)
        c.set_source(degrade)
        c.paint()
        return image

    def recevoir(self, m, maintenant):
        if "etat" in m and m["etat"] in ETATS:
            self.etat = m["etat"]
            self.texte_etat = m.get("texte", "")
            self.niveau_micro = 0.0
        elif "niveau" in m:
            self.niveau_micro = m["niveau"] / 100
        elif "voix" in m:
            # Les phrases arrivent plus vite qu'elles ne sont lues : on les met à la suite.
            libre = self.phrases[-1][0] + len(self.phrases[-1][1]) * PAS_VOIX if self.phrases else 0
            self.phrases.append((max(maintenant + 0.08, libre), m["voix"], m.get("texte", "")))

    def avancer(self, t):
        dt = min(0.1, t - self.avant)
        self.avant = t
        while self.phrases and t > self.phrases[0][0] + len(self.phrases[0][1]) * PAS_VOIX:
            self.phrases.pop(0)
        etat, cible, self.texte = self.etat, self.niveau_micro, self.texte_etat
        if self.phrases and t >= self.phrases[0][0]:
            debut, niveaux, texte = self.phrases[0]
            cible = niveaux[min(len(niveaux) - 1, int((t - debut) / PAS_VOIX))] / 100
            etat, self.texte = "parole", texte
        elif etat == "reflexion":
            cible = 0.25 + 0.15 * sin(t * 5)
        couleur, vitesse, self.titre = ETATS[etat]
        # Monte vite, redescend doucement : suit la voix sans trembler.
        self.niveau += (cible - self.niveau) * min(1, dt * (22 if cible > self.niveau else 8))
        fondu = min(1, dt * 7)
        self.couleur = tuple(c + (v - c) * fondu for c, v in zip(self.couleur, couleur))
        self.vitesse += (vitesse - self.vitesse) * fondu
        if self.mouvement:
            self.angle += dt * self.vitesse

    def presence(self, t):
        p = adoucir((t - self.debut) / APPARITION)
        return p if self.fin is None else p * (1 - adoucir((t - self.fin) / DISPARITION))

    def dessiner(self, c, t):
        p, n, a = self.presence(t), self.niveau, self.angle
        r, v, b = self.couleur
        encre = lambda alpha: c.set_source_rgba(r, v, b, alpha * p)

        def arc(rayon, debut, longueur, epaisseur, alpha):
            c.set_line_width(epaisseur)
            encre(alpha)
            c.arc(0, 0, rayon, debut, debut + longueur * p)
            c.stroke()

        c.save()
        c.translate(CX, CY)
        c.scale(0.75 + 0.25 * p, 0.75 + 0.25 * p)

        c.set_source_surface(self.fond, -RAYON - 22, -RAYON - 22)
        c.paint_with_alpha(p)
        halo = cairo.RadialGradient(0, 0, 10, 0, 0, RAYON * (0.75 + 0.25 * n))
        halo.add_color_stop_rgba(0, r, v, b, (0.34 + 0.4 * n) * p)
        halo.add_color_stop_rgba(0.45, r, v, b, (0.10 + 0.16 * n) * p)
        halo.add_color_stop_rgba(1, r, v, b, 0)
        c.set_source(halo)
        c.arc(0, 0, RAYON, 0, 2 * pi)
        c.fill()

        # Graduation extérieure.
        c.set_line_cap(cairo.LINE_CAP_BUTT)
        for grand, epaisseur, alpha in ((False, 1, 0.38), (True, 2, 0.85)):
            c.set_line_width(epaisseur)
            encre(alpha)
            for i in range(72):
                if (i % 6 == 0) is grand:
                    x, y = cos(i * pi / 36 + a * 0.15), sin(i * pi / 36 + a * 0.15)
                    interieur = RAYON - (9 if grand else 5)
                    c.move_to(x * interieur, y * interieur)
                    c.line_to(x * RAYON, y * RAYON)
            c.stroke()

        # Anneaux en sens contraires.
        for i in range(3):
            arc(122, a * 0.7 + i * 2 * pi / 3, 1.45, 3, 0.9)
            arc(122, a * 0.7 + i * 2 * pi / 3 + 1.6, 0.28, 3, 0.35)
        arc(115, -a * 0.9, 2.3, 1.2, 0.7)
        arc(115, -a * 0.9 + pi, 1.1, 1.2, 0.7)

        # Couronne sonore : chaque barre suit la voix avec son propre rythme.
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_line_width(2.6)
        encre(0.92)
        for i in range(64):
            onde = 0.55 + 0.45 * sin(t * 9 + i * 1.7) * sin(t * 5.3 - i * 0.9)
            longueur = 2 + 26 * n * onde
            x, y = cos(i * pi / 32 - a * 0.2), sin(i * pi / 32 - a * 0.2)
            c.move_to(x * 80, y * 80)
            c.line_to(x * (80 + longueur), y * (80 + longueur))
        c.stroke()

        # Bobines du réacteur.
        arc(70, 0, 2 * pi, 1.2, 0.6)
        for i in range(10):
            milieu = i * pi / 5 + a * 0.25
            c.arc(0, 0, 63, milieu - 0.22, milieu + 0.22)
            c.arc_negative(0, 0, 45, milieu + 0.17, milieu - 0.17)
            c.close_path()
            encre(0.28 + 0.45 * n)
            c.fill_preserve()
            c.set_line_width(1.2)
            encre(0.9)
            c.stroke()

        # Cœur, presque blanc au centre.
        arc(37, -a * 1.4, 1.7 * pi, 2, 0.85)
        rayon = 25 + 7 * n
        coeur = cairo.RadialGradient(0, 0, 0, 0, 0, rayon)
        coeur.add_color_stop_rgba(0, 1, 1, 1, 0.97 * p)
        coeur.add_color_stop_rgba(0.45, (1 + r) / 2, (1 + v) / 2, (1 + b) / 2, 0.85 * p)
        coeur.add_color_stop_rgba(1, r, v, b, 0)
        c.set_source(coeur)
        c.arc(0, 0, rayon, 0, 2 * pi)
        c.fill()
        c.restore()
        cle = (self.titre, self.texte, *(round(x, 2) for x in self.couleur))
        if cle != self.cle_legende:
            self.legende, self.cle_legende = self._ecrire(), cle
        c.set_source_surface(self.legende, 0, CY + RAYON + 22)
        c.paint_with_alpha(p)

    def _ecrire(self):
        """Titre et texte, redessinés seulement quand ils changent."""
        from gi.repository import Pango, PangoCairo

        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, LARGEUR, int(HAUTEUR - CY - RAYON - 22))
        c, haut = cairo.Context(image), 1

        def mise_en_page(texte, police, largeur, lignes):
            m = PangoCairo.create_layout(c)
            m.set_font_description(Pango.FontDescription(police))
            m.set_alignment(Pango.Alignment.CENTER)
            m.set_width(largeur * Pango.SCALE)
            m.set_height(-lignes)
            m.set_ellipsize(Pango.EllipsizeMode.END)
            m.set_text(texte)
            return m

        titre = mise_en_page(" ".join(self.titre), "JetBrains Mono, monospace Bold 10", LARGEUR, 1)
        corps = mise_en_page(self.texte, "Adwaita Sans, Cantarell, sans-serif 12", LARGEUR - 60, 3) if self.texte else None
        taille_titre = titre.get_pixel_extents()[1]
        taille = corps.get_pixel_extents()[1] if corps else None
        large = max(taille_titre.width, taille.width if taille else 0) + 36
        hauteur = 34 + (taille.height + 8 if taille else 0)
        x, rayon = (LARGEUR - large) / 2, 12
        c.new_sub_path()
        for dx, dy, debut in ((large - rayon, rayon, -0.5), (large - rayon, hauteur - rayon, 0), (rayon, hauteur - rayon, 0.5), (rayon, rayon, 1)):
            c.arc(x + dx, haut + dy, rayon, debut * pi, (debut + 0.5) * pi)
        c.close_path()
        c.set_source_rgba(0.01, 0.04, 0.07, 0.92)
        c.fill_preserve()
        c.set_line_width(1)
        c.set_source_rgba(*self.couleur, 0.5)
        c.stroke()
        c.move_to(0, haut + 9)
        c.set_source_rgba(*self.couleur, 1)
        PangoCairo.show_layout(c, titre)
        if corps:
            c.move_to(30, haut + 32)
            c.set_source_rgba(0.93, 0.97, 1, 1)
            PangoCairo.show_layout(c, corps)
        return image


def main():
    os.environ["GDK_BACKEND"] = "x11"  # Wayland n'autorise pas à placer une fenêtre
    os.environ["NO_AT_BRIDGE"] = "1"
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Gdk, GLib, Gtk

    if not Gtk.init_check()[0]:
        sys.exit("pas d'affichage")
    fenetre = Gtk.Window(type=Gtk.WindowType.POPUP)  # placée par nous, jamais de focus
    fenetre.set_title("eve-reacteur")
    fenetre.set_app_paintable(True)
    visuel = fenetre.get_screen().get_rgba_visual()
    if not visuel or not fenetre.get_screen().is_composited():
        sys.exit("pas de transparence")
    fenetre.set_visual(visuel)
    fenetre.set_default_size(LARGEUR, HAUTEUR)
    fenetre.set_accept_focus(False)
    ecran = fenetre.get_display().get_primary_monitor() or fenetre.get_display().get_monitor(0)
    zone = ecran.get_workarea()
    fenetre.move(zone.x + (zone.width - LARGEUR) // 2, zone.y + zone.height - HAUTEUR - 12)

    scene = Scene(time.monotonic(), Gtk.Settings.get_default().get_property("gtk-enable-animations"))
    tampon = b""

    def lire(fd, _condition):
        nonlocal tampon
        lu = os.read(fd, 65536)
        if not lu:
            scene.fin = time.monotonic()
            return False
        *lignes, tampon = (tampon + lu).split(b"\n")
        for ligne in lignes:
            scene.recevoir(json.loads(ligne), time.monotonic())
        return True

    def image(_fenetre, horloge):
        t = time.monotonic()
        if scene.fin and t - scene.fin >= DISPARITION:
            Gtk.main_quit()
            return False
        scene.avancer(t)
        fenetre.queue_draw()
        return True

    def peindre(_fenetre, c):
        c.set_operator(cairo.OPERATOR_SOURCE)
        c.set_source_rgba(0, 0, 0, 0)
        c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        scene.dessiner(c, time.monotonic())
        return True

    scene.avancer(scene.debut)
    fenetre.connect("draw", peindre)
    fenetre.realize()
    fenetre.input_shape_combine_region(cairo.Region())  # les clics passent à travers
    fenetre.show_all()
    fenetre.add_tick_callback(image)
    GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, lire)
    Gtk.main()


if __name__ == "__main__":
    main()
