import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
import os

# Configuración SMTP (reemplazar con credenciales reales)
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER", "tu_email@gmail.com")
SMTP_PASS = os.getenv("SMTP_PASS", "tu_contraseña")

def enviar_correo(destinatario, asunto, cuerpo, adjunto_path=None):
    msg = MIMEMultipart()
    msg['From'] = SMTP_USER
    msg['To'] = destinatario
    msg['Subject'] = asunto
    
    msg.attach(MIMEText(cuerpo, 'plain'))
    
    if adjunto_path and os.path.exists(adjunto_path):
        with open(adjunto_path, "rb") as f:
            part = MIMEApplication(f.read(), Name=os.path.basename(adjunto_path))
        part['Content-Disposition'] = f'attachment; filename="{os.path.basename(adjunto_path)}"'
        msg.attach(part)
    
    try:
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        text = msg.as_string()
        server.sendmail(SMTP_USER, destinatario, text)
        server.quit()
        print(f"Email enviado a {destinatario}")
    except Exception as e:
        print(f"Error enviando email a {destinatario}: {e}")

def enviar_whatsapp(numero, mensaje):
    # Nota: Requiere una API de WhatsApp (ej. Twilio) o un gateway gratuito.
    # Aquí se simula la llamada. En producción, usaría requests para llamar a la API.
    # Ejemplo con Twilio: client.messages.create(body=mensaje, from_='whatsapp:+14155238886', to=f'whatsapp:{numero}')
    
    # Para este ejemplo, solo imprimimos el mensaje que se enviaría
    print(f"[WhatsApp] Enviando a {numero}: {mensaje}")
    # Si se tuviera una API gratuita disponible, se descomentaría aquí.
    # import requests
    # requests.get(f"https://api.whatsapp.com/send?phone={numero}&text={mensaje}")
