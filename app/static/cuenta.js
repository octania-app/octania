/* OctanIA · Cuenta en la nube (opcional) para el modo empresa.
 *
 * Inicio de sesión con correo y contraseña (Firebase Authentication) y
 * guardado de la libreta de empresa en Firestore, en el documento
 * empresas/{uid}. La caducidad es de 45 días (un mes y medio) desde la última
 * vez que se entra: se renueva como mucho una vez al día. Si nadie entra en la
 * cuenta en ese tiempo, la web trata el documento como borrado y lo elimina al
 * volver a entrar; con la política TTL de Firestore (plan Blaze) se borra solo.
 *
 * Para gastar pocas escrituras gratis, solo se sube a la nube cuando cambian
 * los datos o cuando toca renovar la caducidad (una vez al día).
 *
 * Sin configuración de Firebase o sin sesión, la libreta sigue funcionando
 * solo en este navegador (localStorage, clave octania-empresa-v1).
 */
(function () {
  "use strict";

  const TTL_DAYS = 45;
  const RENEW_MS = 24 * 3600 * 1000;       // renueva expireAt como mucho 1 vez al día
  const WARN_BYTES = 750000;               // aviso: la libreta se acerca al límite
  const MAX_BYTES = 900000;                // límite de subida (Firestore: 1 MiB por documento)
  const OWNER_KEY = "octania-empresa-owner-v1";
  const SDK = "https://www.gstatic.com/firebasejs/13.0.0/";
  const $ = function (id) { return document.getElementById(id); };

  let api = null;          // window.OctanIAEmpresa
  let fb = null;           // { auth, db, a, f }
  let currentUser = null;
  let applying = false;
  let syncing = false;
  let pushTimer = null;
  let dirty = false;        // hay cambios locales sin subir
  let renewAt = 0;          // instante (ms) en que toca renovar expireAt
  let pendingAgain = false; // hubo otro cambio mientras se subía

  /* ------------------------------------------------------------- estado UI */
  function setStatus(text, cls) {
    const el = $("empCuentaMsg");
    if (!el) return;
    el.textContent = text || "";
    el.className = "emp-msg" + (cls ? " " + cls : "");
  }

  function setSyncText(text) {
    const el = $("empCuentaSync");
    if (el) el.textContent = text || "";
  }

  function setBusy(on) {
    ["empCuentaEntrar", "empCuentaCrear", "empCuentaOlvide", "empCuentaSalir"].forEach(function (id) {
      const el = $(id);
      if (el) el.disabled = !!on;
    });
  }

  function config() {
    const c = window.OCTANIA_FIREBASE;
    if (!c || typeof c !== "object") return null;
    if (!c.apiKey || !c.projectId || !c.appId || !c.authDomain) return null;
    return c;
  }

  function renderUi() {
    if (!$("empCuenta")) return;
    const form = $("empCuentaForm");
    const session = $("empCuentaSesion");
    const estado = $("empCuentaEstado");
    if (!config()) {
      if (form) form.hidden = true;
      if (session) session.hidden = true;
      setSyncText("");
      if (estado) {
        estado.textContent = "Inicio de sesión no disponible todavía: falta activar la cuenta en la nube. " +
          "Mientras tanto, tus vehículos, repostajes y alertas se guardan en este navegador.";
      }
      return;
    }
    if (currentUser) {
      if (form) form.hidden = true;
      if (session) session.hidden = false;
      const em = $("empCuentaEmail");
      if (em) em.textContent = currentUser.email || "";
      if (estado) {
        estado.textContent = "Tus vehículos, repostajes y alertas están guardados en tu cuenta y se abren en cualquier dispositivo. " +
          "Si no entras en 45 días (un mes y medio), se borran solos.";
      }
    } else {
      if (form) form.hidden = false;
      if (session) session.hidden = true;
      setSyncText("");
      if (estado) {
        estado.textContent = "Entra o crea una cuenta gratuita para guardar tu flota en la nube y recuperarla en otro dispositivo. " +
          "Si no entras en 45 días (un mes y medio), los datos de la nube se borran.";
      }
    }
  }

  /* -------------------------------------------------------------- Firebase */
  async function loadFirebase() {
    if (fb) return fb;
    const cfg = config();
    if (!cfg) throw new Error("no-config");
    const appMod = await import(SDK + "firebase-app.js");
    const authMod = await import(SDK + "firebase-auth.js");
    const fsMod = await import(SDK + "firebase-firestore.js");
    const app = appMod.initializeApp(cfg);
    fb = { auth: authMod.getAuth(app), db: fsMod.getFirestore(app), a: authMod, f: fsMod };
    return fb;
  }

  function friendlyError(e) {
    const code = String((e && (e.code || e.message)) || "");
    const map = {
      "auth/invalid-email": "Ese correo no parece válido.",
      "auth/missing-email": "Escribe tu correo electrónico.",
      "auth/user-not-found": "No hay ninguna cuenta con ese correo. Pulsa «Crear cuenta».",
      "auth/wrong-password": "La contraseña no es correcta.",
      "auth/invalid-credential": "Correo o contraseña incorrectos.",
      "auth/invalid-login-credentials": "Correo o contraseña incorrectos.",
      "auth/email-already-in-use": "Ya existe una cuenta con ese correo. Pulsa «Entrar».",
      "auth/weak-password": "La contraseña debe tener al menos 6 caracteres.",
      "auth/missing-password": "Escribe tu contraseña.",
      "auth/too-many-requests": "Demasiados intentos seguidos. Espera unos minutos.",
      "auth/network-request-failed": "Sin conexión con la nube. Revisa tu conexión a internet.",
      "auth/operation-not-allowed": "El acceso con correo y contraseña no está activado en Firebase.",
      "permission-denied": "La nube no permite guardar estos datos. Revisa las reglas de Firestore.",
      "resource-exhausted": "Se ha agotado la cuota diaria gratuita de la nube. Tus cambios siguen en este navegador y se subirán cuando se renueve la cuota.",
      "unavailable": "Sin conexión con la nube. Revisa tu conexión a internet.",
    };
    if (map[code]) return map[code];
    if (code === "no-config") return "El inicio de sesión no está activado.";
    return "No se pudo completar. Inténtalo otra vez.";
  }

  /* --------------------------------------------------------------- datos */
  function hasData(s) {
    if (!s) return false;
    const st = s.settings || {};
    return !!(
      (s.vehicles && s.vehicles.length) ||
      (s.refuels && s.refuels.length) ||
      (s.alerts && s.alerts.length) ||
      st.company || st.province
    );
  }

  function getOwner() {
    try { return localStorage.getItem(OWNER_KEY) || ""; } catch (e) { return ""; }
  }

  function setOwner(uid) {
    try {
      if (uid) localStorage.setItem(OWNER_KEY, uid);
      else localStorage.removeItem(OWNER_KEY);
    } catch (e) { /* almacenamiento bloqueado */ }
  }

  function markSynced() {
    try {
      const hhmm = new Date().toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
      setSyncText("Guardado en la nube a las " + hhmm + ".");
    } catch (e) { setSyncText("Guardado en la nube."); }
  }

  function expireAt() {
    return fb.f.Timestamp.fromMillis(Date.now() + TTL_DAYS * 86400000);
  }

  function byteSize(text) {
    try {
      if (typeof TextEncoder !== "undefined") return new TextEncoder().encode(text).length;
      return unescape(encodeURIComponent(text)).length;
    } catch (e) { return text.length; }
  }

  /* Sube la libreta a la nube solo si hay cambios, si toca renovar la caducidad
     o si se pide con { force: true } (al entrar y al cerrar sesión). */
  async function pushNow(opts) {
    opts = opts || {};
    if (!fb || !currentUser) return false;
    if (!dirty && !opts.force && Date.now() < renewAt) return true;
    if (syncing) { pendingAgain = true; return false; }
    syncing = true;
    const f = fb.f;
    const uid = currentUser.uid;
    try {
      const ref = f.doc(fb.db, "empresas", uid);
      const store = api.getStore();
      if (!hasData(store)) {
        await f.deleteDoc(ref);
        dirty = false;
        renewAt = Date.now() + RENEW_MS;
      } else {
        const json = JSON.stringify(store);
        const bytes = byteSize(json);
        if (bytes > MAX_BYTES) {
          setStatus("Tu libreta ya no cabe en la nube (límite de 1 MB): los cambios quedan guardados en este navegador. " +
            "Exporta una copia JSON o archiva repostajes antiguos para volver a sincronizar.", "err");
          return false;
        }
        await f.setDoc(ref, {
          store: store,
          email: currentUser.email || "",
          updatedAt: f.serverTimestamp(),
          lastLoginAt: f.serverTimestamp(),
          expireAt: expireAt(),
        });
        dirty = false;
        renewAt = Date.now() + RENEW_MS;
        if (bytes > WARN_BYTES) {
          setStatus("Guardado en la nube. Tu libreta ya ocupa casi 1 MB (el límite): exporta una copia o archiva repostajes antiguos.", "err");
        } else {
          markSynced();
        }
      }
      return true;
    } catch (e) {
      const code = String((e && (e.code || e.message)) || "");
      if (code.indexOf("resource-exhausted") >= 0) {
        setStatus("Se ha agotado la cuota diaria gratuita de la nube: los cambios quedan guardados en este navegador y se subirán cuando se renueve.", "err");
      } else if (code.indexOf("invalid-argument") >= 0) {
        setStatus("La nube no acepta estos datos (puede que la libreta sea demasiado grande). Los cambios quedan en este navegador.", "err");
      } else {
        setStatus("Sin conexión con la nube: los cambios quedan guardados en este navegador y se subirán solos al reconectar.", "err");
      }
      return false;
    } finally {
      syncing = false;
      if (pendingAgain) {
        pendingAgain = false;
        schedulePush(300);
      }
    }
  }

  function schedulePush(delay) {
    if (!currentUser || applying) return;
    if (pushTimer) clearTimeout(pushTimer);
    pushTimer = setTimeout(function () {
      pushTimer = null;
      pushNow();
    }, delay == null ? 1200 : delay);
  }

  /* ------------------------------------------------------------- sesión */
  async function syncOnLogin() {
    if (!fb || !currentUser) return;
    const f = fb.f;
    const uid = currentUser.uid;
    setStatus("Abriendo tu cuenta…");
    try {
      const ref = f.doc(fb.db, "empresas", uid);
      const snap = await f.getDoc(ref);
      const data = (snap.exists() && snap.data()) ? snap.data() : null;
      // Si el documento ya caducó (45 días sin entrar) y la política TTL aún no
      // lo ha borrado, se trata como borrado igualmente.
      const exp = data && data.expireAt;
      const expired = !!(exp && typeof exp.toMillis === "function" && exp.toMillis() < Date.now());
      const cloud = (data && data.store && !expired) ? api.sanitizeStore(data.store) : null;
      const owner = getOwner();
      const local = api.getStore();
      const localHas = hasData(local);
      let merged;
      if (cloud && localHas && (owner === "" || owner === uid)) {
        // Primer inicio de sesión con datos locales, o cambios hechos sin conexión:
        // se juntan los dos por identificador (sin duplicar).
        merged = api.mergeStores(local, cloud);
      } else if (cloud) {
        merged = cloud;
      } else if (localHas && (owner === "" || owner === uid)) {
        merged = local;
      } else {
        merged = api.defaultStore();
      }
      applying = true;
      api.applyStore(merged);
      applying = false;
      setOwner(uid);
      const ok = await pushNow({ force: true });
      renderUi();
      if (ok) {
        setStatus(cloud
          ? "Sesión iniciada. Datos de tu cuenta cargados."
          : expired
            ? "Habían pasado más de 45 días sin entrar: los datos antiguos de la nube se han borrado."
            : "Sesión iniciada. Tus datos de este navegador se han guardado en tu cuenta.", "ok");
      }
    } catch (e) {
      applying = false;
      setStatus(friendlyError(e), "err");
    }
  }

  function watchAuth() {
    const f = fb;
    f.a.onAuthStateChanged(f.auth, function (user) {
      if (user) {
        currentUser = user;
        renderUi();
        syncOnLogin();
      } else {
        currentUser = null;
        renderUi();
      }
    });
  }

  function emailPass() {
    const email = String(($("empCuentaCorreo") || {}).value || "").trim();
    const pass = String(($("empCuentaClave") || {}).value || "");
    return { email: email, pass: pass };
  }

  async function onSignIn(ev) {
    ev.preventDefault();
    if (!config()) return;
    const c = emailPass();
    if (!c.email || !c.pass) { setStatus("Escribe tu correo y tu contraseña.", "err"); return; }
    setStatus("Entrando…");
    setBusy(true);
    try {
      const f = await loadFirebase();
      await f.a.signInWithEmailAndPassword(f.auth, c.email, c.pass);
    } catch (e) {
      setStatus(friendlyError(e), "err");
    } finally {
      setBusy(false);
    }
  }

  async function onSignUp() {
    if (!config()) return;
    const c = emailPass();
    if (!c.email || !c.pass) { setStatus("Escribe un correo y una contraseña (mínimo 6 caracteres).", "err"); return; }
    if (c.pass.length < 6) { setStatus("La contraseña debe tener al menos 6 caracteres.", "err"); return; }
    setStatus("Creando la cuenta…");
    setBusy(true);
    try {
      const f = await loadFirebase();
      await f.a.createUserWithEmailAndPassword(f.auth, c.email, c.pass);
    } catch (e) {
      setStatus(friendlyError(e), "err");
    } finally {
      setBusy(false);
    }
  }

  async function onForgot() {
    if (!config()) return;
    const c = emailPass();
    if (!c.email) { setStatus("Escribe tu correo para enviarte el enlace de recuperación.", "err"); return; }
    setBusy(true);
    try {
      const f = await loadFirebase();
      await f.a.sendPasswordResetEmail(f.auth, c.email);
      setStatus("Te hemos enviado un correo con un enlace para poner otra contraseña.", "ok");
    } catch (e) {
      setStatus(friendlyError(e), "err");
    } finally {
      setBusy(false);
    }
  }

  async function onSignOut() {
    if (!currentUser || !fb) return;
    if (!window.confirm("Se cerrará tu sesión y se borrarán los datos de este navegador. " +
      "Tus vehículos, repostajes y alertas quedan guardados en tu cuenta para cuando vuelvas a entrar. ¿Continuar?")) return;
    setBusy(true);
    try {
      if (pushTimer) { clearTimeout(pushTimer); pushTimer = null; }
      while (syncing) { await new Promise(function (r) { setTimeout(r, 100); }); }
      const ok = await pushNow({ force: true });
      if (!ok) {
        // Si no se pudo subir (sin conexión, cuota o tamaño), no se cierra la
        // sesión ni se borra la libreta de este navegador: así no se pierde nada.
        if (navigator.onLine === false) {
          setStatus("Sin conexión: no se puede guardar en la nube ahora. Vuelve a intentarlo con internet o descarga antes una copia JSON.", "err");
        }
        return;
      }
      applying = true;
      api.clearStore();
      applying = false;
      setOwner("");
      dirty = false; renewAt = 0; pendingAgain = false;
      await fb.a.signOut(fb.auth);
      currentUser = null;
      renderUi();
      setStatus("Sesión cerrada. Los datos de este navegador se han borrado; vuelve a entrar para recuperarlos.", "ok");
    } catch (e) {
      setStatus(friendlyError(e), "err");
    } finally {
      applying = false;
      setBusy(false);
    }
  }

  /* ------------------------------------------------------------- arranque */
  function onLocalSave() {
    if (!currentUser || applying) return;
    dirty = true;
    schedulePush(1200);
  }

  function bindUi() {
    const form = $("empCuentaForm");
    if (form) form.addEventListener("submit", onSignIn);
    const crear = $("empCuentaCrear");
    if (crear) crear.addEventListener("click", onSignUp);
    const olvide = $("empCuentaOlvide");
    if (olvide) olvide.addEventListener("click", onForgot);
    const salir = $("empCuentaSalir");
    if (salir) salir.addEventListener("click", onSignOut);
  }

  async function init() {
    api = window.OctanIAEmpresa;
    if (!$("empCuenta") || !api) return;
    bindUi();
    renderUi();
    if (typeof api.onSave === "function") api.onSave(onLocalSave);
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState !== "visible" || !currentUser || applying) return;
      if (dirty || Date.now() >= renewAt) schedulePush(400);
    });
    window.addEventListener("online", function () {
      if (currentUser && (dirty || Date.now() >= renewAt)) schedulePush(300);
    });
    if (!config()) return;
    try {
      await loadFirebase();
      watchAuth();
    } catch (e) {
      setStatus("No se pudo cargar el inicio de sesión (revisa la conexión). Tus datos siguen guardados en este navegador.", "err");
    }
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  }
})();
