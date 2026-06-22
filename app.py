# -*- coding: utf-8 -*-
"""
GéoTerrain v2 — Application collaborative de terrain géologique.

Étape 1 : authentification + sessions terrain avec code de connexion.
Les étapes suivantes (chat, propositions, validation, GPS, croquis, exports
enrichis) viendront s'ajouter à cette fondation.
"""
import os
import re
import base64
from datetime import datetime

from flask import (
    Flask, render_template, request, redirect, url_for, flash, abort, jsonify,
    send_file
)
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user
)
from werkzeug.utils import secure_filename
import uuid

from models import (
    db, Utilisateur, SessionTerrain, Participation, Position, Affleurement,
    Faille, Proposition, Message
)
from generator import generer_rapport_docx
from generator_excel import generer_export_excel

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "geoterrain-v2-cle-dev-locale")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(INSTANCE_DIR, "geoterrain.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 80 * 1024 * 1024

UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
RAPPORTS_DIR = os.path.join(BASE_DIR, "rapports_generes")
EXTENSIONS_AUTORISEES = {"png", "jpg", "jpeg", "webp", "bmp"}
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RAPPORTS_DIR, exist_ok=True)


def extension_autorisee(nom_fichier):
    return "." in nom_fichier and nom_fichier.rsplit(".", 1)[1].lower() in EXTENSIONS_AUTORISEES


def dossier_session(session_id):
    chemin = os.path.join(UPLOAD_DIR, str(session_id))
    os.makedirs(chemin, exist_ok=True)
    return chemin

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "connexion"
login_manager.login_message = "Connecte-toi pour accéder à cette page."
login_manager.login_message_category = "info"


@login_manager.user_loader
def charger_utilisateur(user_id):
    return db.session.get(Utilisateur, int(user_id))


def normaliser_telephone(tel):
    """Garde uniquement les chiffres et le + initial, pour comparer proprement."""
    tel = tel.strip()
    return re.sub(r"[^\d+]", "", tel)


PALETTE_UTILISATEURS = [
    "#B7472A", "#185FA5", "#3B6D11", "#8C4FA0",
    "#C77B1F", "#1F8C7A", "#A32D5C", "#4A5560",
]


def couleur_utilisateur(utilisateur_id):
    if not utilisateur_id:
        return PALETTE_UTILISATEURS[0]
    return PALETTE_UTILISATEURS[utilisateur_id % len(PALETTE_UTILISATEURS)]


app.jinja_env.globals["couleur_utilisateur"] = couleur_utilisateur


# ============================================================
#  AUTHENTIFICATION
# ============================================================

@app.route("/inscription", methods=["GET", "POST"])
def inscription():
    if current_user.is_authenticated:
        return redirect(url_for("tableau_de_bord"))

    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        telephone = normaliser_telephone(request.form.get("telephone", ""))
        mot_de_passe = request.form.get("mot_de_passe", "")
        mot_de_passe2 = request.form.get("mot_de_passe2", "")

        erreurs = []
        if not nom:
            erreurs.append("Le nom est obligatoire.")
        if not telephone or len(telephone) < 8:
            erreurs.append("Numéro de téléphone invalide.")
        if len(mot_de_passe) < 4:
            erreurs.append("Le mot de passe doit faire au moins 4 caractères.")
        if mot_de_passe != mot_de_passe2:
            erreurs.append("Les deux mots de passe ne correspondent pas.")
        if telephone and Utilisateur.query.filter_by(telephone=telephone).first():
            erreurs.append("Ce numéro de téléphone est déjà utilisé.")

        if erreurs:
            for e in erreurs:
                flash(e, "erreur")
            return render_template("auth/inscription.html", nom=nom, telephone=telephone)

        utilisateur = Utilisateur(nom=nom, telephone=telephone)
        utilisateur.set_mot_de_passe(mot_de_passe)
        db.session.add(utilisateur)
        db.session.commit()

        login_user(utilisateur)
        flash(f"Bienvenue {nom} !", "succes")
        return redirect(url_for("tableau_de_bord"))

    return render_template("auth/inscription.html")


