"""Draws NOVA's app icon (a glowing blue orb) to nova.ico."""
from PIL import Image, ImageDraw, ImageFilter

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((22, 22, 234, 234), fill=(59, 130, 246, 120))
img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(14)))
d = ImageDraw.Draw(img)
d.ellipse((58, 58, 198, 198), fill=(59, 130, 246, 255))
d.ellipse((86, 80, 138, 120), fill=(125, 180, 250, 255))
img.save("nova.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote nova.ico")
