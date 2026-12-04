from PIL import Image, ImageDraw, ImageFilter
S = 2  # supersample

def _grad_rect(w, h, top, bot):
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,))
    return im

def _body(w, h, top, bot, r):
    g = _grad_rect(w, h, top, bot)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], r, fill=255)
    g.putalpha(m)
    return g

def flame(d, cx, by, s):
    d.ellipse([cx - 20*s, by - 52*s, cx + 20*s, by], fill=(255, 150, 30))
    d.polygon([(cx - 19*s, by - 30*s), (cx, by - 80*s), (cx + 19*s, by - 30*s)], fill=(255, 150, 30))
    d.ellipse([cx - 11*s, by - 34*s, cx + 11*s, by - 2*s], fill=(255, 235, 120))
    d.polygon([(cx - 10*s, by - 20*s), (cx, by - 52*s), (cx + 10*s, by - 20*s)], fill=(255, 235, 120))

def eyes(d, cx, cy, s, gap, size, blink, look=0):
    for sx in (-1, 1):
        ex = cx + sx * gap
        if blink:
            d.arc([ex - size, cy - size*0.4, ex + size, cy + size*0.6], 200, 340, fill=(40, 25, 20), width=int(5*s))
        else:
            d.ellipse([ex - size, cy - size*1.15, ex + size, cy + size*1.15], fill=(255, 255, 255), outline=(40, 25, 20), width=int(3*s))
            p = size * 0.62
            d.ellipse([ex - p + look, cy - p*1.1, ex + p + look, cy + p*1.1], fill=(35, 25, 45))
            h = size * 0.28
            d.ellipse([ex - p*0.5 + look, cy - p*0.85, ex - p*0.5 + 2*h + look, cy - p*0.85 + 2*h], fill=(255, 255, 255))

def mouth(d, cx, cy, s, w, open_, tongue=(230, 90, 100)):
    if open_:
        d.ellipse([cx - w, cy - w*0.35, cx + w, cy + w*0.95], fill=(90, 20, 30), outline=(40, 15, 15), width=int(3*s))
        d.ellipse([cx - w*0.55, cy + w*0.35, cx + w*0.55, cy + w*0.9], fill=tongue)
    else:
        d.arc([cx - w, cy - w*0.7, cx + w, cy + w*0.5], 20, 160, fill=(60, 25, 20), width=int(6*s))

