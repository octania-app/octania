/* Acceso privado del sitio estático de OctanIA.
 *
 * Cuando el sitio se genera con clave (window.OCTANIA_LOCKED = true), los
 * datos van cifrados con AES-GCM. Solo se puede entrar con el enlace privado
 * (#k=...): la clave viaja en la dirección, no se escribe a mano, no se lee
 * de la pantalla de acceso y no se guarda en el navegador. Sin el enlace
 * completo no se puede leer ningún JSON. En modo servidor no hace nada.
 */
(function () {
  if (!window.OCTANIA_LOCKED) return;

  const SALT = new TextEncoder().encode("octania-static-v1-key-salt");
  const ITERATIONS = 120000;
  const OLD_STORE = "octania-key";
  const DATA = new URL("data/", document.baseURI).href;

  let cryptoKey = null;
  let resolveReady = null;
  const ready = new Promise((resolve) => { resolveReady = resolve; });
  let gate = null;

  function hashKey() {
    try {
      const q = new URLSearchParams(String(location.hash || "").replace(/^#/, ""));
      return q.get("k") || q.get("clave") || "";
    } catch (e) {
      return "";
    }
  }

  // Versiones anteriores guardaban la clave en el navegador: se borra para
  // que entrar sin el enlace privado no esté permitido de ninguna forma.
  function forgetOldKey() {
    try { localStorage.removeItem(OLD_STORE); } catch (e) { /* modo privado */ }
  }

  const GATE_MARK = `<svg class="gate-mark" viewBox="0 0 512 512" aria-hidden="true">
    <rect width="512" height="512" rx="120" fill="#0F241C"/>
    <circle cx="244" cy="276" r="112" fill="none" stroke="#F5F1E6" stroke-width="54" stroke-dasharray="602.1 101.6"/>
    <line x1="252" y1="268" x2="344" y2="176" stroke="#D9FF3B" stroke-width="26" stroke-linecap="round"/>
    <circle cx="244" cy="276" r="20" fill="#F5F1E6"/>
    <path d="M388 68 Q395 123 450 130 Q395 137 388 192 Q381 137 326 130 Q381 123 388 68 Z" fill="#FFB52E"/>
    <path d="M388 101 Q391 127 417 130 Q391 133 388 159 Q385 133 359 130 Q385 127 388 101 Z" fill="#F5F1E6" fill-opacity=".92"/>
    <circle cx="438" cy="84" r="9" fill="#FFB52E"/>
  </svg>`;

  function buildGate() {
    const el = document.createElement("div");
    el.id = "octaniaGate";
    el.className = "octania-gate";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-labelledby", "gateTitle");
    el.setAttribute("aria-describedby", "gateMsg");
    el.innerHTML = `
      <div class="gate-card">
        <div class="gate-brand">
          ${GATE_MARK}
          <div>
            <span class="gate-word">Octan<span>IA</span></span>
            <span class="gate-sub">gasolina barata, cerca de ti</span>
          </div>
        </div>
        <p class="gate-kicker">Acceso privado</p>
        <p class="gate-title" id="gateTitle">Tu gasolina,<br><em>solo para ti.</em></p>
        <p class="gate-text">Esta previsión es privada. Solo se abre con el enlace privado que te han enviado por correo. Sin ese enlace no se puede entrar.</p>
        <p id="gateMsg" class="gate-msg" role="alert" aria-live="polite"></p>
        <p class="gate-help">Si no tienes el enlace, pídeselo a quien te mandó el correo.</p>
        <div class="gate-foot"><span class="gate-dot"></span>Datos cifrados · solo con enlace privado · sin registro</div>
      </div>`;
    return el;
  }

  function showGate(message, busy) {
    if (!gate) {
      gate = buildGate();
    }
    if (document.body.firstChild !== gate) document.body.insertBefore(gate, document.body.firstChild);
    gate.hidden = false;
    gate.style.display = "flex";
    document.body.style.overflow = "hidden";
    for (const child of Array.from(document.body.children)) {
      if (child !== gate) child.style.visibility = "hidden";
    }
    setMsg(message || "", busy);
  }

  function setMsg(text, busy) {
    if (!gate) return;
    const msg = gate.querySelector("#gateMsg");
    if (msg) {
      msg.textContent = text || "";
      msg.style.color = busy ? "#435249" : "#c2411f";
    }
  }

  function hideGate() {
    if (gate) {
      gate.hidden = true;
      gate.style.display = "none";
    }
    document.body.style.overflow = "";
    for (const child of Array.from(document.body.children)) {
      if (child !== gate) child.style.visibility = "";
    }
  }

  async function deriveKey(pass) {
    if (!window.crypto || !window.crypto.subtle) {
      const err = new Error("sin-crypto");
      throw err;
    }
    const base = await crypto.subtle.importKey(
      "raw", new TextEncoder().encode(pass), "PBKDF2", false, ["deriveKey"]);
    return crypto.subtle.deriveKey(
      { name: "PBKDF2", salt: SALT, iterations: ITERATIONS, hash: "SHA-256" },
      base, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  }

  async function decryptWith(key, buf) {
    const bytes = new Uint8Array(buf);
    if (bytes.length < 13) throw new Error("datos incompletos");
    return crypto.subtle.decrypt(
      { name: "AES-GCM", iv: bytes.slice(0, 12) }, key, bytes.slice(12));
  }

  async function unlock(pass) {
    const key = await deriveKey(pass);
    // Comprueba la clave contra el primer fichero; si descifra, es válida.
    const r = await fetch(DATA + "scopes.json.enc", { cache: "no-store" });
    if (!r.ok) throw new Error("sin datos");
    const plain = await decryptWith(key, await r.arrayBuffer());
    JSON.parse(new TextDecoder().decode(plain));
    cryptoKey = key;
    hideGate();
    if (resolveReady) { resolveReady(); resolveReady = null; }
  }

  window.OctanIAGate = {
    ready,
    decrypt(buf) {
      if (!cryptoKey) return Promise.reject(new Error("bloqueado"));
      return decryptWith(cryptoKey, buf);
    },
  };

  async function init() {
    forgetOldKey();
    if (!window.crypto || !window.crypto.subtle) {
      showGate("Este navegador no permite abrir el acceso privado. Prueba con otro navegador o abre el enlace con https.", false);
      return;
    }
    const key = hashKey();
    if (!key) {
      showGate("Abre el enlace privado completo que te han enviado. Sin él no se puede entrar.", false);
      return;
    }
    showGate("Comprobando el enlace privado…", true);
    try {
      await unlock(key);
    } catch (err) {
      if (err && err.name === "OperationError") {
        showGate("El enlace privado no es válido. Pide un enlace nuevo a quien te lo envió.", false);
      } else {
        showGate("No se pudo comprobar el enlace. Revisa la conexión e inténtalo otra vez.", false);
      }
    }
  }

  // Si el enlace privado se pega en la misma pestaña (solo cambia el final de
  // la dirección), se comprueba sin recargar.
  window.addEventListener("hashchange", () => {
    if (!cryptoKey) init();
  });

  init();
})();
