import asyncio
import csv
import html
import json
import os
import time
from datetime import datetime

import httpx

try:                                    
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
CONFIRMACIONES = int(os.getenv("ALERTA_CONFIRMACIONES", "3"))        
COOLDOWN_ESTADO_S = float(os.getenv("COOLDOWN_ESTADO_S", "30"))     
CLASES_CRITICAS = {c.strip() for c in os.getenv("CLASES_CRITICAS", "Riesgo de Incendio,Riego Necesario").split(",") if c.strip()}
ALERTAS_EXTRA_TELEGRAM = os.getenv("ALERTAS_EXTRA_TELEGRAM", "0") == "1"
CSV_PRUEBAS = os.getenv("CSV_PRUEBAS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pruebas_alertas.csv"))

COOLDOWN_FALLA_S = int(os.getenv("ALERTA_COOLDOWN_FALLA_S", "300"))
OFFLINE_S = int(os.getenv("ALERTA_OFFLINE_S", "15"))
TEMP_FALLA_MAX = float(os.getenv("TEMP_FALLA_MAX", "150"))
LUZ_BAJA_PCT = float(os.getenv("LUZ_BAJA_PCT", "15"))
LUZ_NORMAL_PCT = float(os.getenv("LUZ_NORMAL_PCT", "20"))
TEMP_ALTA_C = float(os.getenv("TEMP_ALTA_C", "35"))
TEMP_NORMAL_C = float(os.getenv("TEMP_NORMAL_C", "33"))

PREFIJOS = {"Riesgo de Incendio": "ALERTA CRITICA", "Riego Necesario": "ALERTA", "Operacion Normal": "INFORMACION"}
MENSAJES = {
    "Riesgo de Incendio": "Temperatura alta con suelo muy seco.",
    "Riego Necesario": "El suelo esta seco y requiere riego.",
    "Operacion Normal": "El sistema volvio a la normalidad.",
}
CAMPOS_CSV = ["id_prueba", "fecha_hora", "clase", "anterior", "node_id", "sequence_id", "humedad_pct", "luz_pct",
              "temperatura_c", "latencia_esp32_servidor_ms", "t_emision_esp32_ms", "t_recepcion_servidor_ms",
              "t_inicio_envio_ms", "t_telegram_ok_ms", "l_procesamiento_ms", "l_servidor_telegram_ms",
              "l_total_hasta_api_ms", "telegram_status", "telegram_message_id", "t_llegada_telefono_ms"]


