from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import os

def generar_pdf(nombre, empresa):
    filename = f"prospecto_{nombre.replace(' ', '_')}.pdf"
    c = canvas.Canvas(filename, pagesize=letter)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(100, 750, "JR Web Studio - Propuesta Visual")
    
    c.setFont("Helvetica", 14)
    c.drawString(100, 700, f"Estimado/a {nombre},")
    c.drawString(100, 680, f"Hemos preparado una vista previa visual de la web para {empresa}.")
    c.drawString(100, 660, "Sin compromiso: mira el diseño directamente en el PDF adjunto.")
    c.drawString(100, 640, "Si te gusta, podemos dejarla lista en pocos días.")
    
    c.setFont("Helvetica-Oblique", 12)
    c.drawString(100, 580, "Saludos cordiales,")
    c.drawString(100, 560, "Jefferson · JR Web Studio")
    
    c.save()
    return filename

def texto_correo(nombre, empresa):
    return f"""
    Hola {nombre},

    Te escribo de JR Web Studio. Preparé una vista previa visual directa del diseño web para {empresa} para que puedas evaluarlo sin ningún compromiso.

    Adjunto encontrarás el PDF con la maqueta digital. Si te gusta lo que ves, me avisas y lo afinamos.

    Un saludo,
    Jefferson
    """

def texto_whatsapp(nombre, empresa):
    return f"Hola {nombre}, soy Jefferson de JR Web Studio. Te armé una vista previa visual en PDF de la web para {empresa} para que la veas directo, sin compromiso. ¿Qué tal te parece? 🚀"
