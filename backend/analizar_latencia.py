import csv
import statistics as st
import sys

ruta = sys.argv[1] if len(sys.argv) > 1 else "pruebas_alertas.csv"
filas = list(csv.DictReader(open(ruta, encoding="utf-8")))
enviadas = [f for f in filas if f["telegram_status"] == "ok"]
suprimidas = [f for f in filas if f["telegram_status"] == "suprimida_cooldown"]
print(f"Alertas registradas: {len(filas)} | enviadas a Telegram: {len(enviadas)} | suprimidas por cooldown: {len(suprimidas)}")


def estadisticos(nombre, col, datos):
    v = [float(f[col]) for f in datos if f[col] not in ("", None)]
    if len(v) < 2:
        print(f"{nombre:42s} n={len(v)} (insuficiente)")
        return None
    v_ord = sorted(v)
    p95 = v_ord[min(len(v_ord) - 1, int(round(0.95 * (len(v_ord) - 1))))]
    fila = (nombre, len(v), st.median(v), st.mean(v), st.stdev(v), min(v), max(v), p95)
    print(f"{nombre:42s} n={fila[1]:3d} mediana={fila[2]:8.1f} media={fila[3]:8.1f} desv={fila[4]:8.1f} min={fila[5]:8.1f} max={fila[6]:8.1f} p95={fila[7]:8.1f}  [ms]")
    return fila


tabla = [estadisticos("Servidor -> API de Telegram", "l_servidor_telegram_ms", enviadas),
         estadisticos("Procesamiento interno del servidor", "l_procesamiento_ms", enviadas),
         estadisticos("ESP32 -> servidor (reloj sincronizado)", "latencia_esp32_servidor_ms", enviadas),
         estadisticos("ESP32 -> API de Telegram (total)", "l_total_hasta_api_ms", enviadas),
         estadisticos("ESP32 -> telefono (medicion manual)", "t_llegada_telefono_ms", enviadas)]
with open("tabla_latencia.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["segmento", "n", "mediana_ms", "media_ms", "desv_ms", "min_ms", "max_ms", "p95_ms"])
    for fila in tabla:
        if fila:
            w.writerow([fila[0], fila[1]] + [round(x, 1) for x in fila[2:]])
print("Guardado: tabla_latencia.csv")
