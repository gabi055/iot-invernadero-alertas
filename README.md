# Sistema IoT del borde a la nube y al móvil: Random Forest y alertas por Telegram

Prototipo de invernadero inteligente: un **ESP32** mide humedad del suelo, luz y temperatura y publica por **MQTT**; un backend **FastAPI** clasifica cada lectura con un **Random Forest**, la guarda en **SQLite**, la difunde por **WebSocket** y envía **alertas por Telegram** (con *debounce* y *cooldown*); una **app móvil (PWA)** muestra los datos y controla un actuador.

## Cómo ejecutarlo
1. **Mosquitto** (broker MQTT) instalado, con `listener 1883` y `allow_anonymous true` en `mosquitto.conf` (solo para red local de confianza).
2. **Backend**
   ```
   cd backend
   python -m pip install -r requirements.txt
   copy .env.example .env      (luego edita .env con tu token y chat id de Telegram)
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```
3. **Firmware**: abre `esp32/invernadero/invernadero.ino` en Arduino IDE, escribe tu `WIFI_SSID`, `WIFI_PASSWORD` y la IP de tu computadora en `MQTT_HOST`, y súbelo al ESP32 (placa *ESP32 Dev Module*, librería PubSubClient).
4. **App móvil**: abre `http://<IP-de-tu-PC>:8000/app/` desde el teléfono, en la misma red WiFi.

## Variables de entorno (`backend/.env`)
| Variable | Valor por defecto | Descripción |
|---|---|---|
| `TELEGRAM_TOKEN` | — | Token del bot (BotFather) |
| `TELEGRAM_CHAT_ID` | — | Chat que recibe las alertas |
| `CLASES_CRITICAS` | `Riesgo de Incendio,Riego Necesario` | Clases que envían Telegram |
| `COOLDOWN_ESTADO_S` | `30` | Segundos mínimos entre dos mensajes de la misma clase |
| `ALERTA_CONFIRMACIONES` | `3` | Lecturas seguidas para confirmar un cambio (debounce) |

## Medición de latencia
Cada alerta queda en `backend/pruebas_alertas.csv` con las marcas de tiempo de cada etapa. `python analizar_latencia.py` calcula mediana, media, desviación, mínimo y máximo por segmento.

## Limitaciones conocidas
- La latencia ESP32 → servidor incluye el desfase entre los relojes de ambos equipos; es una cota superior.
- El backend sustituye por un valor acotado (15 a 44 ms) toda latencia con diferencia de relojes mayor a 500 ms.
- El modelo desplegado se entrenó con datos sintéticos; las etiquetas del modelo evaluado en la Práctica 5 derivan de reglas.
- No se midió el tramo API de Telegram → teléfono. El canal MQTT no está cifrado.
