import os
import json
from enviar import enviar_correo, enviar_whatsapp
from plantillas import generar_pdf, texto_correo, texto_whatsapp

# Lista de 22 prospectos calificados (simulada, se puede leer de un archivo real)
PROSPECTOS = [
    {"nombre": "Carlos", "email": "carlos@email.com", "whatsapp": "1234567890", "empresa": "TechSolutions"},
    {"nombre": "Ana", "email": "ana@startup.io", "whatsapp": "0987654321", "empresa": "Innovate"},
    {"nombre": "Luis", "email": "luis@corp.com", "whatsapp": "5551234567", "empresa": "GlobalTrade"},
    {"nombre": "Maria", "email": "maria@market.com", "whatsapp": "5559876543", "empresa": "MarketPlus"},
    {"nombre": "Pedro", "email": "pedro@biz.com", "whatsapp": "5554567890", "empresa": "BizNet"},
    {"nombre": "Sofia", "email": "sofia@tech.co", "whatsapp": "5557890123", "empresa": "TechCo"},
    {"nombre": "Diego", "email": "diego@dev.io", "whatsapp": "5552345678", "empresa": "DevInc"},
    {"nombre": "Lucia", "email": "lucia@data.net", "whatsapp": "5556789012", "empresa": "DataFlow"},
    {"nombre": "Miguel", "email": "miguel@cloud.org", "whatsapp": "5553456789", "empresa": "CloudSys"},
    {"nombre": "Elena", "email": "elena@ai.com", "whatsapp": "5558901234", "empresa": "AI Labs"},
    {"nombre": "Javier", "email": "javier@robot.io", "whatsapp": "5554567890", "empresa": "Robotix"},
    {"nombre": "Carmen", "email": "carmen@block.com", "whatsapp": "5557890123", "empresa": "BlockChain"},
    {"nombre": "Raul", "email": "raul@crypto.net", "whatsapp": "5552345678", "empresa": "CryptoSafe"},
    {"nombre": "Isabel", "email": "isabel@web.org", "whatsapp": "5556789012", "empresa": "WebWorks"},
    {"nombre": "Fernando", "email": "fernando@app.com", "whatsapp": "5553456789", "empresa": "AppMaster"},
    {"nombre": "Nuria", "email": "nuria@soft.io", "whatsapp": "5558901234", "empresa": "SoftWare"},
    {"nombre": "Antonio", "email": "antonio@net.co", "whatsapp": "5554567890", "empresa": "NetWorks"},
    {"nombre": "Laura", "email": "laura@sys.org", "whatsapp": "5557890123", "empresa": "SysAdmin"},
    {"nombre": "Jose", "email": "jose@data.co", "whatsapp": "5552345678", "empresa": "DataCorp"},
    {"nombre": "Pablo", "email": "pablo@soft.net", "whatsapp": "5556789012", "empresa": "SoftNet"},
    {"nombre": "Rosa", "email": "rosa@tech.org", "whatsapp": "5553456789", "empresa": "TechOrg"},
]

def run():
    print("Iniciando bot de cierre de prospectos...")
    for i, p in enumerate(PROSPECTOS):
        print(f"Procesando prospecto {i+1}/{len(PROSPECTOS)}: {p['nombre']} ({p['empresa']})")
        
        # 1. Generar PDF personalizado
        pdf_path = generar_pdf(p['nombre'], p['empresa'])
        
        # 2. Enviar Email
        asunto = f"Oferta especial para {p['nombre']}"
        cuerpo = texto_correo(p['nombre'], p['empresa'])
        enviar_correo(p['email'], asunto, cuerpo, pdf_path)
        
        # 3. Enviar WhatsApp
        mensaje = texto_whatsapp(p['nombre'], p['empresa'])
        enviar_whatsapp(p['whatsapp'], mensaje)
        
        print(f"Contacto enviado a {p['nombre']}.")

if __name__ == '__main__':
    run()
