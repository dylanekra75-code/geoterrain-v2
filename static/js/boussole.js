// GéoTerrain v2 — Boussole : lit le capteur d'orientation du téléphone
// pour remplir automatiquement un champ "direction" au format N070°.

function activerBoussole(inputId, statutId) {
  var champ = document.getElementById(inputId);
  var statut = statutId ? document.getElementById(statutId) : null;

  function afficherStatut(texte) {
    if (statut) { statut.style.display = "block"; statut.textContent = texte; }
  }

  function formatDirection(angle) {
    var a = Math.round(angle) % 360;
    if (a < 0) a += 360;
    return "N" + String(a).padStart(3, "0") + "°";
  }

  function gererOrientation(event) {
    var heading = null;
    if (typeof event.webkitCompassHeading === "number") {
      // iOS — déjà une direction compas (0 = Nord, sens horaire)
      heading = event.webkitCompassHeading;
    } else if (event.alpha !== null && event.alpha !== undefined) {
      // Android — alpha augmente dans le sens anti-horaire depuis le Nord
      heading = 360 - event.alpha;
    }

    if (heading !== null) {
      champ.value = formatDirection(heading);
      afficherStatut("🧭 Direction captée : " + champ.value + " — vérifie et ajuste si besoin.");
    } else {
      afficherStatut("⚠️ Capteur boussole indisponible sur cet appareil.");
    }

    window.removeEventListener("deviceorientation", gererOrientation, true);
    window.removeEventListener("deviceorientationabsolute", gererOrientation, true);
  }

  function demarrerEcoute() {
    afficherStatut("📡 Oriente le téléphone vers la faille, mesure en cours...");
    window.addEventListener("deviceorientationabsolute", gererOrientation, true);
    window.addEventListener("deviceorientation", gererOrientation, true);
    // Si rien ne répond après 2.5s, on informe l'utilisateur
    setTimeout(function () {
      window.removeEventListener("deviceorientation", gererOrientation, true);
      window.removeEventListener("deviceorientationabsolute", gererOrientation, true);
    }, 2500);
  }

  if (typeof DeviceOrientationEvent === "undefined") {
    afficherStatut("⚠️ Boussole non supportée sur cet appareil/navigateur. Entre la direction manuellement.");
    return;
  }

  // iOS 13+ exige une autorisation explicite déclenchée par un clic
  if (typeof DeviceOrientationEvent.requestPermission === "function") {
    DeviceOrientationEvent.requestPermission()
      .then(function (reponse) {
        if (reponse === "granted") {
          demarrerEcoute();
        } else {
          afficherStatut("⚠️ Autorisation refusée. Entre la direction manuellement.");
        }
      })
      .catch(function () {
        afficherStatut("⚠️ Impossible d'accéder à la boussole. Entre la direction manuellement.");
      });
  } else {
    demarrerEcoute();
  }
}
