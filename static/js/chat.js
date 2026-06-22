// GéoTerrain v2 — Chat par affleurement : récupère les nouveaux messages
// par sondage périodique (polling) et envoie les messages via fetch pour
// un ressenti instantané, sans recharger toute la page.

(function () {
  var INTERVALLE_MS = 3000;

  function echapperHtml(texte) {
    var div = document.createElement("div");
    div.textContent = texte;
    return div.innerHTML;
  }

  function construireBulle(msg, monId) {
    var estMoi = String(msg.est_moi);
    var ligne = document.createElement("div");
    ligne.className = "bulle-ligne" + (msg.est_moi ? " bulle-ligne-moi" : "");
    ligne.dataset.id = msg.id;

    var avatarHtml = "";
    if (!msg.est_moi) {
      avatarHtml = '<span class="bulle-avatar" style="background:' + msg.couleur + ';">' + msg.initiale + "</span>";
    }

    var couronne = msg.est_chef ? " 👑" : "";

    ligne.innerHTML =
      avatarHtml +
      '<div>' +
        '<div class="bulle-nom">' + echapperHtml(msg.nom) + couronne + " · " + msg.heure + "</div>" +
        '<div class="bulle-texte" style="background:' + msg.couleur + ';">' + echapperHtml(msg.texte) + "</div>" +
      "</div>";

    return ligne;
  }

  function init() {
    var conteneur = document.getElementById("discussion-liste");
    var form = document.getElementById("form-discussion");
    var champ = document.getElementById("champ-message");
    if (!conteneur || !form || !champ) return;

    var scriptTag = document.querySelector('script[src*="chat.js"]');
    var monId = scriptTag ? parseInt(scriptTag.dataset.monId, 10) : null;
    var messagesUrl = conteneur.dataset.messagesUrl;

    function derniereId() {
      return parseInt(conteneur.dataset.derniereId || "0", 10);
    }

    function scrollVersLeBas() {
      conteneur.scrollTop = conteneur.scrollHeight;
    }

    function recupererNouveaux() {
      fetch(messagesUrl + "?apres=" + derniereId())
        .then(function (r) { return r.json(); })
        .then(function (messages) {
          if (!messages.length) return;

          var videPlaceholder = document.getElementById("discussion-vide");
          if (videPlaceholder) videPlaceholder.remove();

          messages.forEach(function (msg) {
            conteneur.appendChild(construireBulle(msg, monId));
            conteneur.dataset.derniereId = msg.id;
          });
          scrollVersLeBas();
        })
        .catch(function () { /* silencieux : on retentera au prochain sondage */ });
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var texte = champ.value.trim();
      if (!texte) return;

      var bouton = document.getElementById("bouton-envoyer-message");
      if (bouton) bouton.disabled = true;
      champ.disabled = true;

      var donnees = new FormData();
      donnees.append("texte", texte);

      fetch(form.action, { method: "POST", body: donnees })
        .then(function () {
          champ.value = "";
          recupererNouveaux();
        })
        .catch(function () {
          alert("Message non envoyé — vérifie ta connexion et réessaie.");
        })
        .finally(function () {
          if (bouton) bouton.disabled = false;
          champ.disabled = false;
          champ.focus();
        });
    });

    scrollVersLeBas();
    setInterval(recupererNouveaux, INTERVALLE_MS);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
