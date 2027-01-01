/* Configuración pública de Firebase para la cuenta opcional del modo empresa.
 *
 * Las claves web de Firebase no son secretas: la seguridad está en las reglas
 * de Firestore. Se rellena de una de estas formas:
 *   - Escribiendo aquí el objeto firebaseConfig de la consola de Firebase.
 *   - Definiendo la variable de repositorio OCTANIA_FIREBASE_CONFIG (el JSON
 *     completo) o las variables OCTANIA_FIREBASE_API_KEY, _AUTH_DOMAIN,
 *     _PROJECT_ID, _STORAGE_BUCKET, _MESSAGING_SENDER_ID y _APP_ID: en cada
 *     compilación se escribe este archivo con esos datos.
 * Si queda a null, el inicio de sesión no se activa y la libreta sigue siendo
 * solo local, como antes.
 */
window.OCTANIA_FIREBASE = window.OCTANIA_FIREBASE || {
  apiKey: "AIzaSyBJHgYpjTzx2XhAPzxCdntAKe1GsdPCyio",
  authDomain: "octania-app.firebaseapp.com",
  projectId: "octania-app",
  storageBucket: "octania-app.firebasestorage.app",
  messagingSenderId: "774560886757",
  appId: "1:774560886757:web:a062403ed8ccbeb5b1c90c",
  measurementId: "G-239SSBYL2X"
};