@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    if current_user.is_authenticated:
        return redirect(url_for("tableau_de_bord"))

    if request.method == "POST":
        telephone = normaliser_telephone(request.form.get("telephone", ""))
        mot_de_passe = request.form.get("mot_de_passe", "")

        utilisateur = Utilisateur.query.filter_by(telephone=telephone).first()
        if utilisateur and utilisateur.verifier_mot_de_passe(mot_de_passe):
            login_user(utilisateur, remember=True)
            suivant = request.args.get("next")
            return redirect(suivant or url_for("tableau_de_bord"))

        flash("Numéro ou mot de passe incorrect.", "erreur")
        return render_template("auth/connexion.html", telephone=telephone)

    return render_template("auth/connexion.html")


@app.route("/deconnexion")
@login_required
def deconnexion():
    logout_user()
    flash("Déconnecté.", "succes")
    return redirect(url_for("connexion"))


# ============================================================
#  TABLEAU DE BORD
# ============================================================

@app.route("/")
@login_required
def tableau_de_bord():
    mes_sessions_chef = (
        SessionTerrain.query.filter_by(chef_id=current_user.id)
        .order_by(SessionTerrain.date_sortie.desc()).all()
    )
    participations = (
        Participation.query.filter_by(utilisateur_id=current_user.id).all()
    )
    sessions_membre = [
        p.session for p in participations if p.session.chef_id != current_user.id
    ]
    sessions_membre.sort(key=lambda s: s.date_sortie, reverse=True)

    return render_template(
        "sessions/tableau_de_bord.html",
        sessions_chef=mes_sessions_chef,
        sessions_membre=sessions_membre,
    )


# ============================================================
#  SESSIONS TERRAIN
# ============================================================

@app.route("/session/nouvelle", methods=["GET", "POST"])
@login_required
def nouvelle_session():
    if request.method == "POST":
        nom = request.form.get("nom", "").strip()
        date_sortie = request.form.get("date_sortie", "").strip()

        if not nom or not date_sortie:
            flash("Le nom de la sortie et la date sont obligatoires.", "erreur")
            return render_template("sessions/nouvelle.html", nom=nom, date_sortie=date_sortie)

        session_terrain = SessionTerrain(
            code=SessionTerrain.generer_code_unique(),
            nom=nom,
            date_sortie=date_sortie,
            chef_id=current_user.id,
        )
        db.session.add(session_terrain)
        db.session.flush()

        participation = Participation(session_id=session_terrain.id, utilisateur_id=current_user.id)
        db.session.add(participation)
        db.session.commit()

        flash(f"Session créée — code : {session_terrain.code}", "succes")
        return redirect(url_for("voir_session", code=session_terrain.code))

    return render_template("sessions/nouvelle.html")


@app.route("/session/rejoindre", methods=["GET", "POST"])
@login_required
def rejoindre_session():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        if not code.startswith("GT-"):
            code = "GT-" + code.replace("GT-", "")

        session_terrain = SessionTerrain.query.filter_by(code=code).first()
        if not session_terrain:
            flash("Aucune session trouvée avec ce code.", "erreur")
            return render_template("sessions/rejoindre.html", code=code)

        deja_membre = Participation.query.filter_by(
            session_id=session_terrain.id, utilisateur_id=current_user.id
        ).first()
        if not deja_membre:
            participation = Participation(session_id=session_terrain.id, utilisateur_id=current_user.id)
            db.session.add(participation)
            db.session.commit()
            flash(f"Tu as rejoint « {session_terrain.nom} ».", "succes")

        return redirect(url_for("voir_session", code=session_terrain.code))

    return render_template("sessions/rejoindre.html")