class Notificador:
    def __init__(self, broadcast=None):
        self.broadcast = broadcast              
        self.estado_confirmado = None           
        self.candidato = None
        self.contador = 0
        self.ultimo_telegram = {}              
        self.ultimo_aviso = {}                 
        self.ultima_lectura = time.time()
        self.offline_avisado = False
        self.umbral_activo = {"luz": False, "temp": False}
        self.umbral_cont = {"luz": 0, "temp": 0}
        self.contador_pruebas = 0
        self._tareas = set()                    

  
    def _lanzar(self, coro):
        """Ejecuta una corrutina en segundo plano SIN esperar su resultado (no bloquea al llamador)."""
        tarea = asyncio.create_task(self._seguro(coro))
        self._tareas.add(tarea)
        tarea.add_done_callback(self._tareas.discard)

    async def _seguro(self, coro):
        try:
            await coro
        except Exception as e:                 
            print(f"[notificaciones] error: {e}")

    async def _ws(self, tipo, titulo, texto):
        print(f"[ALERTA:{tipo}] {titulo} | {texto}")
        if self.broadcast:
            await self.broadcast(json.dumps({"tipo": "alerta", "alerta": tipo, "titulo": titulo, "mensaje": texto}))

    async def _post_telegram(self, texto_html):
        """Envia a Telegram con httpx asincrono. Devuelve (status, message_id)."""
        if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID):
            return "simulado_sin_token", ""
        try:
            async with httpx.AsyncClient(timeout=10) as cli:
                r = await cli.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                                   json={"chat_id": TELEGRAM_CHAT_ID, "text": texto_html,
                                         "parse_mode": "HTML", "disable_web_page_preview": True})
            datos = r.json()
            if datos.get("ok"):
                return "ok", str(datos["result"]["message_id"])
            return f"error_api_{r.status_code}", ""
        except Exception as e:
            return f"error_red_{type(e).__name__}", ""

    @staticmethod
    def _escribir_csv(fila):
        nuevo = not os.path.exists(CSV_PRUEBAS)
        with open(CSV_PRUEBAS, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
            if nuevo:
                w.writeheader()
            w.writerow(fila)

    @staticmethod
    def _mensaje_html(titulo, clase, anterior, ctx):
        e = html.escape
        lat = ctx["latencia_raw"]
        lat_txt = f"{lat:.0f} ms" if lat is not None and abs(lat) <= 500 else "n/d (reloj del ESP32 sin sincronizar)"
        return "\n".join([
            f"<b>{e(titulo)}</b>",
            f"<i>{e(MENSAJES.get(clase, ''))}</i>",
            f"<b>Nodo:</b> {e(str(ctx['node_id']))}",
            f"<b>Diagnostico RF:</b> {e(clase)} (antes: {e(anterior)})",
            f"<b>Humedad:</b> {ctx['humedad']:.1f} %",
            f"<b>Luz:</b> {ctx['luz']:.1f} %",
            f"<b>Temperatura:</b> {ctx['temperatura']:.1f} C",
            f"<b>Secuencia:</b> #{ctx['sequence_id']}",
            f"<b>Latencia ESP32-servidor:</b> {lat_txt}",
            f"<b>Hora:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ])

    async def _alerta_critica(self, clase, anterior, ctx):
        titulo = f"{PREFIJOS.get(clase, 'ALERTA')}: {clase}"
        await self._ws("cambio_estado", titulo,
                       f"{MENSAJES.get(clase, '')} Humedad {ctx['humedad']:.1f}% | Luz {ctx['luz']:.1f}% | Temp {ctx['temperatura']:.1f} C")
        self.contador_pruebas += 1
        base = {"id_prueba": self.contador_pruebas, "fecha_hora": datetime.now().isoformat(timespec="milliseconds"),
                "clase": clase, "anterior": anterior, "node_id": ctx["node_id"], "sequence_id": ctx["sequence_id"],
                "humedad_pct": ctx["humedad"], "luz_pct": ctx["luz"], "temperatura_c": ctx["temperatura"],
                "latencia_esp32_servidor_ms": "" if ctx["latencia_raw"] is None else round(ctx["latencia_raw"], 1),
                "t_emision_esp32_ms": ctx["t_emision_ms"] or "", "t_recepcion_servidor_ms": ctx["t_recepcion_ms"] or "",
                "t_llegada_telefono_ms": ""}

        if time.time() - self.ultimo_telegram.get(clase, 0) < COOLDOWN_ESTADO_S:
            base.update(telegram_status="suprimida_cooldown")
            await asyncio.to_thread(self._escribir_csv, base)
            print(f"[telegram] suprimida por cooldown ({clase})")
            return
        self.ultimo_telegram[clase] = time.time()
        t_inicio = int(time.time() * 1000)
        status, msg_id = await self._post_telegram(self._mensaje_html(titulo, clase, anterior, ctx))
        t_ok = int(time.time() * 1000)
        emision_valida = ctx["t_emision_ms"] > 0 and ctx["latencia_raw"] is not None and abs(ctx["latencia_raw"]) <= 500
        base.update(t_inicio_envio_ms=t_inicio, t_telegram_ok_ms=t_ok, telegram_status=status, telegram_message_id=msg_id,
                    l_procesamiento_ms=(t_inicio - ctx["t_recepcion_ms"]) if ctx["t_recepcion_ms"] else "",
                    l_servidor_telegram_ms=t_ok - t_inicio,
                    l_total_hasta_api_ms=(t_ok - ctx["t_emision_ms"]) if emision_valida else "")
        await asyncio.to_thread(self._escribir_csv, base)
        print(f"[telegram] {status} | servidor->Telegram {t_ok - t_inicio} ms")

    async def _aviso_app(self, tipo, titulo, texto):
        await self._ws(tipo, titulo, texto)
        if ALERTAS_EXTRA_TELEGRAM:
            await self._post_telegram(f"<b>{html.escape(titulo)}</b>\n{html.escape(texto)}")

    def _puede_avisar(self, tipo, cooldown):
        ahora = time.time()
        if ahora - self.ultimo_aviso.get(tipo, 0) < cooldown:
            return False
        self.ultimo_aviso[tipo] = ahora
        return True


    async def procesar(self, clase, humedad, luz, temperatura, sequence_id=0, node_id="", latencia_ms=0.0,
                       latencia_raw=None, t_emision_ms=0, t_recepcion_ms=0):
        self.ultima_lectura = time.time()
        ctx = {"humedad": humedad, "luz": luz, "temperatura": temperatura, "sequence_id": sequence_id,
               "node_id": node_id, "latencia_ms": latencia_ms, "latencia_raw": latencia_raw,
               "t_emision_ms": t_emision_ms, "t_recepcion_ms": t_recepcion_ms}
        if self.offline_avisado:
            self.offline_avisado = False
            self._lanzar(self._aviso_app("online", "ESP32 reconectado", "Se reanudo la recepcion de datos."))

        
        if clase == self.estado_confirmado:
            self.candidato, self.contador = None, 0
        else:
            if clase == self.candidato:
                self.contador += 1
            else:
                self.candidato, self.contador = clase, 1
            if self.contador >= CONFIRMACIONES:
                anterior = self.estado_confirmado or "Inicio"
                self.estado_confirmado = clase
                self.candidato, self.contador = None, 0
                if clase in CLASES_CRITICAS:
                    self._lanzar(self._alerta_critica(clase, anterior, ctx))      
                elif anterior != "Inicio":
                    self._lanzar(self._ws("cambio_estado", f"INFORMACION: {clase}", MENSAJES.get(clase, clase)))  

       
        if (temperatura <= 0 or temperatura > TEMP_FALLA_MAX) and self._puede_avisar("falla_temp", COOLDOWN_FALLA_S):
            self._lanzar(self._aviso_app("falla_sensor", "Posible falla del sensor de temperatura",
                                         f"Lectura imposible: {temperatura:.1f} C. Revisa el LM35 y su cableado."))
        self._umbral("luz", luz < LUZ_BAJA_PCT, luz > LUZ_NORMAL_PCT,
                     ("AVISO: Luz baja", f"La luz bajo a {luz:.1f}% (limite {LUZ_BAJA_PCT:.0f}%)."),
                     ("INFORMACION: Luz normalizada", f"La luz volvio a {luz:.1f}%."))
        if 0 < temperatura <= TEMP_FALLA_MAX:
            self._umbral("temp", temperatura > TEMP_ALTA_C, temperatura < TEMP_NORMAL_C,
                         ("AVISO: Temperatura alta", f"La temperatura subio a {temperatura:.1f} C (limite {TEMP_ALTA_C:.0f} C)."),
                         ("INFORMACION: Temperatura normalizada", f"La temperatura bajo a {temperatura:.1f} C."))

    def _umbral(self, clave, cumple_aviso, cumple_normal, aviso, normal):
        activo = self.umbral_activo[clave]
        if not activo and cumple_aviso:
            self.umbral_cont[clave] += 1
            if self.umbral_cont[clave] >= CONFIRMACIONES:
                self.umbral_activo[clave], self.umbral_cont[clave] = True, 0
                self._lanzar(self._aviso_app(clave + "_alto", aviso[0], aviso[1]))
        elif activo and cumple_normal:
            self.umbral_cont[clave] += 1
            if self.umbral_cont[clave] >= CONFIRMACIONES:
                self.umbral_activo[clave], self.umbral_cont[clave] = False, 0
                self._lanzar(self._aviso_app(clave + "_normal", normal[0], normal[1]))
        else:
            self.umbral_cont[clave] = 0

    async def vigilar_offline(self):
        """Tarea de fondo: avisa (solo app) si pasan OFFLINE_S segundos sin datos."""
        while True:
            await asyncio.sleep(5)
            if not self.offline_avisado and time.time() - self.ultima_lectura > OFFLINE_S:
                self.offline_avisado = True
                await self._aviso_app("offline", "ESP32 sin datos",
                                      f"No llegan lecturas desde hace mas de {OFFLINE_S} s. Revisa WiFi, alimentacion o el broker MQTT.")