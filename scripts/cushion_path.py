"""Deterministic centre paths in metres. A shot for editing practice, not an aiming simulator."""
import math as m

HZ=120
R=.05715/2
X,Y=1.27,.635
O=(-.37,-.145)
DROP=(1.266,-.631)
TIP,HIT,RAIL,FALL=120,168,264,496
EY=.82
EB=.96
yaw=m.atan2(Y-R-O[1]+(Y-R-DROP[1])/EY,DROP[0]-O[0])
s,c=m.sin(yaw),m.cos(yaw)
u=(c,s)
v=(s,-c)


def add(p,w,t):
    return (p[0]+t*w[0],p[1]+t*w[1])


def norm(p):
    return m.hypot(*p)


def unit(p):
    return (p[0]/norm(p),p[1]/norm(p))


# Solve departure speed and one constant rolling deceleration for the two durations.
K=add(O,u,(Y-R-O[1])/s)
after=unit((c,-s*EY))
q=norm((c,-s*EY))
t1,t2=(RAIL-HIT)/HZ,(FALL-RAIL)/HZ
d1,d2=m.dist(O,K),m.dist(K,DROP)
drag=2*(q*d1/t1-d2/t2)/(q*t1+t2)
speed=d1/t1+.5*drag*t1
rebound=(speed-drag*t1)*q
exit_speed=rebound-drag*t2
assert 0<drag<.2 and exit_speed>0
# Equal masses. An oblique hit leaves tangential velocity and a small normal component.
a=yaw-.22
approach=(m.cos(a),m.sin(a))
vin=speed*2/(1+EB)/m.cos(yaw-a)
side=vin*m.sin(yaw-a)
normal=vin*m.cos(yaw-a)-speed
drift=(side*s+normal*c,-side*c+normal*s)
contact=add(O,u,-2*R)
ta=(HIT-TIP)/HZ
start=add(contact,approach,-ta*(vin+.5*drag*ta))
assert abs(start[1])+R<Y


def travel(v,t):
    t=min(max(0.,t),v/drag)
    return t*(v-.5*drag*t)


def position(f):
    t=(f-HIT)/HZ
    white_s=travel(vin+drag*ta,t+ta) if t<0 else m.dist(start,contact)
    white_after=travel(norm(drift),t)
    w=add(add(start,approach,white_s),unit(drift),white_after)
    leg=travel(speed,min(t,t1))
    back=travel(rebound,min(t-t1,t2))
    obj=add(add(O,u,leg),after,back)
    h=max(0.,(f-FALL)/HZ)
    # The lip ends here. Limit horizontal travel inside the dark pocket.
    obj=add(obj,after,.048*(1-m.exp(-exit_speed*h/.048)))
    return dict(white=(*w,R),gold=(*obj,R-min(.23,4.905*h*h)),
                rolls=(white_s,white_after,leg,back))


def shot(n):
    """Zero-based delivery frames to source ticks, camera and playback divisor."""
    if not 0<=n<480:
        raise ValueError(n)
    if n<150:return n*4,'A',1
    if n<234:return 120+n-150,'B',4
    if n<346:return 204+n-234,'C',4
    return 316+2*(n-346),'D',2


def schedule():
    for n in range(480):
        f,cam,div=shot(n)
        yield dict(n=n,f=f,cam=cam,div=div,**position(f))


if __name__=='__main__':
    print('start, hit, bank, drop',start,contact,K,DROP)
    print('speed, rebound, exit, rolling decel',speed,rebound,exit_speed,drag)
    print('residual',drift)
    for f in (TIP,HIT,RAIL,FALL):
        print(f,[(r['n'],r['cam']) for r in schedule() if r['f']==f])
