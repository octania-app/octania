/* Acceso público del sitio estático de OctanIA.
 *
 * La web publicada se abre siempre en https://octania-app.github.io/octania/ .
 * No hay acceso privado ni clave en la dirección: si llega un enlace antiguo
 * con clave (#k=... o #clave=...), la parte de la clave se quita de la barra
 * para dejar solo la dirección de la web.
 */
(function () {
  try {
    if (/^#(?:k|clave)=/i.test(location.hash || "")) {
      history.replaceState(null, "", location.pathname + location.search);
    }
  } catch (e) { /* sin historial */ }
})();
