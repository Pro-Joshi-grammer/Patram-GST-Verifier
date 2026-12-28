import cv2 as cv,numpy as np
cv.setNumThreads(1)
def lines(im):
 h,w=im.shape
 ll=cv.createLineSegmentDetector(cv.LSD_REFINE_NONE).detect(im)[0]
 m=[]
 for x,y,u,v in ll.reshape(-1,4):
  if x>u:x,y,u,v=u,v,x,y
  if u-x<.56*w or abs(v-y)>.17*w or y>h*.72 or y<h*.05:continue
  if any(abs((y+v)/2-l[1])<4 for l in m):continue
  m.append([x,(y+v)/2,u,y,v])
 return sorted(m,key=lambda a:a[1])
def table(im,n):
 h,w=im.shape
 ll=lines(im)
 def at(l,x):
  a,b,u,y,v=l
  return y+(x-a)*(v-y)/(u-a)
 def score(i,j):
  a,b=ll[i],ll[j]
  delta=(at(b,.5*w)-at(a,.5*w))/w
  return abs(np.log(max(.0001,delta)/(.026*(n+.7))))+ abs(at(a,.5*w)/h-.25)*5 - (b[2]-b[0]+a[2]-a[0])/w*.6
 _,i,j=min((score(i,j),i,j) for i in range(len(ll))for j in range(i+1,len(ll)))
 a,b=ll[i],ll[j]
 dist=round(at(b,.5*w)-at(a,.5*w))
 y,x=np.indices((dist+int(.22*w),w),np.float32)
 yy=at(a,x)+(at(b,x)-at(a,x))*y/dist
 rect=cv.remap(im,x,yy,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
 gray=cv.divide(rect,cv.GaussianBlur(rect,(0,0),5),scale=240)
 mask=gray<200
 for kernel in [(round(w*.048),1),(1,round(w*.036))]:
  rule=cv.morphologyEx(mask.astype('uint8'),cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_RECT,kernel))
  mask[cv.dilate(rule,np.ones((3,3),'uint8'))>0]=False
 mask[:3]=0
 mask[:,int(.94*w):]=0
 return rect,mask,dist,yy
def bands(ar,gap=1):
 idx=np.where(ar)[0]
 if len(idx)==0:return []
 return [(int(a[0]),int(a[-1])+1)for a in np.split(idx,np.where(np.diff(idx)>gap)[0]+1)]
def rows(mask,d):
 w=mask.shape[1]
 ink=mask[:,round(.53*w):].sum(1)
 spans=[(a,b)for a,b in bands(ink>w*.012,3) if b-a>=w*.004]
 return spans
def spans(mask,a,b):
 w=mask.shape[1]
 return [(i,j) for i,j in bands(mask[a:b].sum(0)>=1,round(.006*w)) if i>.40*w and j-i>.004*w]