def king(open_=False, blink=False):
    s = S; W, H = 420*s, 560*s
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cx = W // 2
    # cape
    d.polygon([(cx - 120*s, 230*s), (cx + 120*s, 230*s), (cx + 175*s, 540*s), (cx - 175*s, 540*s)], fill=(196, 30, 58))
    d.polygon([(cx - 175*s, 540*s), (cx + 175*s, 540*s), (cx + 168*s, 520*s), (cx - 168*s, 520*s)], fill=(255, 255, 255))
    # body
    bw, bh = 250*s, 330*s
    b = _body(bw, bh, (255, 222, 90), (222, 160, 20), 95*s)
    im.alpha_composite(b, (cx - bw//2, 205*s)); d = ImageDraw.Draw(im)
    # wax drips
    for x, l in [(-80, 40), (-20, 60), (55, 35), (95, 50)]:
        d.rounded_rectangle([cx + x*s - 12*s, 215*s, cx + x*s + 12*s, 215*s + l*s], 12*s, fill=(255, 236, 140))
    # shine
    d.rounded_rectangle([cx - 100*s, 250*s, cx - 80*s, 420*s], 10*s, fill=(255, 246, 200, 180))
    # crown
    cy0 = 205*s
    pts = [(cx - 110*s, cy0 + 10*s), (cx - 110*s, cy0 - 70*s), (cx - 60*s, cy0 - 25*s), (cx, cy0 - 95*s), (cx + 60*s, cy0 - 25*s), (cx + 110*s, cy0 - 70*s), (cx + 110*s, cy0 + 10*s)]
    d.polygon(pts, fill=(255, 196, 0), outline=(170, 110, 0))
    d.rectangle([cx - 110*s, cy0 - 8*s, cx + 110*s, cy0 + 14*s], fill=(240, 170, 0))
    for x, c in [(-110, (230, 30, 60)), (0, (40, 120, 255)), (110, (230, 30, 60))]:
        d.ellipse([cx + x*s - 13*s, (cy0 - (95 if x == 0 else 70)*s) - 13*s, cx + x*s + 13*s, cy0 - (95 if x == 0 else 70)*s + 13*s], fill=(255, 240, 160))
    for x, c in [(-60, (230, 30, 60)), (0, (30, 190, 110)), (60, (40, 120, 255))]:
        d.ellipse([cx + x*s - 11*s, cy0 - 8*s, cx + x*s + 11*s, cy0 + 14*s], fill=c)
    # face
    eyes(d, cx, 305*s, s, 52*s, 27*s, blink)
    d.ellipse([cx - 110*s, 330*s, cx - 70*s, 355*s], fill=(255, 150, 120, 150))
    d.ellipse([cx + 70*s, 330*s, cx + 110*s, 355*s], fill=(255, 150, 120, 150))
    # beard
    d.ellipse([cx - 95*s, 345*s, cx + 95*s, 470*s], fill=(250, 250, 250), outline=(215, 215, 225), width=3*s)
    d.ellipse([cx - 60*s, 330*s, cx - 5*s, 365*s], fill=(250, 250, 250))
    d.ellipse([cx + 5*s, 330*s, cx + 60*s, 365*s], fill=(250, 250, 250))
    mouth(d, cx, 383*s, s, 30*s, open_)
    # arms + scepter
    d.ellipse([cx - 160*s, 380*s, cx - 110*s, 430*s], fill=(240, 190, 40), outline=(180, 120, 0), width=3*s)
    d.rounded_rectangle([cx + 140*s, 230*s, cx + 154*s, 500*s], 7*s, fill=(150, 90, 20))
    d.rounded_rectangle([cx + 130*s, 190*s, cx + 164*s, 240*s], 8*s, fill=(255, 245, 220))
    flame(d, cx + 147*s, 194*s, s*0.7)
    d.ellipse([cx + 117*s, 385*s, cx + 167*s, 435*s], fill=(240, 190, 40), outline=(180, 120, 0), width=3*s)
    return im.resize((W // S, H // S), Image.LANCZOS)

def wick(open_=False, blink=False, size=1.0):
    s = S; W, H = 340*s, 470*s
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    cx = W // 2
    bw, bh = 200*s, 260*s
    top = 200*s
    b = _body(bw, bh, (110, 200, 255), (30, 105, 220), 80*s)
    im.alpha_composite(b, (cx - bw//2, top)); d = ImageDraw.Draw(im)
    for x, l in [(-55, 35), (10, 50), (60, 30)]:
        d.rounded_rectangle([cx + x*s - 10*s, top + 8*s, cx + x*s + 10*s, top + 8*s + l*s], 10*s, fill=(170, 225, 255))
    d.rounded_rectangle([cx - 82*s, top + 45*s, cx - 66*s, top + 170*s], 8*s, fill=(220, 245, 255, 170))
    # messy wick hair
    for ang in [(-40, -60), (-15, -80), (5, -90), (25, -75), (45, -55)]:
        d.line([(cx, top + 5*s), (cx + ang[0]*s, top + ang[1]*s)], fill=(45, 35, 40), width=9*s)
    flame(d, cx + 5*s, top - 82*s, s*0.75)
    # crooked crown
    c = [(cx - 70*s, top + 2*s), (cx - 78*s, top - 40*s), (cx - 45*s, top - 18*s), (cx - 20*s, top - 52*s), (cx + 2*s, top - 14*s), (cx + 26*s, top - 38*s), (cx + 22*s, top + 8*s)]
    d.polygon(c, fill=(255, 205, 40), outline=(170, 110, 0))
    eyes(d, cx, top + 105*s, s, 40*s, 26*s, blink, look=3*s)
    d.ellipse([cx - 88*s, top + 128*s, cx - 58*s, top + 148*s], fill=(255, 140, 170, 160))
    d.ellipse([cx + 58*s, top + 128*s, cx + 88*s, top + 148*s], fill=(255, 140, 170, 160))
    mouth(d, cx, top + 160*s, s, 24*s, open_)
    # arm + phone with red chart
    d.ellipse([cx - 135*s, top + 150*s, cx - 92*s, top + 193*s], fill=(80, 160, 240), outline=(20, 70, 170), width=3*s)
    d.rounded_rectangle([cx + 92*s, top + 95*s, cx + 150*s, top + 195*s], 10*s, fill=(30, 30, 40))
    d.rectangle([cx + 99*s, top + 105*s, cx + 143*s, top + 183*s], fill=(250, 250, 250))
    d.line([(cx + 102*s, top + 115*s), (cx + 115*s, top + 135*s), (cx + 125*s, top + 128*s), (cx + 140*s, top + 175*s)], fill=(230, 40, 60), width=4*s)
    d.ellipse([cx + 85*s, top + 160*s, cx + 125*s, top + 200*s], fill=(80, 160, 240), outline=(20, 70, 170), width=3*s)
    out = im.resize((int(W / S * size), int(H / S * size)), Image.LANCZOS)
    return out

def build():
    return {f"K_{o}_{b}": king(o, b) for o in (0, 1) for b in (0, 1)} | {f"W_{o}_{b}": wick(o, b) for o in (0, 1) for b in (0, 1)}

if __name__ == "__main__":
    sp = build()
    c = Image.new("RGBA", (900, 600), (120, 60, 160, 255))
    c.alpha_composite(sp["K_1_0"], (20, 20)); c.alpha_composite(sp["W_0_0"], (500, 110))
    c.save("/home/claude/tv/sprites_test.png")
