import subprocess
import json
import requests
import time
import re
import os
from datetime import datetime
from dotenv import load_dotenv

# Carga las variables del archivo .env
load_dotenv()

# Asignación de credenciales desde el entorno
api_key = os.getenv("EPAYCO_PUBLIC_KEY")
api_secret = os.getenv("EPAYCO_PRIVATE_KEY")
LOG_FILE = "log_pagos.txt"

def hablar(mensaje):
    """Utiliza el motor TTS de Termux para hablar."""
    try:
        # Ejecuta el comando de voz de Termux
        subprocess.run(f'termux-tts-speak "{mensaje}"', shell=True)
    except Exception as e:
        print(f"Error al intentar hablar: {e}")

def registrar_evento(mensaje):
    """Guarda cada paso en un archivo de texto con marca de tiempo."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a") as f:
        f.write(f"[{timestamp}] {mensaje}\n")

def procesar_cobro_automatico(pan, mes, anio):
    # Log de inicio de operación
    registrar_evento(f"PROCESANDO COBRO AUTOMÁTICO: {pan[:4]}****")
    print(f"💳 Tarjeta Leída: {pan[:4]}********{pan[-4:]}")
    
    # Payload optimizado para flujo de Datáfono (Sin intervención)
    solicitud = {
        "token_card": {
            "number": pan,
            "exp_month": mes,
            "exp_year": "20" + anio,
            "cvc": "123" # Valor referencial para modo tarjeta presente
        },
        "amount": 50000,
        "currency": "COP",
        "description": "V.E.G.A. POS AUTOMATIC_PAY",
        "confirm": "true" # Ejecución inmediata del cobro
    }

    url = "https://api.epayco.co/v1/charges"
    headers = {
        "Content-Type": "application/json",
        "type": "sdk-jwt",
        "lang": "python"
    }

    try:
        # Autenticación Basic con tus llaves de producción
        respuesta = requests.post(
            url, 
            headers=headers, 
            json=solicitud, 
            auth=(api_key, api_secret)
        )
        
        res_data = respuesta.json()
        
        if respuesta.status_code == 200 and res_data.get('success'):
            recibo = res_data.get('data', {}).get('recibo', 'N/A')
            status = f"PAGO EXITOSO: Ref {recibo}"
            print(f"✅ {status}")
            registrar_evento(status)
            
            # ACCIÓN DE ÉXITO: Voz + Vibración
            hablar("VEGA se ha procesado correctamente")
            subprocess.run("termux-vibrate -d 1000", shell=True)
            
        else:
            msg = res_data.get('message', 'Declinada')
            status = f"PAGO RECHAZADO: {msg}"
            print(f"❌ {status}")
            registrar_evento(status)
            
            # ACCIÓN DE FALLO: Voz informativa + Vibración corta
            hablar(f"Atención, el pago ha sido rechazado")
            subprocess.run("termux-vibrate -d 200; sleep 0.1; termux-vibrate -d 200", shell=True)
            
    except Exception as e:
        error_critico = f"ERROR CRÍTICO: {str(e)}"
        registrar_evento(error_critico)
        hablar("Error en la conexión del sistema")

def escuchar_nfc():
    registrar_evento("V.E.G.A. POS MODO AUTOMÁTICO INICIADO")
    print(">>> V.E.G.A. POS: ESPERANDO TARJETA (MODO DATÁFONO) <<<")
    hablar("Sistema Vega iniciado y listo para recibir pagos")
    
    while True:
        try:
            # Escaneo de hardware NFC a través de Termux:API
            check = subprocess.run(
                "termux-nfc-read -m 00A404000E325041592E5359532E444446303100", 
                shell=True, capture_output=True, text=True, timeout=5
            )
            
            if check.returncode == 0:
                # Búsqueda de datos EMV en registros SFI
                for sfi in [1, 2]:
                    for rec in [1, 2]:
                        p2 = (sfi << 3) | 4
                        cmd = f"00B2{rec:02X}{p2:02X}00"
                        lectura = subprocess.check_output(f"termux-nfc-read -m {cmd}", shell=True)
                        payload = json.loads(lectura).get('payload_hex', '').upper()

                        # Identificador de Track 2 (ISO/IEC 7813)
                        if 'D' in payload:
                            match = re.search(r'(\d{13,19})D(\d{4})', payload)
                            if match:
                                pan, exp = match.group(1), match.group(2)
                                # Ejecución automática sin interrupciones
                                procesar_cobro_automatico(pan, exp[2:4], exp[:2])
                                # Tiempo de espera para retirar la tarjeta antes del próximo ciclo
                                time.sleep(8) 
                                break
                    else: continue
                    break
        
        except subprocess.TimeoutExpired:
            continue
        except Exception as e:
            time.sleep(2)

if __name__ == "__main__":
    if not os.path.exists(LOG_FILE):
        registrar_evento("Iniciando nuevo ciclo de auditoría.")
    
    escuchar_nfc()