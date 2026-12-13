"""Hand check: lining heat after an OTSG trip (docs/OTSG_TRIP_COOLING_SURVEY.md).

Lining type, thickness and hot face temperature are assumed. Order of magnitude only.
"""
import math
A=509.; mt=74e3; ct=620.; At=96*23*math.pi*0.1143*0.5   # back half of tubes sees lining
s=5.67e-8; eps=0.6
def run(name,rho,c,th,k,Th,water,n=60):
    dx=th/n; T=[Th+(60-Th)*(i+.5)/n for i in range(n)]
    Tt=330. if water==0 else 312.; w=water; t=0; dt=min(0.4*dx*dx*rho*c/k,5.); pk=Tt;tp=0;dry=None;E1=0
    while t<12*3600:
        # exchange area: lining sees tubes through tube-back area
        q=s*eps*At*((T[0]+273.15)**4-(Tt+273.15)**4)    # W
        # surface node
        q=min(q,2*k*A/dx*(T[0]-Tt))
        f=[0]*(n+1); f[0]=-q/A
        for i in range(1,n): f[i]=k*(T[i-1]-T[i])/dx
        f[n]=10*(T[-1]-20)
        for i in range(n): T[i]+=dt*(f[i]-f[i+1])/(rho*c*dx)
        if w>0:
            w-=q*dt/1.28e6
            if w<=0: dry=t/60
        else: Tt+=q*dt/(mt*ct)
        t+=dt
        if t<=3600:E1+=q*dt
        if Tt>pk: pk,tp=Tt,t/60
    return f"{name:24s} hot face {Th} water {water/1e3:4.1f} t: first hour {E1/3.6e9:5.2f} MW avg, dry at {dry and round(dry)} min, tube peak {pk:.0f} C at {tp:.0f} min"
for Th in (900,1000):
  for w in (0,6000,13000):
    print(run("ceramic fibre 200",128,1100.,.20,.2,Th,w))
    print(run("insulating brick 230",800,1000.,.23,.3,Th,w))
    print(run("dense brick 230",2100,1000.,.23,1.3,Th,w))
D,t,P=114.3,13.49,10.0
print("hoop stress at 10 MPag, mean dia: %.0f MPa"%(P*(D-t)/(2*t)))
# bowing: tube span 23 m, front/back difference dT: sag = alpha dT L^2/(8 D)
for L in (3,5):
  print("span",L,"m, 50 C side to side: bow %.0f mm"%(14e-6*50*L*L/(8*0.1143)*1e3))
