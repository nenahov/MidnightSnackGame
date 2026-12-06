from PIL import Image
from PIL import ImageDraw
from PIL import ImageFont

img = Image.open("1.jpg")
draw = ImageDraw.Draw(img)
# font = ImageFont.truetype(<font-file>, <font-size>)
font = ImageFont.truetype("ofont.ru_Kablammo.ttf", 150)
# draw.text((x, y),"Sample Text",(r,g,b))
draw.text((250, 180), "3754", (0, 10, 10), font=font)
img.save('sample-out.jpg')
