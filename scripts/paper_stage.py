"""Cut shapes, tint their fibres, stack sheets and photograph an original paper forest.
World coordinates use a 1280 x 720 reference gate. No external artwork or assets.
"""

import math
import re

import cv2
import numpy as np

W,H = 1280,720
CENTER = np.array([640.,360.])
PIN = (510,387)
NOSE = (685,354)
EAR = (489,292)
TAIL = (402,549)
DARK = '#231b31'
CREAM = '#ffedbc'


def rgb(hexcode):
    return np.array(list(bytes.fromhex(hexcode.lstrip('#'))),np.float32)


def rotate(points,pivot,deg):
    r = math.radians(deg)
    m = np.array([[math.cos(r),math.sin(r)],[-math.sin(r),math.cos(r)]])
    return (np.asarray(points)-pivot)@m+pivot


def path(d):
    """Small absolute M/L/Q/C path reader. Last point closes to the first."""
    tok = iter(re.findall(r'[MLQC]|-?\d+\.?\d*',d))
    def point():
        return np.array([float(next(tok)),float(next(tok))])
    pts=[]
    for op in tok:
        if op in ('M','L'):
            pts.append(point())
        else:
            a,b,c = pts[-1],point(),point()
            t = np.linspace(0,1,25)[1:,None]
            if op=='C':
                e=point()
                pts.extend((1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*e)
            else:
                pts.extend((1-t)**2*a+2*t*(1-t)*b+t*t*c)
    return np.asarray(pts)


def oval(x,y,rx,ry,angle=0):
    theta=np.linspace(0,2*np.pi,64,endpoint=False)
    return rotate(np.stack((x+rx*np.cos(theta),y+ry*np.sin(theta)),1),(x,y),angle)


class Sheet:
    def __init__(self):
        self.shapes=[]

    def add(self,points,c):
        self.shapes.append((path(points) if isinstance(points,str) else np.asarray(points,float),c))
        return self

    def dot(self,x,y,r,c,ry=None,angle=0):
        return self.add(oval(x,y,r,ry or r,angle),c)

    def line(self,x,y,u,v,w,c):
        d=np.array([v-y,x-u])
        d=d*w/(2*max(1,np.linalg.norm(d)))
        a,b=np.array([x,y]),np.array([u,v])
        return self.add([a-d,a+d,b+d,b-d],c)

    def leaf(self,x,y,angle,length,width,color,vein=None):
        t=np.linspace(0,1,12)
        dx=width*(np.sin(t*math.pi)**.9)
        dy=t*length
        pts=np.vstack((np.stack((dx*.48,-dy),1),np.stack((-dx[::-1]*.52,-dy[::-1]),1)))
        pts[:,0]+=width*.22*(pts[:,1]/length)**2
        pts=rotate(pts,(0,0),angle)+[x,y]
        self.add(pts,color)
        if vein:
            self.line(x,y,*((pts[11]-[x,y])*.69+[x,y]),1.5,vein)
        return self


def grain(rng,h,w):
    # The fibre map is generated once in paper coordinates, never per exposure.
    z=rng.standard_normal((h,w),dtype=np.float32)*.047
    for size,amp in [(4,.029),(27,.025),(97,.023)]:
        z+=amp*cv2.resize(rng.standard_normal((h//size+2,w//size+2),dtype=np.float32),
                           (w,h),interpolation=cv2.INTER_CUBIC)
    return z


class Piece:
    def __init__(self,sheet,seed=37,scale=2,depth=1,shade=1):
        self.scale,self.depth=scale,depth
        pts=np.concatenate([p for p,_ in sheet.shapes])
        self.origin=np.floor(pts.min(0))-26
        w,h=np.ceil((pts.max(0)-self.origin+26)*scale).astype(int)
        rgba=np.zeros((h,w,4),'uint8')
        for p,c in sheet.shapes:
            coords=np.rint((p-self.origin)*scale).astype('int32')
            cv2.fillPoly(rgba,[coords],tuple(map(int,rgb(c)))+(255,),cv2.LINE_AA)
        alpha=rgba[:,:,3].copy()
        rng=np.random.default_rng(seed)
        fibre=grain(rng,h,w)
        light=1.05-.105*np.linspace(0,1,h,dtype=np.float32)[:,None]+fibre
        face=rgba[:,:,:3].astype(np.float32)*light[:,:,None]
        edge=cv2.subtract(alpha,cv2.erode(alpha,np.ones((3,3),'uint8')))
        face+=edge[:,:,None]*.23
        # Thin lit cut edge at top left. A short contact shadow and a larger offset penumbra.
        ridge=cv2.subtract(alpha,np.roll(alpha,(scale,scale),(0,1)))
        face+=ridge[:,:,None]*.145
        if shade:
            tight=cv2.GaussianBlur(np.roll(alpha,(2*scale,scale),(0,1)),(0,0),1.35*scale)
            soft=cv2.GaussianBlur(np.roll(alpha,(6*scale,3*scale),(0,1)),(0,0),3.8*scale)
            sh=(.26*tight+.43*soft)*shade
            sh*=1-alpha.astype(np.float32)/255
            face+=sh[:,:,None]*np.array([.018,.026,.064],np.float32)
            rgba[:,:,3]=np.minimum(255,alpha+sh)
        rgba[:,:,:3]=np.clip(face,0,255).astype('uint8')
        self.im=rgba

    def print(self,canvas,cam,theta=0,pivot=(0,0),shift=(0,0),gain=1):
        # Off-axis projection of parallel planes at different distances.
        dx,dy,zoom=cam
        parallax=self.depth
        factor=1/(1-(1-1/zoom)*parallax)
        g=canvas.shape[1]/W
        angle=math.radians(theta)
        rot=np.array([[math.cos(angle),-math.sin(angle)],[math.sin(angle),math.cos(angle)]])
        m=rot*(factor*g*gain/self.scale)
        pos=rot@(self.origin-pivot)*gain+pivot+np.asarray(shift)
        start=g*(CENTER+factor*(pos-CENTER-np.array([dx,dy])*parallax))
        h,w=self.im.shape[:2]
        corners=np.array([[0,0],[w,0],[0,h],[w,h]])@m.T+start
        x,y=np.maximum(0,np.floor(corners.min(0)).astype(int))
        u,v=np.minimum(canvas.shape[1::-1],np.ceil(corners.max(0)).astype(int))
        if u<=x or v<=y:
            return
        local=cv2.warpAffine(self.im,np.column_stack((m,start-[x,y])),(u-x,v-y),flags=cv2.INTER_LINEAR)
        patch=canvas[y:v,x:u]
        inv=cv2.cvtColor(255-local[:,:,3],cv2.COLOR_GRAY2RGB)
        cv2.add(cv2.multiply(patch,inv,scale=1/255),local[:,:,:3],dst=patch)


def fox():
    """Each sheet is a separate articulated cutout. All layers share one coordinate system."""
    tail=Sheet().add('M422 527 C326 529 313 467 280 414 Q272 398 264 393 L266 410 Q233 357 166 345 L181 359 Q135 338 93 363 Q132 374 144 423 L130 415 Q133 445 158 466 L143 462 C183 579 306 642 431 591 Q473 567 422 527','#e64920')
    tail.add('M159 467 L143 462 Q178 553 265 584 Q348 621 432 590 L423 573 Q239 596 159 467','#ad2926')
    tail.add('M93 363 Q135 338 181 359 L166 345 Q212 353 235 378 L225 410 L206 393 L194 433 L179 416 L167 466 L144 448 L130 415 L144 423 Q132 374 93 363',CREAM)
    tail.add('M215 414 Q229 439 248 451 L228 425','#ff943c').add('M222 459 Q252 495 295 522 Q251 490 222 459','#ff882d')
    far=Sheet().add('M469 392 Q535 421 551 551 L568 557 Q586 565 578 584 L497 585 L453 467','#a13024')
    far.add('M534 537 Q548 554 567 557 Q587 566 578 584 L522 585','#4b2230')
    body=Sheet().add('M489 347 C470 405 325 395 324 535 Q315 572 339 597 L520 597 Q554 551 548 456 L566 454 L546 415 L569 420 Q551 362 489 347','#ef5620')
    body.add('M326 547 Q338 459 406 458 C477 458 468 563 432 568 L379 579 L361 596 L337 596 Q322 571 326 547','#d43820')
    body.add('M350 513 Q355 480 388 471 Q364 484 350 513','#ff9434')
    body.add('M443 388 Q438 462 515 530 L507 508 L536 522 L533 490 L548 499 L547 456 L566 454 L546 415 L569 420 Q551 362 489 347',CREAM)
    body.add('M401 569 Q463 556 483 587 L485 598 L373 598 Q374 582 401 569','#59222b')
    leg=Sheet().add('M474 443 Q493 430 514 455 L504 462 L518 468 L508 475 Q514 519 519 558 L543 570 Q556 578 550 600 L480 600 Q466 547 464 492 Q460 457 474 443','#f15b21')
    leg.add('M470 541 L485 551 L488 540 L502 550 L517 538 L519 558 L543 570 Q556 578 550 600 L480 600','#40202d')
    leg.line(528,585,532,598,2,'#efa85b').line(538,585,542,597,2,'#efa85b')
    rear=Sheet().add('M510 288 Q562 227 596 223 Q596 255 574 319','#aa3023')
    rear.add('M561 244 Q579 226 596 223 Q595 248 587 263','#352034')
    ear=Sheet().add('M448 329 Q422 251 442 190 Q506 217 529 297','#f76921')
    ear.add('M433 233 Q433 210 442 190 Q465 200 486 219 L469 220 L467 227 L455 221','#301b2d')
    ear.add('M457 303 Q441 263 451 229 Q494 254 503 300','#a32d2e')
    ear.add('M468 300 L462 254 L477 277 L477 264 L491 286','#ffb45e')
    head=Sheet().add('M402 373 Q427 353 429 328 Q459 267 515 268 Q572 267 602 312 L637 338 L685 350 Q654 389 543 410 Q514 438 451 421 L468 409 L405 409 L429 392 L395 397 L412 384','#ff7126')
    head.add('M402 373 Q427 353 429 328 Q450 294 475 280 Q448 325 480 353 L457 367 L487 385 L418 391 L395 397 L412 384','#e94a21')
    head.add('M406 409 L429 392 L411 394 Q446 382 472 355 Q519 339 556 377 Q578 363 612 356 Q646 348 682 352 Q654 389 543 410 Q514 438 451 421 L468 409',CREAM)
    head.add('M490 396 Q518 408 548 394 L533 405 L542 410 Q501 410 490 396','#ffc979')
    head.add('M614 378 Q635 373 645 364 Q644 377 614 378',DARK)
    head.add('M665 350 Q675 343 688 349 Q691 358 678 362 Q671 362 665 350',DARK)
    head.dot(681,351,2.1,'#f9e5c4')
    for x,y in ((537,359),(546,362),(544,353)):
        head.dot(x,y,2.5,'#af2922')
    for x,y in ((516,290),(499,296),(531,300)):
        head.leaf(x,y,135,14,5,'#ffb852')
    head.dot(570,333,14,'#fb9938',16)
    for name,s in [('tail',tail),('far',far),('body',body),('leg',leg),('rear',rear),('ear',ear),('head',head)]:
        yield name,s


def tree(s,x,y,height,c,detail):
    a=height/300
    s.add(np.array([[0,-300],[-45,-194],[-25,-203],[-70,-116],[-43,-125],[-98,-19],[-15,-42],[-13,4],[13,4],[15,-40],[88,-27],[40,-135],[66,-121],[19,-211],[46,-194]])*a+[x,y],c)
    if detail:
        s.line(x,y,x,y-242*a,a*4,detail)
        for j in range(5):
            m=y-(57+j*30)*a
            s.line(x,m,x-(36-j*4)*a,m-30*a,2*a,detail)
            s.line(x,m+10,x+(33-j*4)*a,m-10*a,2*a,detail)


def sprig(s,x,y,angle,length,c,accent):
    end=rotate([x,y-length],(x,y),angle)
    s.line(x,y,*end,3,c)
    for j in range(6):
        t=j*.15
        base=np.array([x,y])*(1-t)+end*t
        for side in (-1,1):
            s.leaf(*base,angle+side*(63-3*j),length*(.49-j*.053),length*(.119-.01*j),c,accent if j<3 else None)
    s.leaf(*end,angle,length*.19,length*.064,c)


def flower(s,x,y,w,c):
    for j in range(5):
        s.leaf(x,y,j*72,w,w*.58,c)
    s.dot(x,y,w*.27,'#ffc96b')


def woods():
    rng=np.random.default_rng(321)
    moon=Sheet().dot(960,171,95,'#ffda88').dot(958,169,90,'#ffebad')
    for _ in range(148):
        x,y=rng.uniform(-80,1360),rng.uniform(-50,400)
        if math.hypot(x-960,y-171)<100: continue
        r=rng.uniform(.65,2.3)
        moon.dot(x,y,r,'#f7dc94')
        if r>2.15:
            moon.dot(x,y,1.0,'#ffdf8c',6).dot(x,y,5,'#ffdf8c',1.0)
    yield Piece(moon,3,1,.14,.08)
    ridge=Sheet().add('M-180 340 Q10 125 190 196 C380 254 435 424 676 346 Q768 302 893 261 Q1044 224 1110 283 L1480 130 L1480 850 L-180 850','#337991')
    for i in range(31):
        x=i*54-100
        tree(ridge,x,400+65*math.sin((x-334)/182),rng.uniform(65,120),'#337991',None)
    yield Piece(ridge,6,1,.32,.58)
    hills=Sheet().add('M-180 282 Q115 337 260 393 C469 470 643 302 907 384 Q1100 424 1430 244 L1480 860 L-180 860','#16556b')
    for x,y,h in [(79,434,370),(184,439,336),(249,445,210),(314,438,165),(781,439,125),(983,405,115),(1080,440,216),(1179,431,327),(1274,377,282)]:
        tree(hills,x,y,h,'#16556b','#23667a')
    yield Piece(hills,10,1,.48,.75)
    lower=Sheet().add('M-210 414 C156 326 215 492 598 486 C800 487 1022 366 1480 399 L1500 850 L-200 850','#103d52')
    for x,y,h in [(25,538,440),(192,482,243),(882,473,189),(995,461,204),(1129,429,350),(1275,502,483)]:
        tree(lower,x,y,h,'#103d52','#1a5160')
    for _ in range(52):
        x=rng.uniform(-10,1390)
        lower.dot(x,491+46*math.sin(x/245),rng.uniform(20,77),'#103d52')
    yield Piece(lower,56,1,.69)
    bank=Sheet().add('M-180 547 Q233 610 430 572 C653 530 767 597 978 533 Q1290 474 1450 409 L1450 870 L-180 870','#166069')
    for x,y,a,l in [(162,595,-60,144),(252,619,16,85),(627,558,-14,94),(691,570,13,66),(959,564,24,147),(1034,545,-11,128),(1143,523,34,225)]:
        sprig(bank,x,y,a,l,'#216b70','#4c9592')
    for _ in range(130):
        x,y=rng.uniform(0,1280),rng.uniform(565,700)
        bank.leaf(x,y,rng.uniform(-50,63),rng.uniform(10,31),rng.uniform(3,9),'#247979')
    yield Piece(bank,19,1,.92)
    front=Sheet().add('M-220 504 Q180 567 268 639 C430 683 597 661 766 602 Q1131 487 1510 536 L1510 860 L-220 869','#0a303f')
    for x,y,a,l in [(118,588,13,132),(80,635,-15,272),(238,676,-52,165),(751,625,36,127),(873,588,-27,132),(1016,590,35,148),(1288,549,-32,160)]:
        sprig(front,x,y,a,l,'#08505a','#338689')
    for _ in range(24):
        x=rng.uniform(100,1280)
        y=640-59*math.cos((x-1060)/160)+rng.uniform(0,55)
        if 265<x<718: continue
        front.line(x,y+56,x-3,y,2,'#83b997')
        flower(front,x-3,y,rng.uniform(6,15),str(rng.choice(['#ffe0a2','#6bc0b3','#ef915b'])))
    yield Piece(front,80,1,1.17)
    frame=Sheet()
    for x,sign in ((-8,1),(1292,-1)):
        frame.add(np.array([[-190,-190],[64,-190],[37,51],[203,-80],[280,-41],[92,98],[28,159],[51,495],[134,812],[-200,852]])*[sign,1]+[x,0],'#091d31')
        for j in range(9):
            u=x+sign*(32+42*j)
            v=103-35*j+8*math.sin(j)
            frame.leaf(u,v,sign*(103+j*3),rng.uniform(84,178),rng.uniform(40,76),'#0c3245','#185166')
            frame.leaf(u,v+7,sign*rng.uniform(156,210),rng.uniform(55,103),rng.uniform(35,62),'#0a293f')
    frame.add('M-200 678 Q440 765 832 701 Q1130 670 1500 538 L1500 985 L-200 985','#081f31')
    for _ in range(34):
        x=rng.uniform(-100,1490)
        frame.leaf(x,738-85*max(0,x-680)/600,rng.uniform(-74,72),rng.uniform(45,169),rng.uniform(25,76),'#0a2534','#0d3848')
    yield Piece(frame,108,1,1.39)
