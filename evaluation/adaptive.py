"""Offline layout experiment for standard ruled GST tables. No amounts used for localization."""
from geom import table,rows,spans,bands
import numpy as np
import cv2 as cv
class Layout:
 def __init__(self,im,n,kind):
  self.im=im
  self.rect,self.mask,self.d,self.yy=table(im,n)
  self.w=im.shape[1]
  lines=rows(self.mask,self.d)
  inside=[(a,b) for a,b in lines if b<=self.d+2]
  self.footer=[(a,b) for a,b in lines if a>=self.d+2]
  if len(inside) not in (n,n+1):raise ValueError("row count")
  self.lines=inside[-n:]
  self.names=['price','base','rate']+(['cgst','sgst'] if kind=='SPLIT' else ['igst'])
  self.edges=None
  raw=[]
  for a,b in self.lines:
   arr=self.mask[a:b].sum(0)
   xx=[(l,r)for l,r in bands(arr>=1,round(self.w*.009)) if r-l>=.0035*self.w and l>.40*self.w and r<.94*self.w]
   if len(xx)>=len(self.names):
    raw.append([r for l,r in xx[-len(self.names):]])
  if len(raw)>0:
   self.edges=np.median(raw,axis=0)
 def get(self,key):
  w=self.w
  if key.startswith('row'):
   tag,col=key.split('.')
   if self.edges is None or col not in self.names: return
   a,b=self.lines[int(tag[3:])-1]
   j=self.names.index(col)
   if not np.all(np.diff(self.edges)>.028*w) or self.edges[-1]<.77*w:return
   lo=self.edges[j-1]+.008*w if j else self.edges[j]-.115*w
   hi=min(w,self.edges[j]+.013*w)
   pieces=[(l,r) for l,r in bands(self.mask[a:b].sum(0)>=1,round(w*.009)) if r>lo and l<hi and r-l>=.0035*w]
   if not pieces:return
   l,r=min(pieces,key=lambda e:abs(e[1]-self.edges[j]))
   if abs(r-self.edges[j])>.019*w or l<lo-.005*w:return
  else:return
  h=b-a; x=int(max(0,l-max(2,round(.36*h)))); u=int(min(w,r+max(2,round(.36*h))))
  # Return the natural, unwarped pixels with extra room at both ends.
  y=max(0,round(self.yy[a,x:u].min())-max(2,round(.34*h)))
  v=min(self.im.shape[0],round(self.yy[b,x:u].max())+max(2,round(.34*h)))
  return [x,y,u,v]
