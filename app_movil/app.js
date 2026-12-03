// ===== App móvil — Invernadero Inteligente =====
const $ = (id) => document.getElementById(id);
const PROTO = location.protocol === "https:" ? "wss" : "ws";     // https -> wss (seguro)
let token = localStorage.getItem("token") || "";
let ws = null;
let swReg = null;
let ultimaLectura = 0;
let instaladorPendiente = null;

function urlWS() {
  return `${PROTO}://${location.host}/ws/telemetria` + (token ? `?token=${encodeURIComponent(token)}` : "");
}

// ---------- Conexión en tiempo real ----------
function conectar() {
  if (ws) { ws.onclose = null; ws.close(); }
  ws = new WebSocket(urlWS());
  ws.onopen = () => marcarConexion(true);
  ws.onclose = () => { marcarConexion(false); setTimeout(conectar, 3000); };   // reintenta solo
  ws.onerror = () => ws.close();
  ws.onmessage = (ev) => {
    let p; try { p = JSON.parse(ev.data); } catch { return; }
    if (p.tipo === "alerta") { recibirAlerta(p); return; }
    if (p.data) actualizarLectura(p);
  };
}

function marcarConexion(ok) {
  $("punto").style.background = ok ? "#69f0ae" : "#ff8a80";
  $("txtConexion").textContent = ok ? "En línea" : "Sin conexión";
}

// ---------- Pantalla principal ----------
const COLORES = { "Operacion Normal": "var(--ok)", "Riego Necesario": "var(--aviso)", "Riesgo de Incendio": "var(--peligro)" };

function actualizarLectura(p) {
  ultimaLectura = Date.now();
  const d = p.data;
  $("humedad").textContent = Number(d.humedad_suelo_pct).toFixed(1);
  $("luz").textContent = Number(d.luz_pct).toFixed(1);
  $("temp").textContent = Number(d.temperatura_c).toFixed(1);
  const diag = p.diagnostico_rf || "Desconocido";
  $("diag").textContent = diag;
  $("diagnostico").style.background = COLORES[diag] || "var(--off)";
  $("detalle").textContent = `Latencia: ${Number(p.latencia_ms).toFixed(0)} ms · Paquete #${p.sequence_id}`;
}

// Aviso de "datos viejos": si pasan 10 s sin lecturas, se atenúa la tarjeta
setInterval(() => {
  if (ultimaLectura && Date.now() - ultimaLectura > 10000) {
    $("diagnostico").style.background = "var(--off)";
    $("detalle").textContent = "Sin datos recientes del ESP32";
  }
}, 2000);

function enviarComando(estado) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ target: "ESP32_INVERNADERO_01", action: "ACTUADOR", value: estado }));
    $("estadoActuador").textContent = "Comando enviado: " + (estado ? "ENCENDER" : "APAGAR") + " · " + new Date().toLocaleTimeString();
  } else {
    mostrarBanner("<b>Sin conexión</b><br>No se pudo enviar el comando.");
  }
}

// ---------- Avisos y notificaciones ----------
function recibirAlerta(a) {
  const lista = JSON.parse(localStorage.getItem("alertas") || "[]");
  lista.unshift({ titulo: a.titulo, mensaje: a.mensaje, hora: new Date().toLocaleString() });
  localStorage.setItem("alertas", JSON.stringify(lista.slice(0, 30)));
  pintarAlertas();
  if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
  if ("Notification" in window && Notification.permission === "granted" && swReg) {
    swReg.showNotification(a.titulo, { body: a.mensaje, icon: "icon-192.png", badge: "icon-192.png", tag: a.alerta, vibrate: [200, 100, 200] });
  } else {
    mostrarBanner(`<b>${a.titulo}</b><br>${a.mensaje.replace(/\n/g, "<br>")}`);
  }
}

function pintarAlertas() {
  const lista = JSON.parse(localStorage.getItem("alertas") || "[]");
  $("listaAlertas").innerHTML = lista.length
    ? lista.map((a) => `<div class="alerta"><b>${a.titulo}</b>${a.mensaje.replace(/\n/g, "<br>")}<br><small>${a.hora}</small></div>`).join("")
    : '<div class="suave">Aún no hay avisos.</div>';
}

function mostrarBanner(html) {
  const b = $("banner"); b.innerHTML = html; b.style.display = "block";
  setTimeout(() => (b.style.display = "none"), 8000);
}

async function activarNotificaciones() {
  if (!("Notification" in window)) { $("infoNotif").textContent = "Este navegador no soporta notificaciones."; return; }
  const permiso = await Notification.requestPermission();
  $("infoNotif").textContent = permiso === "granted"
    ? "Notificaciones activadas"
    : "Permiso denegado. Actívalo en los ajustes del navegador para este sitio.";
}

// ---------- Instalación como app ----------
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault(); instaladorPendiente = e; $("btnInstalar").style.display = "block";
});
async function instalar() {
  if (!instaladorPendiente) return;
  instaladorPendiente.prompt(); await instaladorPendiente.userChoice;
  instaladorPendiente = null; $("btnInstalar").style.display = "none";
}

function guardarToken() {
  token = $("inputToken").value.trim(); localStorage.setItem("token", token); conectar();
}

// ---------- Inicio ----------
window.addEventListener("load", async () => {
  $("infoServidor").textContent = "Servidor: " + location.host;
  pintarAlertas();
  if (!window.isSecureContext) {
    $("infoNotif").textContent = "Conexión no segura (http): las notificaciones del sistema y la instalación necesitan https. Los avisos se muestran dentro de la app.";
  }
  if ("serviceWorker" in navigator && window.isSecureContext) {
    try { swReg = await navigator.serviceWorker.register("sw.js"); } catch (e) { console.warn("SW no registrado", e); }
  }
  conectar();
});