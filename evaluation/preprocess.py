from PIL import Image,ImageOps,ImageFilter
def prepare(im,bb):
 x,y,u,v=bb
 chip=ImageOps.autocontrast(im.crop(bb),cutoff=1)
 size=max(2,min(9,round(80/chip.height)))
 big=chip.resize((size*chip.width,size*chip.height),Image.Resampling.LANCZOS)
 big=big.filter(ImageFilter.UnsharpMask(2,95,2))
 pad=max(0,round((big.width-5*size)/.64-big.width)//2)
 return ImageOps.expand(big,(pad,round(.12*big.height)),fill=255)
