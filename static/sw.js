// GéoTerrain — Service Worker PWA
// Cache les ressources statiques pour un démarrage rapide même avec
// une connexion lente (terrain). Les données dynamiques (formulaires,
// photos) restent réseau-first — on ne veut pas cacher les soumissions.

var CACHE_NOM = "geoterrain-v1";
var RESSOURCES_STATIQUES = [
  "/",
  "/static/css/style.css",
  "/static/js/main.js",
  "/static/manifest.json",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];

// Installation : mise en cache des ressources statiques
self.addEventListener("install", function(evt) {
  evt.waitUntil(
    caches.open(CACHE_NOM).then(function(cache) {
      return cache.addAll(RESSOURCES_STATIQUES);
    })
  );
  self.skipWaiting();
});

// Activation : suppression des anciens caches
self.addEventListener("activate", function(evt) {
  evt.waitUntil(
    caches.keys().then(function(cles) {
      return Promise.all(
        cles.filter(function(cle) { return cle !== CACHE_NOM; })
            .map(function(cle) { return caches.delete(cle); })
      );
    })
  );
  self.clients.claim();
});

// Fetch : stratégie Network-first pour les pages dynamiques,
// Cache-first pour les ressources statiques (.css, .js, .png)
self.addEventListener("fetch", function(evt) {
  var url = evt.request.url;
  var methode = evt.request.method;

  // Ne jamais intercepter les POST (formulaires, exports)
  if (methode !== "GET") return;

  var estStatique = url.match(/\.(css|js|png|jpg|jpeg|webp|svg|ico|woff|woff2)(\?|$)/);

  if (estStatique) {
    // Cache-first : CSS, JS, images
    evt.respondWith(
      caches.match(evt.request).then(function(cached) {
        return cached || fetch(evt.request).then(function(response) {
          var clone = response.clone();
          caches.open(CACHE_NOM).then(function(cache) {
            cache.put(evt.request, clone);
          });
          return response;
        });
      })
    );
  } else {
    // Network-first : pages dynamiques (index, formulaire, détail)
    evt.respondWith(
      fetch(evt.request).catch(function() {
        return caches.match(evt.request);
      })
    );
  }
});
