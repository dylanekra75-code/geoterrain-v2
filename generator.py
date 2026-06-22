# -*- coding: utf-8 -*-
"""
Génération du rapport de sortie collaborative au format Word (.docx).

Ordre du document :
    1. Date de sortie
    2. Résumé des activités journalières (juste sous la date)
    3. Pour chaque position visitée :
        - Ville + Longitude / Latitude / Altitude
        - Pour chaque affleurement VALIDÉ : photo, croquis (si présent),
          tableau lithologie/minéralogie, tableau données structurales
        - Commentaire propre à cette position
    4. Rose des directions (failles de toute la session, si au moins 3 mesures)
    5. Commentaire final — conclusion du chef, en fin de document

Seuls les affleurements validés (verrouillés par le chef) figurent dans le
rapport. Un encart en début de document signale le nombre d'affleurements
encore en discussion, le cas échéant.
"""
import os
import re
import math

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

FONT_NAME = "Times New Roman"
TAILLE_TITRE = Pt(14)
TAILLE_CORPS = Pt(12)
COULEUR_TITRE = RGBColor(0xC0, 0x55, 0x0A)

LARGEUR_MAX_PHOTO_CM = 13.0
HAUTEUR_MAX_PHOTO_CM = 15.0
LARGEUR_MAX_CROQUIS_CM = 11.0

MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def _formater_date_fr(date_iso):
    try:
        annee, mois, jour = date_iso.split("-")
        return f"{int(jour)} {MOIS_FR[int(mois) - 1]} {annee}"
    except Exception:
        return date_iso or "Date non renseignée"


def _set_run_font(run, taille=TAILLE_CORPS, gras=False, italique=False, couleur=None):
    run.font.name = FONT_NAME
    run.font.size = taille
    run.font.bold = gras
    run.font.italic = italique
    if couleur:
        run.font.color.rgb = couleur
    rpr = run._element.rPr
    if rpr is not None:
        rFonts = rpr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rpr.append(rFonts)
        rFonts.set(qn("w:eastAsia"), FONT_NAME)


def _paragraphe_justifie(doc, texte="", taille=TAILLE_CORPS, gras=False,
                          italique=False, couleur=None, avant=6, apres=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(avant)
    p.paragraph_format.space_after = Pt(apres)
    if texte:
        run = p.add_run(texte)
        _set_run_font(run, taille=taille, gras=gras, italique=italique, couleur=couleur)
    return p


def _titre_section(doc, texte, taille=TAILLE_TITRE):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(texte)
    _set_run_font(run, taille=taille, gras=True, couleur=COULEUR_TITRE)
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "C0550A")
    p_bdr.append(bottom)
    p_pr.insert(0, p_bdr)
    return p


def _entete_cellule(cell, texte):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "C0550A")
    tc_pr.append(shd)

    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = cell.paragraphs[0].add_run(texte)
    _set_run_font(run, taille=TAILLE_CORPS, gras=True, couleur=RGBColor(0xFF, 0xFF, 0xFF))


def _cellule_texte(cell, texte, gras=False, centre=False):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if centre else WD_ALIGN_PARAGRAPH.JUSTIFY
    run = p.add_run(texte if texte else "—")
    _set_run_font(run, taille=TAILLE_CORPS, gras=gras)


def _definir_largeurs_colonnes(table, largeurs_cm):
    table.autofit = False
    for i, largeur in enumerate(largeurs_cm):
        for row in table.rows:
            row.cells[i].width = Cm(largeur)


def _largeur_image_adaptee(chemin_image, largeur_max_cm, hauteur_max_cm):
    if PILImage is None:
        return Cm(largeur_max_cm)
    try:
        with PILImage.open(chemin_image) as img:
            largeur_px, hauteur_px = img.size
        if largeur_px <= 0 or hauteur_px <= 0:
            return Cm(largeur_max_cm)
        ratio = hauteur_px / largeur_px
        largeur_cm = largeur_max_cm
        if largeur_cm * ratio > hauteur_max_cm:
            largeur_cm = hauteur_max_cm / ratio
        return Cm(largeur_cm)
    except Exception:
        return Cm(largeur_max_cm)


# ============================================================
#  ROSE DES DIRECTIONS
# ============================================================

def _parser_direction_en_degres(texte_direction):
    """Extrait un angle 0-360 depuis une chaîne du type 'N050°', 'N50', '050'."""
    if not texte_direction:
        return None
    m = re.search(r"(\d{1,3})", texte_direction)
    if not m:
        return None
    val = int(m.group(1))
    if 0 <= val <= 360:
        return val
    return None