def _charger_session_ou_404(code):
    session_terrain = SessionTerrain.query.filter_by(code=code).first()
    if not session_terrain:
        abort(404)
    est_membre = any(p.utilisateur_id == current_user.id for p in session_terrain.participations)
    if not est_membre:
        abort(403)
    return session_terrain


@app.route("/session/<code>")
@login_required
def voir_session(code):
    session_terrain = _charger_session_ou_404(code)
    est_chef = session_terrain.est_chef(current_user)
    return render_template(
        "sessions/detail.html",
        session_terrain=session_terrain,
        est_chef=est_chef,
    )


@app.route("/session/<code>/resume", methods=["POST"])
@login_required
def modifier_resume(code):
    session_terrain = _charger_session_ou_404(code)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut modifier le résumé et la conclusion.", "erreur")
        return redirect(url_for("voir_session", code=code))

    session_terrain.resume_activites = request.form.get("resume_activites", "").strip()
    session_terrain.commentaire_final = request.form.get("commentaire_final", "").strip()
    db.session.commit()

    flash("Résumé et conclusion enregistrés.", "succes")
    return redirect(url_for("voir_session", code=code) + "#resume")


@app.route("/session/<code>/position/nouvelle", methods=["POST"])
@login_required
def ajouter_position(code):
    session_terrain = _charger_session_ou_404(code)
    ville = request.form.get("ville", "").strip()
    longitude = request.form.get("longitude", "").strip()
    latitude = request.form.get("latitude", "").strip()
    altitude = request.form.get("altitude", "").strip()

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut ajouter une position.", "erreur")
        return redirect(url_for("voir_session", code=code))

    ordre = len(session_terrain.positions)
    position = Position(
        session_id=session_terrain.id,
        ville=ville,
        longitude=longitude,
        latitude=latitude,
        altitude=altitude,
        ordre=ordre,
    )
    db.session.add(position)
    db.session.commit()

    flash(f"Position « {ville or 'sans nom'} » ajoutée.", "succes")
    return redirect(url_for("voir_session", code=code))


def _charger_position_ou_404(session_terrain, position_id):
    position = db.session.get(Position, position_id)
    if not position or position.session_id != session_terrain.id:
        abort(404)
    return position


def _charger_affleurement_ou_404(session_terrain, affleurement_id):
    affleurement = db.session.get(Affleurement, affleurement_id)
    if not affleurement or affleurement.position.session_id != session_terrain.id:
        abort(404)
    return affleurement


# ============================================================
#  POSITIONS — détail & affleurements
# ============================================================

@app.route("/session/<code>/position/<int:position_id>")
@login_required
def voir_position(code, position_id):
    session_terrain = _charger_session_ou_404(code)
    position = _charger_position_ou_404(session_terrain, position_id)
    est_chef = session_terrain.est_chef(current_user)
    return render_template(
        "sessions/position.html",
        session_terrain=session_terrain,
        position=position,
        est_chef=est_chef,
    )


@app.route("/session/<code>/position/<int:position_id>/affleurement/nouveau", methods=["POST"])
@login_required
def ajouter_affleurement(code, position_id):
    session_terrain = _charger_session_ou_404(code)
    position = _charger_position_ou_404(session_terrain, position_id)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut ajouter un affleurement.", "erreur")
        return redirect(url_for("voir_position", code=code, position_id=position_id))

    nom_figure = request.form.get("nom_figure", "").strip()
    filename = ""
    fichier = request.files.get("fichier_photo")
    if fichier and fichier.filename and extension_autorisee(fichier.filename):
        nom_propre = secure_filename(fichier.filename)
        filename = f"{uuid.uuid4().hex[:8]}_{nom_propre}"
        fichier.save(os.path.join(dossier_session(session_terrain.id), filename))

    ordre = len(position.affleurements)
    affleurement = Affleurement(
        position_id=position.id,
        filename=filename,
        nom_figure=nom_figure or f"Affleurement {ordre + 1}",
        ordre=ordre,
    )
    db.session.add(affleurement)
    db.session.commit()

    flash("Affleurement ajouté — l'équipe peut maintenant proposer ses observations.", "succes")
    return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement.id))


