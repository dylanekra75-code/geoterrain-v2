# -*- coding: utf-8 -*-
"""
Export Excel (.xlsx) de toutes les données d'une session terrain.
Quatre feuilles : Positions, Affleurements, Données structurales, Équipe.
"""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

COULEUR_ENTETE = "C0550A"
POLICE_ENTETE = Font(color="FFFFFF", bold=True, size=11)
REMPLISSAGE_ENTETE = PatternFill(start_color=COULEUR_ENTETE, end_color=COULEUR_ENTETE, fill_type="solid")


def _ecrire_entetes(ws, entetes):
    for col_idx, texte in enumerate(entetes, start=1):
        cellule = ws.cell(row=1, column=col_idx, value=texte)
        cellule.font = POLICE_ENTETE
        cellule.fill = REMPLISSAGE_ENTETE
        cellule.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"


def _ajuster_largeurs(ws, largeurs):
    for i, largeur in enumerate(largeurs, start=1):
        ws.column_dimensions[get_column_letter(i)].width = largeur


def generer_export_excel(session_terrain, chemin_sortie):
    wb = Workbook()

    # ---------- Feuille Positions ----------
    ws_pos = wb.active
    ws_pos.title = "Positions"
    _ecrire_entetes(ws_pos, ["Ville", "Longitude", "Latitude", "Altitude", "Nb affleurements", "Commentaire"])
    for pos in session_terrain.positions:
        ws_pos.append([
            pos.ville, pos.longitude, pos.latitude, pos.altitude,
            len(pos.affleurements), pos.commentaire,
        ])
    _ajuster_largeurs(ws_pos, [20, 14, 14, 12, 16, 50])

    # ---------- Feuille Affleurements ----------
    ws_aff = wb.create_sheet("Affleurements")
    _ecrire_entetes(ws_aff, ["Position", "Figure", "Roche", "Minéraux", "Statut", "Validé par"])
    numero = 1
    for pos in session_terrain.positions:
        for aff in pos.affleurements:
            ws_aff.append([
                pos.ville, f"Fig. {numero}" if aff.valide else f"(non validé) {aff.nom_figure}",
                aff.roche, aff.mineraux,
                "Validé" if aff.valide else "En discussion",
                aff.valide_par.nom if aff.valide_par else "",
            ])
            if aff.valide:
                numero += 1
    _ajuster_largeurs(ws_aff, [18, 26, 18, 28, 16, 18])

    # ---------- Feuille Données structurales ----------
    ws_fail = wb.create_sheet("Données structurales")
    _ecrire_entetes(ws_fail, ["Position", "Affleurement", "Nom de la faille", "Direction", "Pendage"])
    for pos in session_terrain.positions:
        for aff in pos.affleurements:
            if not aff.valide:
                continue
            for faille in aff.failles:
                ws_fail.append([pos.ville, aff.nom_figure, faille.nom, faille.direction, faille.pendage])
    _ajuster_largeurs(ws_fail, [18, 26, 18, 14, 14])

    # ---------- Feuille Équipe ----------
    ws_eq = wb.create_sheet("Équipe")
    _ecrire_entetes(ws_eq, ["Nom", "Rôle", "Rejoint le"])
    for p in session_terrain.participations:
        role = "Chef d'équipe" if p.utilisateur_id == session_terrain.chef_id else "Membre"
        ws_eq.append([p.utilisateur.nom, role, p.rejoint_le.strftime("%d/%m/%Y %H:%M")])
    _ajuster_largeurs(ws_eq, [24, 18, 20])

    wb.save(chemin_sortie)
    return chemin_sortie