def generer_rose_directions(toutes_les_failles, chemin_sortie):
    """
    toutes_les_failles : liste d'objets Faille (avec attribut .direction)
    Renvoie True si l'image a été générée (au moins 3 mesures exploitables).
    """
    angles_deg = []
    for f in toutes_les_failles:
        a = _parser_direction_en_degres(f.direction)
        if a is not None:
            angles_deg.append(a)

    if len(angles_deg) < 3:
        return False

    angles_rad = [math.radians(a) for a in angles_deg]
    angles_rad_mirror = angles_rad + [(a + math.pi) % (2 * math.pi) for a in angles_rad]

    bins = 36
    hist, edges = np.histogram(angles_rad_mirror, bins=bins, range=(0, 2 * math.pi))

    fig = plt.figure(figsize=(4, 4), dpi=150)
    ax = fig.add_subplot(111, projection="polar")
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    largeur_secteur = 2 * math.pi / bins
    ax.bar(edges[:-1], hist, width=largeur_secteur, bottom=0.0,
           color="#B7472A", edgecolor="white", linewidth=0.5, alpha=0.88)
    ax.set_xticks(np.radians([0, 90, 180, 270]))
    ax.set_xticklabels(["N", "E", "S", "O"], fontsize=11)
    ax.set_yticklabels([])
    ax.spines["polar"].set_color("#8C7C6C")
    ax.grid(color="#D8CFC4", linewidth=0.6)
    plt.tight_layout()
    fig.savefig(chemin_sortie, dpi=150, transparent=True)
    plt.close(fig)
    return True


# ============================================================
#  GÉNÉRATION DU RAPPORT
# ============================================================