# ============================================================
#  AFFLEUREMENT — discussion, propositions, validation
# ============================================================

@app.route("/session/<code>/affleurement/<int:affleurement_id>")
@login_required
def voir_affleurement(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)
    est_chef = session_terrain.est_chef(current_user)

    ma_proposition = Proposition.query.filter_by(
        affleurement_id=affleurement.id, utilisateur_id=current_user.id
    ).order_by(Proposition.cree_le.desc()).first()

    return render_template(
        "sessions/affleurement.html",
        session_terrain=session_terrain,
        position=affleurement.position,
        affleurement=affleurement,
        est_chef=est_chef,
        ma_proposition=ma_proposition,
    )


@app.route("/session/<code>/affleurement/<int:affleurement_id>/message", methods=["POST"])
@login_required
def envoyer_message(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    texte = request.form.get("texte", "").strip()
    if texte:
        message = Message(
            session_id=session_terrain.id,
            affleurement_id=affleurement.id,
            utilisateur_id=current_user.id,
            texte=texte,
        )
        db.session.add(message)
        db.session.commit()

    return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id) + "#discussion")


@app.route("/session/<code>/affleurement/<int:affleurement_id>/messages")
@login_required
def messages_json(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    apres_id = request.args.get("apres", 0, type=int)
    messages = (
        Message.query.filter(
            Message.affleurement_id == affleurement.id, Message.id > apres_id
        ).order_by(Message.id.asc()).all()
    )

    resultat = [{
        "id": m.id,
        "nom": m.utilisateur.nom,
        "initiale": m.utilisateur.nom[0].upper(),
        "couleur": couleur_utilisateur(m.utilisateur_id),
        "est_chef": m.utilisateur_id == session_terrain.chef_id,
        "est_moi": m.utilisateur_id == current_user.id,
        "texte": m.texte,
        "heure": m.cree_le.strftime("%H:%M"),
    } for m in messages]

    return jsonify(resultat)


@app.route("/session/<code>/affleurement/<int:affleurement_id>/proposer", methods=["POST"])
@login_required
def proposer_observation(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    if affleurement.valide:
        flash("Cet affleurement est déjà validé — plus de propositions possibles.", "erreur")
        return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id))

    proposition = Proposition(
        affleurement_id=affleurement.id,
        utilisateur_id=current_user.id,
        roche=request.form.get("roche", "").strip(),
        mineraux=request.form.get("mineraux", "").strip(),
        faille_nom=request.form.get("faille_nom", "").strip(),
        faille_direction=request.form.get("faille_direction", "").strip(),
        faille_pendage=request.form.get("faille_pendage", "").strip(),
        commentaire=request.form.get("commentaire", "").strip(),
    )
    db.session.add(proposition)
    db.session.commit()

    flash("Ta proposition a été envoyée au chef.", "succes")
    return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id))


@app.route("/session/<code>/affleurement/<int:affleurement_id>/valider", methods=["POST"])
@login_required
def valider_affleurement(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut valider un affleurement.", "erreur")
        return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id))

    affleurement.nom_figure = request.form.get("nom_figure", "").strip() or affleurement.nom_figure
    affleurement.roche = request.form.get("roche", "").strip()
    affleurement.mineraux = request.form.get("mineraux", "").strip()
    affleurement.commentaire = request.form.get("commentaire", "").strip()

    # Supprime les anciennes failles et reconstruit la liste depuis le formulaire
    for f in list(affleurement.failles):
        db.session.delete(f)

    cles = list(request.form.keys())
    indices = sorted({
        int(re.match(r"^faille_nom_(\d+)$", c).group(1))
        for c in cles if re.match(r"^faille_nom_(\d+)$", c)
    })
    for i in indices:
        nom = request.form.get(f"faille_nom_{i}", "").strip()
        direction = request.form.get(f"faille_direction_{i}", "").strip()
        pendage = request.form.get(f"faille_pendage_{i}", "").strip()
        if nom or direction or pendage:
            db.session.add(Faille(
                affleurement_id=affleurement.id, nom=nom, direction=direction, pendage=pendage
            ))

    affleurement.valide = True
    affleurement.valide_par_id = current_user.id
    db.session.commit()

    flash("Affleurement validé et verrouillé. ✅", "succes")
    return redirect(url_for("voir_position", code=code, position_id=affleurement.position_id))


