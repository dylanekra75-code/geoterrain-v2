# -*- coding: utf-8 -*-
"""
Modèles de base de données pour GéoTerrain v2.

Architecture :
- Utilisateur     : un compte (peut être chef d'une session et membre d'une autre)
- SessionTerrain  : une sortie collaborative (= une journée), identifiée par un code
- Participation   : lie un utilisateur à une session, avec un rôle (chef / membre)
- Position        : une position géographique visitée pendant la session
- Affleurement    : une photo + ses observations validées (au sein d'une position)
- Faille          : un relevé structural (peut y en avoir plusieurs par affleurement)
- Proposition     : une observation proposée par un membre, en attente de validation
- Message         : un message de discussion (chat général ou par affleurement)
"""
import random
import string
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def generer_code_session():
    """Génère un code court et lisible du type GT-X7K2."""
    caracteres = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    suffixe = "".join(random.choices(caracteres, k=4))
    return f"GT-{suffixe}"


class Utilisateur(UserMixin, db.Model):
    __tablename__ = "utilisateurs"

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(80), nullable=False)
    telephone = db.Column(db.String(30), unique=True, nullable=False)
    mot_de_passe_hash = db.Column(db.String(255), nullable=False)
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    def set_mot_de_passe(self, mot_de_passe):
        self.mot_de_passe_hash = generate_password_hash(mot_de_passe)

    def verifier_mot_de_passe(self, mot_de_passe):
        return check_password_hash(self.mot_de_passe_hash, mot_de_passe)


class SessionTerrain(db.Model):
    __tablename__ = "sessions_terrain"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    nom = db.Column(db.String(120), nullable=False)
    date_sortie = db.Column(db.String(20), nullable=False)
    resume_activites = db.Column(db.Text, default="")
    commentaire_final = db.Column(db.Text, default="")
    statut = db.Column(db.String(20), default="ouverte")  # ouverte / cloturee
    chef_id = db.Column(db.Integer, db.ForeignKey("utilisateurs.id"), nullable=False)
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    chef = db.relationship("Utilisateur", foreign_keys=[chef_id])
    participations = db.relationship("Participation", backref="session", cascade="all, delete-orphan")
    positions = db.relationship("Position", backref="session", cascade="all, delete-orphan",
                                 order_by="Position.ordre")
    messages = db.relationship("Message", backref="session", cascade="all, delete-orphan",
                                order_by="Message.cree_le")

    @staticmethod
    def generer_code_unique():
        for _ in range(20):
            code = generer_code_session()
            if not SessionTerrain.query.filter_by(code=code).first():
                return code
        raise RuntimeError("Impossible de générer un code unique")

    def est_chef(self, utilisateur):
        return utilisateur and utilisateur.id == self.chef_id

    def membres(self):
        return [p.utilisateur for p in self.participations]


class Participation(db.Model):
    __tablename__ = "participations"
    __table_args__ = (db.UniqueConstraint("session_id", "utilisateur_id"),)

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions_terrain.id"), nullable=False)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey("utilisateurs.id"), nullable=False)
    rejoint_le = db.Column(db.DateTime, default=datetime.utcnow)

    utilisateur = db.relationship("Utilisateur")


class Position(db.Model):
    __tablename__ = "positions"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions_terrain.id"), nullable=False)
    ville = db.Column(db.String(120), default="")
    longitude = db.Column(db.String(40), default="")
    latitude = db.Column(db.String(40), default="")
    altitude = db.Column(db.String(40), default="")
    commentaire = db.Column(db.Text, default="")
    ordre = db.Column(db.Integer, default=0)
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    affleurements = db.relationship("Affleurement", backref="position", cascade="all, delete-orphan",
                                     order_by="Affleurement.ordre")


class Affleurement(db.Model):
    __tablename__ = "affleurements"

    id = db.Column(db.Integer, primary_key=True)
    position_id = db.Column(db.Integer, db.ForeignKey("positions.id"), nullable=False)
    filename = db.Column(db.String(255), default="")
    nom_figure = db.Column(db.String(200), default="")
    roche = db.Column(db.String(120), default="")
    mineraux = db.Column(db.String(255), default="")
    croquis_filename = db.Column(db.String(255), default="")
    commentaire = db.Column(db.Text, default="")
    valide = db.Column(db.Boolean, default=False)
    valide_par_id = db.Column(db.Integer, db.ForeignKey("utilisateurs.id"), nullable=True)
    ordre = db.Column(db.Integer, default=0)
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    valide_par = db.relationship("Utilisateur", foreign_keys=[valide_par_id])
    failles = db.relationship("Faille", backref="affleurement", cascade="all, delete-orphan")
    propositions = db.relationship("Proposition", backref="affleurement", cascade="all, delete-orphan",
                                    order_by="Proposition.cree_le")
    messages = db.relationship("Message", backref="affleurement", cascade="all, delete-orphan",
                                order_by="Message.cree_le")


class Faille(db.Model):
    __tablename__ = "failles"

    id = db.Column(db.Integer, primary_key=True)
    affleurement_id = db.Column(db.Integer, db.ForeignKey("affleurements.id"), nullable=False)
    nom = db.Column(db.String(80), default="")
    direction = db.Column(db.String(40), default="")
    pendage = db.Column(db.String(40), default="")


class Proposition(db.Model):
    """Une observation proposée par un membre, en attente de validation par le chef."""
    __tablename__ = "propositions"

    id = db.Column(db.Integer, primary_key=True)
    affleurement_id = db.Column(db.Integer, db.ForeignKey("affleurements.id"), nullable=False)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey("utilisateurs.id"), nullable=False)
    roche = db.Column(db.String(120), default="")
    mineraux = db.Column(db.String(255), default="")
    faille_nom = db.Column(db.String(80), default="")
    faille_direction = db.Column(db.String(40), default="")
    faille_pendage = db.Column(db.String(40), default="")
    commentaire = db.Column(db.Text, default="")
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    utilisateur = db.relationship("Utilisateur")


class Message(db.Model):
    """Message de discussion. Si affleurement_id est NULL -> chat général de la session."""
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions_terrain.id"), nullable=False)
    affleurement_id = db.Column(db.Integer, db.ForeignKey("affleurements.id"), nullable=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey("utilisateurs.id"), nullable=False)
    texte = db.Column(db.Text, nullable=False)
    cree_le = db.Column(db.DateTime, default=datetime.utcnow)

    utilisateur = db.relationship("Utilisateur")