def generer_rapport_docx(session_terrain, dossier_uploads, chemin_sortie):
    doc = Document()

    style_normal = doc.styles["Normal"]
    style_normal.font.name = FONT_NAME
    style_normal.font.size = TAILLE_CORPS

    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.2)

    positions = session_terrain.positions

    # ---------- Titre principal ----------
    titre = doc.add_paragraph()
    titre.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = titre.add_run("FICHE DE SORTIE DE TERRAIN")
    _set_run_font(run, taille=Pt(14), gras=True, couleur=COULEUR_TITRE)
    titre.paragraph_format.space_after = Pt(2)

    sous_titre = doc.add_paragraph()
    sous_titre.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_st = sous_titre.add_run(session_terrain.nom)
    _set_run_font(run_st, taille=Pt(12), italique=True)
    sous_titre.paragraph_format.space_after = Pt(12)

    # ---------- 1. Date de sortie ----------
    _paragraphe_justifie(
        doc, f"Date de sortie : {_formater_date_fr(session_terrain.date_sortie)}", gras=True
    )

    # Équipe
    noms_equipe = ", ".join(p.utilisateur.nom for p in session_terrain.participations)
    _paragraphe_justifie(doc, f"Équipe : {noms_equipe}", avant=0)

    # ---------- 2. Résumé des activités ----------
    if session_terrain.resume_activites:
        _paragraphe_justifie(doc, "Résumé des activités journalières :", gras=True, apres=2)
        _paragraphe_justifie(doc, session_terrain.resume_activites, avant=0)

    # Avertissement sur les affleurements non validés
    nb_non_valides = sum(
        1 for pos in positions for aff in pos.affleurements if not aff.valide
    )
    if nb_non_valides:
        p_avert = _paragraphe_justifie(
            doc,
            f"⚠ {nb_non_valides} affleurement(s) encore en discussion ne sont pas inclus dans ce rapport.",
            italique=True, avant=8, apres=8
        )

    # ---------- 3. Une section par position ----------
    numero_figure_global = 1
    toutes_les_failles = []

    for idx_point, point in enumerate(positions, start=1):
        affleurements_valides = [a for a in point.affleurements if a.valide]
        if not affleurements_valides and not point.commentaire:
            continue

        suffixe = f" — Position {idx_point}" if len(positions) > 1 else ""
        _titre_section(doc, f"Ville : {point.ville or 'Non renseignée'}{suffixe}")

        ligne_coords = []
        if point.longitude:
            ligne_coords.append(f"Longitude : {point.longitude}")
        if point.latitude:
            ligne_coords.append(f"Latitude : {point.latitude}")
        if point.altitude:
            ligne_coords.append(f"Altitude : {point.altitude}")
        if ligne_coords:
            _paragraphe_justifie(doc, "   |   ".join(ligne_coords))

        for affleurement in affleurements_valides:
            chemin_image = os.path.join(dossier_uploads, affleurement.filename or "")
            if affleurement.filename and os.path.exists(chemin_image):
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                try:
                    largeur = _largeur_image_adaptee(chemin_image, LARGEUR_MAX_PHOTO_CM, HAUTEUR_MAX_PHOTO_CM)
                    p_img.add_run().add_picture(chemin_image, width=largeur)
                except Exception:
                    pass

            legende = doc.add_paragraph()
            legende.alignment = WD_ALIGN_PARAGRAPH.CENTER
            legende.paragraph_format.space_after = Pt(10)
            run_leg = legende.add_run(f"Figure {numero_figure_global} : {affleurement.nom_figure}")
            _set_run_font(run_leg, taille=TAILLE_CORPS, italique=True)

            # Croquis associé, s'il existe
            chemin_croquis = os.path.join(dossier_uploads, affleurement.croquis_filename or "")
            if affleurement.croquis_filename and os.path.exists(chemin_croquis):
                p_croquis = doc.add_paragraph()
                p_croquis.alignment = WD_ALIGN_PARAGRAPH.CENTER
                try:
                    largeur_c = _largeur_image_adaptee(chemin_croquis, LARGEUR_MAX_CROQUIS_CM, 12.0)
                    p_croquis.add_run().add_picture(chemin_croquis, width=largeur_c)
                except Exception:
                    pass
                legende_c = doc.add_paragraph()
                legende_c.alignment = WD_ALIGN_PARAGRAPH.CENTER
                legende_c.paragraph_format.space_after = Pt(14)
                run_leg_c = legende_c.add_run(f"Croquis de terrain — Figure {numero_figure_global}")
                _set_run_font(run_leg_c, taille=Pt(10.5), italique=True)

            # Tableau lithologie
            table1 = doc.add_table(rows=1, cols=4)
            table1.style = "Table Grid"
            for i, txt in enumerate(["Figure", "Affleurement", "Roche", "Minéraux observés"]):
                _entete_cellule(table1.rows[0].cells[i], txt)
            row = table1.add_row()
            _cellule_texte(row.cells[0], f"Fig. {numero_figure_global}", centre=True)
            _cellule_texte(row.cells[1], affleurement.nom_figure)
            _cellule_texte(row.cells[2], affleurement.roche)
            _cellule_texte(row.cells[3], affleurement.mineraux)
            _definir_largeurs_colonnes(table1, [2, 4, 3.5, 6.5])

            # Tableau structural
            if affleurement.failles:
                table2 = doc.add_table(rows=1, cols=4)
                table2.style = "Table Grid"
                for i, txt in enumerate(["Figure", "Nom de la faille", "Direction", "Pendage"]):
                    _entete_cellule(table2.rows[0].cells[i], txt)
                for faille in affleurement.failles:
                    row = table2.add_row()
                    _cellule_texte(row.cells[0], f"Fig. {numero_figure_global}", centre=True)
                    _cellule_texte(row.cells[1], faille.nom)
                    _cellule_texte(row.cells[2], faille.direction, centre=True)
                    _cellule_texte(row.cells[3], faille.pendage, centre=True)
                    toutes_les_failles.append(faille)
                _definir_largeurs_colonnes(table2, [2, 5, 4, 5])

            if affleurement.commentaire:
                p_com = doc.add_paragraph()
                p_com.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_com.paragraph_format.space_before = Pt(4)
                run_com_label = p_com.add_run("Commentaire — datation, relations structurales : ")
                _set_run_font(run_com_label, taille=TAILLE_CORPS, gras=True, italique=True)
                run_com = p_com.add_run(affleurement.commentaire)
                _set_run_font(run_com, taille=TAILLE_CORPS, italique=True)

            numero_figure_global += 1

        if point.commentaire:
            _paragraphe_justifie(doc, "Commentaire sur cette position :", gras=True, avant=12, apres=2)
            _paragraphe_justifie(doc, point.commentaire)

    # ---------- 4. Rose des directions ----------
    if len(toutes_les_failles) >= 3:
        chemin_rose = chemin_sortie.replace(".docx", "_rose.png")
        if generer_rose_directions(toutes_les_failles, chemin_rose):
            _titre_section(doc, "Rose des directions — failles relevées")
            p_rose = doc.add_paragraph()
            p_rose.alignment = WD_ALIGN_PARAGRAPH.CENTER
            try:
                p_rose.add_run().add_picture(chemin_rose, width=Cm(9))
            except Exception:
                pass
            note = doc.add_paragraph()
            note.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run_note = note.add_run(f"{len(toutes_les_failles)} relevé(s) structuraux représenté(s)")
            _set_run_font(run_note, taille=Pt(10.5), italique=True)
            try:
                os.remove(chemin_rose)
            except OSError:
                pass

    # ---------- 5. Commentaire final ----------
    _titre_section(doc, "Commentaire final — Conclusion")
    _paragraphe_justifie(doc, session_terrain.commentaire_final or "—")

    doc.save(chemin_sortie)
    return chemin_sortie