@app.route("/session/<code>/affleurement/<int:affleurement_id>/devalider", methods=["POST"])
@login_required
def devalider_affleurement(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut rouvrir un affleurement.", "erreur")
        return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id))

    affleurement.valide = False
    affleurement.valide_par_id = None
    db.session.commit()

    flash("Affleurement rouvert — l'équipe peut de nouveau proposer.", "succes")
    return redirect(url_for("voir_affleurement", code=code, affleurement_id=affleurement_id))


@app.route("/session/<code>/affleurement/<int:affleurement_id>/croquis", methods=["POST"])
@login_required
def enregistrer_croquis(code, affleurement_id):
    session_terrain = _charger_session_ou_404(code)
    affleurement = _charger_affleurement_ou_404(session_terrain, affleurement_id)

    if not session_terrain.est_chef(current_user):
        return jsonify({"ok": False, "erreur": "Seul le chef peut enregistrer le croquis."}), 403

    if affleurement.valide:
        return jsonify({"ok": False, "erreur": "Affleurement déjà validé — rouvre-le pour modifier le croquis."}), 400

    image_data = request.form.get("image_data", "")
    if not image_data.startswith("data:image/png;base64,"):
        return jsonify({"ok": False, "erreur": "Format d'image invalide."}), 400

    try:
        donnees_brutes = base64.b64decode(image_data.split(",", 1)[1])
    except Exception:
        return jsonify({"ok": False, "erreur": "Impossible de décoder l'image."}), 400

    filename = f"croquis_{affleurement.id}_{uuid.uuid4().hex[:6]}.png"
    chemin = os.path.join(dossier_session(session_terrain.id), filename)
    with open(chemin, "wb") as f:
        f.write(donnees_brutes)

    # Supprime l'ancien croquis du disque s'il existe
    if affleurement.croquis_filename:
        ancien = os.path.join(dossier_session(session_terrain.id), affleurement.croquis_filename)
        if os.path.exists(ancien):
            try:
                os.remove(ancien)
            except OSError:
                pass

    affleurement.croquis_filename = filename
    db.session.commit()

    return jsonify({
        "ok": True,
        "url": url_for("static", filename=f"uploads/{session_terrain.id}/{filename}")
    })


# ============================================================
#  EXPORTS — Word & Excel (chef uniquement)
# ============================================================

@app.route("/session/<code>/export")
@login_required
def exporter_session_word(code):
    session_terrain = _charger_session_ou_404(code)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut générer le rapport.", "erreur")
        return redirect(url_for("voir_session", code=code))

    dossier_uploads = dossier_session(session_terrain.id)
    nom_fichier = secure_filename(f"Rapport_{session_terrain.nom}_{session_terrain.date_sortie}.docx")
    chemin_sortie = os.path.join(RAPPORTS_DIR, nom_fichier)

    generer_rapport_docx(session_terrain, dossier_uploads, chemin_sortie)

    return send_file(chemin_sortie, as_attachment=True, download_name=nom_fichier)


