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
    c.drawString(100, 660, "Te hemos preparado una maqueta digital gratuita para que veas cómo quedaría tu proyecto.")
    c.drawString(100, 640, "Adjunto encontrarás la maqueta digital.")
    
    c.setFont("Helvetica-Oblique", 12)
    c.drawString(100, 600, "Saludos cordiales,")
    c.drawString(100, 580, "El equipo de Jeff")
    
    c.save()
    return filename

def texto_correo(nombre, empresa):
    return f"""
    Hola {nombre},

    Espero que estés muy bien.

    Te escribo porque {empresa} tiene un proyecto interesante y queremos ayudarte a llevarlo al siguiente nivel. Primero, te haremos una maqueta digital gratuita para que veas el resultado.

    Adjunto te envío la maqueta digital gratuita.

    ¡Quedamos a la espera de tus comentarios!

    Un saludo,
    Jeff
    """

def texto_whatsapp(nombre, empresa):
    return f"Hola {nombre}, soy Jeff de {empresa}. Te escribo para ofrecerte una maqueta digital gratuita sin compromiso. 🚀"
