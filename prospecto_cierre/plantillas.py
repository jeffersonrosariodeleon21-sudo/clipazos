from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import os

def generar_pdf(nombre, empresa):
    filename = f"prospecto_{nombre.replace(' ', '_')}.pdf"
    c = canvas.Canvas(filename, pagesize=letter)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(100, 750, "Oferta Especial de Cierre")
    
    c.setFont("Helvetica", 14)
    c.drawString(100, 700, f"Estimado {nombre},")
    c.drawString(100, 680, f"Gracias por tu interés en {empresa}.")
    c.drawString(100, 660, "Te hemos preparado una propuesta exclusiva para convertir tu proyecto en realidad.")
    c.drawString(100, 640, "Adjunto encontrarás los detalles.")
    
    c.setFont("Helvetica-Oblique", 12)
    c.drawString(100, 600, "Saludos cordiales,")
    c.drawString(100, 580, "El equipo de Jeff")
    
    c.save()
    return filename

def texto_correo(nombre, empresa):
    return f"""
    Hola {nombre},

    Te busqué en Google Maps estos días y noté que {empresa} podría estar perdiendo llamadas de clientes buscando sus servicios en la zona.

    Para ayudarles, preparé una propuesta web optimizada para captar esos clientes directo a su WhatsApp.

    ¿Lo revisamos en 2 minutos?

    Un saludo,
    Jefferson - JR Web Studio
    """

def texto_whatsapp(nombre, empresa):
    return f"¡Hola {nombre}! Jefferson de {empresa}. Te busqué en Google Maps y creo que están perdiendo llamadas de clientes buscando sus servicios. ¿Les muestro en 2 min una web para solucionarlo? 🚀"