@app.route("/session/<code>/export-excel")
@login_required
def exporter_session_excel(code):
    session_terrain = _charger_session_ou_404(code)

    if not session_terrain.est_chef(current_user):
        flash("Seul le chef peut exporter les données.", "erreur")
        return redirect(url_for("voir_session", code=code))

    nom_fichier = secure_filename(f"Donnees_{session_terrain.nom}_{session_terrain.date_sortie}.xlsx")
    chemin_sortie = os.path.join(RAPPORTS_DIR, nom_fichier)

    generer_export_excel(session_terrain, chemin_sortie)

    return send_file(chemin_sortie, as_attachment=True, download_name=nom_fichier)


# ============================================================
#  STATISTIQUES & RECHERCHE
# ============================================================

def _mes_sessions(utilisateur):
    """Toutes les sessions auxquelles l'utilisateur a accès (chef ou membre)."""
    participations = Participation.query.filter_by(utilisateur_id=utilisateur.id).all()
    return [p.session for p in participations]


def _parser_coord_decimale(valeur):
    """Convertit une coordonnée en float si elle est au format décimal simple
    (ex. '-4.27' ou '6.553421'). Renvoie None pour les formats DMS non gérés."""
    if not valeur:
        return None
    try:
        return float(valeur.strip())
    except (ValueError, AttributeError):
        return None


@app.route("/statistiques")
@login_required
def statistiques():
    sessions = _mes_sessions(current_user)

    nb_sorties = len(sessions)
    nb_positions = sum(len(s.positions) for s in sessions)

    toutes_roches = []
    affleurements_valides = 0
    points_carte = []

    for s in sessions:
        for pos in s.positions:
            lat = _parser_coord_decimale(pos.latitude)
            lng = _parser_coord_decimale(pos.longitude)
            if lat is not None and lng is not None:
                points_carte.append({
                    "lat": lat, "lng": lng,
                    "ville": pos.ville or "Position sans nom",
                    "session": s.nom,
                })
            for aff in pos.affleurements:
                if aff.valide:
                    affleurements_valides += 1
                    if aff.roche:
                        toutes_roches.append(aff.roche.strip().capitalize())

    compteur_roches = {}
    for roche in toutes_roches:
        compteur_roches[roche] = compteur_roches.get(roche, 0) + 1
    top_roches = sorted(compteur_roches.items(), key=lambda x: x[1], reverse=True)[:8]
    total_roches = sum(compteur_roches.values()) or 1

    return render_template(
        "sessions/statistiques.html",
        nb_sorties=nb_sorties,
        nb_positions=nb_positions,
        affleurements_valides=affleurements_valides,
        top_roches=top_roches,
        total_roches=total_roches,
        points_carte=points_carte,
    )


@app.route("/recherche")
@login_required
def recherche():
    ville = request.args.get("ville", "").strip()
    roche = request.args.get("roche", "").strip()
    date_debut = request.args.get("date_debut", "").strip()
    date_fin = request.args.get("date_fin", "").strip()
    a_cherche = bool(ville or roche or date_debut or date_fin)

    sessions = _mes_sessions(current_user)
    resultats = []

    for s in sessions:
        if date_debut and s.date_sortie < date_debut:
            continue
        if date_fin and s.date_sortie > date_fin:
            continue

        villes_session = [p.ville or "" for p in s.positions]
        roches_session = [
            aff.roche or "" for p in s.positions for aff in p.affleurements if aff.valide
        ]

        if ville and not any(ville.lower() in v.lower() for v in villes_session):
            continue
        if roche and not any(roche.lower() in r.lower() for r in roches_session):
            continue

        resultats.append(s)

    resultats.sort(key=lambda s: s.date_sortie, reverse=True)

    return render_template(
        "sessions/recherche.html",
        resultats=resultats,
        a_cherche=a_cherche,
        ville=ville, roche=roche, date_debut=date_debut, date_fin=date_fin,
    )


# ============================================================
#  INITIALISATION DE LA BASE DE DONNÉES
# ============================================================

with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5001)
