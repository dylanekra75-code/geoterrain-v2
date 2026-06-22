// GéoTerrain v2 — Outil de croquis tactile avec motifs géologiques.
// Auto-initialisé si un élément #croquis-canvas est présent sur la page.

(function () {
  var cv, ctx;
  var tool = "crayon";
  var color = "#1a1a1a";
  var strokeW = 2;
  var drawing = false;
  var sx, sy, snap;
  var hist = [];
  var activeMotif = "granite";
  var saveUrl = "";

  var MOTIFS = [
    { id: "granite", label: "Granite", draw: function (c, s) {
        c.font = "bold " + (s * 1.4) + "px sans-serif";
        c.fillText("+", 2, s + 2); c.fillText("+", s + 4, s * 2 + 2); c.fillText("+", 0, s * 2 + s + 2);
    }},
    { id: "schiste", label: "Schiste", draw: function (c, s) {
        for (var i = 2; i < s * 3; i += s / 1.5) { c.beginPath(); c.moveTo(0, i); c.lineTo(s * 3, i); c.stroke(); }
    }},
    { id: "calcaire", label: "Calcaire", draw: function (c, s) {
        c.beginPath(); c.rect(1, 1, s * 2 - 2, s - 2); c.stroke();
        c.beginPath(); c.rect(s + 1, s + 1, s * 2 - 2, s - 2); c.stroke();
    }},
    { id: "gres", label: "Grès", draw: function (c, s) {
        for (var i = 2; i < s * 3; i += s / 1.5) {
          c.beginPath(); c.moveTo(0, i);
          for (var x = 0; x < s * 3; x += 4) c.quadraticCurveTo(x + 2, i - 3, x + 4, i);
          c.stroke();
        }
    }},
    { id: "basalte", label: "Basalte", draw: function (c, s) {
        for (var r = 0; r < 3; r++) for (var col = 0; col < 3; col++) {
          c.beginPath(); c.rect(col * s + 2, r * s + 2, s - 4, s - 4); c.fill();
        }
    }},
    { id: "quartzite", label: "Quartzite", draw: function (c, s) {
        for (var i = -s * 2; i < s * 4; i += s / 1.2) {
          c.beginPath(); c.moveTo(i, 0); c.lineTo(i + s * 3, s * 3); c.stroke();
        }
    }},
    { id: "gneiss", label: "Gneiss", draw: function (c, s) {
        for (var i = 2; i < s * 3; i += s / 1.5) {
          c.beginPath(); c.moveTo(0, i);
          for (var x = 0; x < s * 3; x += 6) c.quadraticCurveTo(x + 3, i - 6, x + 6, i);
          c.stroke();
        }
    }},
    { id: "alluvions", label: "Alluvions", draw: function (c, s) {
        for (var r = 0; r < 3; r++) for (var cc = 0; cc < 3; cc++) {
          c.beginPath(); c.arc(cc * s + s / 2, r * s + s / 2, s / 4, 0, Math.PI * 2); c.fill();
        }
    }}
  ];

  function makePattern(motif, col) {
    var sz = 16;
    var oc = document.createElement("canvas");
    oc.width = sz * 3; oc.height = sz * 3;
    var octx = oc.getContext("2d");
    octx.strokeStyle = col; octx.fillStyle = col; octx.lineWidth = 1;
    motif.draw(octx, sz);
    return ctx.createPattern(oc, "repeat");
  }

  function getPos(e) {
    var r = cv.getBoundingClientRect();
    var scx = cv.width / r.width, scy = cv.height / r.height;
    var clientX = e.touches ? e.touches[0].clientX : e.clientX;
    var clientY = e.touches ? e.touches[0].clientY : e.clientY;
    return { x: (clientX - r.left) * scx, y: (clientY - r.top) * scy };
  }

  function saveHist() {
    hist.push(ctx.getImageData(0, 0, cv.width, cv.height));
    if (hist.length > 40) hist.shift();
  }

  function setTool(t) {
    tool = t;
    var boutons = document.querySelectorAll(".croquis-outil-tool");
    for (var i = 0; i < boutons.length; i++) {
      boutons[i].classList.toggle("actif", boutons[i].dataset.tool === t);
    }
    var panneauMotif = document.getElementById("croquis-panneau-motif");
    if (panneauMotif) panneauMotif.style.display = (t === "rect") ? "flex" : "none";
    cv.style.cursor = (t === "texte") ? "text" : "crosshair";
  }

  function setColor(c) {
    color = c;
    var puces = document.querySelectorAll(".croquis-couleur");
    for (var i = 0; i < puces.length; i++) {
      puces[i].classList.toggle("actif", puces[i].dataset.couleur === c);
    }
  }

  function setMotif(id, btn) {
    activeMotif = id;
    var boutons = document.querySelectorAll(".croquis-outil-motif");
    for (var i = 0; i < boutons.length; i++) boutons[i].classList.remove("actif");
    if (btn) btn.classList.add("actif");
  }

  function drawArrow(x1, y1, x2, y2) {
    var hl = Math.max(10, strokeW * 4);
    var angle = Math.atan2(y2 - y1, x2 - x1);
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    ctx.beginPath(); ctx.fillStyle = color;
    ctx.moveTo(x2, y2);
    ctx.lineTo(x2 - hl * Math.cos(angle - Math.PI / 6), y2 - hl * Math.sin(angle - Math.PI / 6));
    ctx.lineTo(x2 - hl * Math.cos(angle + Math.PI / 6), y2 - hl * Math.sin(angle + Math.PI / 6));
    ctx.closePath(); ctx.fill();
  }

  function onDown(e) {
    if (tool === "texte") {
      var p = getPos(e);
      var txt = prompt("Texte à ajouter :");
      if (txt) {
        saveHist();
        ctx.font = "bold " + (strokeW * 4 + 10) + "px sans-serif";
        ctx.fillStyle = color;
        ctx.fillText(txt, p.x, p.y);
      }
      return;
    }
    drawing = true;
    var pos = getPos(e);
    sx = pos.x; sy = pos.y;
    saveHist();
    snap = ctx.getImageData(0, 0, cv.width, cv.height);
    if (tool === "crayon") {
      ctx.beginPath(); ctx.moveTo(sx, sy);
      ctx.strokeStyle = color; ctx.lineWidth = strokeW;
      ctx.lineCap = "round"; ctx.lineJoin = "round";
    }
  }

  function onMove(e) {
    if (!drawing) return;
    var p = getPos(e);
    if (tool === "crayon") {
      ctx.lineTo(p.x, p.y); ctx.stroke();
    } else {
      ctx.putImageData(snap, 0, 0);
      ctx.strokeStyle = color; ctx.lineWidth = strokeW; ctx.lineCap = "round";
      if (tool === "ligne") {
        ctx.beginPath(); ctx.moveTo(sx, sy); ctx.lineTo(p.x, p.y); ctx.stroke();
      } else if (tool === "fleche") {
        drawArrow(sx, sy, p.x, p.y);
      } else if (tool === "rect") {
        var w = p.x - sx, h = p.y - sy;
        ctx.strokeRect(sx, sy, w, h);
        appliquerMotif(w, h);
      }
    }
  }

  function appliquerMotif(w, h) {
    var motif = null;
    for (var i = 0; i < MOTIFS.length; i++) if (MOTIFS[i].id === activeMotif) motif = MOTIFS[i];
    if (motif && Math.abs(w) > 4 && Math.abs(h) > 4) {
      var pat = makePattern(motif, color);
      ctx.save(); ctx.globalAlpha = 0.5; ctx.fillStyle = pat;
      ctx.fillRect(sx, sy, w, h);
      ctx.restore();
    }
  }

  function onUp(e) {
    if (!drawing) return;
    drawing = false;
    if (tool === "rect" && snap) {
      var p = getPos(e.changedTouches ? { clientX: e.changedTouches[0].clientX, clientY: e.changedTouches[0].clientY } : e);
      ctx.putImageData(snap, 0, 0);
      var w = p.x - sx, h = p.y - sy;
      ctx.strokeStyle = color; ctx.lineWidth = strokeW;
      ctx.strokeRect(sx, sy, w, h);
      appliquerMotif(w, h);
    }
  }

  function undo() {
    if (hist.length) ctx.putImageData(hist.pop(), 0, 0);
  }

  function effacer() {
    saveHist();
    initFond();
  }

  function stamp(txt) {
    saveHist();
    ctx.font = "bold 13px sans-serif";
    ctx.fillStyle = color;
    ctx.fillText(txt, 20 + Math.random() * 200, 40 + Math.random() * 200);
  }

  function initFond() {
    ctx.fillStyle = "#fffdf8";
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.save();
    ctx.strokeStyle = "#ccc"; ctx.lineWidth = 1; ctx.setLineDash([5, 5]);
    ctx.beginPath(); ctx.moveTo(0, cv.height / 2); ctx.lineTo(cv.width, cv.height / 2); ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = "11px sans-serif"; ctx.fillStyle = "#bbb";
    ctx.fillText("Surface", 6, cv.height / 2 - 7);
    ctx.restore();
  }

  function envoyerCroquis() {
    var statut = document.getElementById("croquis-statut");
    var dataUrl = cv.toDataURL("image/png");
    var form = new FormData();
    form.append("image_data", dataUrl);

    statut.style.display = "block";
    statut.className = "croquis-statut";
    statut.textContent = "Enregistrement...";

    fetch(saveUrl, { method: "POST", body: form })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.ok) {
          statut.className = "croquis-statut ok";
          statut.textContent = "✅ Croquis enregistré — il sera ajouté au rapport Word.";
        } else {
          statut.className = "croquis-statut erreur";
          statut.textContent = "⚠️ " + (data.erreur || "Erreur lors de l'enregistrement.");
        }
      })
      .catch(function () {
        statut.className = "croquis-statut erreur";
        statut.textContent = "⚠️ Connexion impossible. Réessaie.";
      });
  }

  function init() {
    cv = document.getElementById("croquis-canvas");
    if (!cv) return;
    ctx = cv.getContext("2d");
    saveUrl = cv.dataset.saveUrl || "";

    var rect = cv.getBoundingClientRect();
    cv.width = 360;
    cv.height = Math.round(360 * 0.78);

    initFond();

    cv.addEventListener("mousedown", onDown);
    cv.addEventListener("touchstart", function (e) { e.preventDefault(); onDown(e); }, { passive: false });
    cv.addEventListener("mousemove", onMove);
    cv.addEventListener("touchmove", function (e) { e.preventDefault(); onMove(e); }, { passive: false });
    cv.addEventListener("mouseup", onUp);
    cv.addEventListener("touchend", onUp);

    var outils = document.querySelectorAll(".croquis-outil-tool");
    for (var i = 0; i < outils.length; i++) {
      outils[i].addEventListener("click", function () { setTool(this.dataset.tool); });
    }
    var couleurs = document.querySelectorAll(".croquis-couleur");
    for (var j = 0; j < couleurs.length; j++) {
      couleurs[j].addEventListener("click", function () { setColor(this.dataset.couleur); });
    }
    var motifBtns = document.querySelectorAll(".croquis-outil-motif");
    for (var k = 0; k < motifBtns.length; k++) {
      motifBtns[k].addEventListener("click", function () { setMotif(this.dataset.motif, this); });
    }
    var sliderEpaisseur = document.getElementById("croquis-epaisseur");
    if (sliderEpaisseur) {
      sliderEpaisseur.addEventListener("input", function () {
        strokeW = parseInt(this.value, 10);
        document.getElementById("croquis-epaisseur-label").textContent = strokeW;
      });
    }

    var btnUndo = document.getElementById("croquis-undo");
    if (btnUndo) btnUndo.addEventListener("click", undo);
    var btnClear = document.getElementById("croquis-clear");
    if (btnClear) btnClear.addEventListener("click", effacer);
    var btnSave = document.getElementById("croquis-save");
    if (btnSave) btnSave.addEventListener("click", envoyerCroquis);

    var stamps = document.querySelectorAll(".croquis-stamp");
    for (var m = 0; m < stamps.length; m++) {
      stamps[m].addEventListener("click", function () { stamp(this.dataset.stamp); });
    }

    setTool("crayon");
    setColor("#1a1a1a");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
