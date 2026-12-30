# Archived research, not part of the site build. Paths and the "load" helper are from the session that ran it.
import load,itertools,json,math,numpy as np,pandas as pd
import valuation as V
pd.set_option('display.width',250,'display.max_columns',40,'display.max_rows',300)
c,prod,res,growth=load.get(); pool=V.comp_pool(c); D=pd.read_pickle('/home/claude/qbwork/D.pkl')
t=c[c.deal_id=='10959-2026-raiders'].iloc[0]; te=D[D.year_signed>=2023]; CAP=301.2
def setb(b): V.BACKUP_LEN_DECAY,V.BACKUP_AGE_BW,V.BACKUP_PROD_BW=b
def run(b):
    setb(b); r=V.fair_for(t,pool,growth,backup=True)
    if r is None: 
        cw=V.comp_weights(t,pool,backup=True); return b,len(cw),round(V._n_eff(cw),1),None
    cm,fr,_=r; g=V.grade(t,cm,fr)
    return b,len(cm),round(fr['n_eff'],1),*(round(fr[k]*CAP/100,2) for k in('apy_pct_lo','apy_pct_mid','apy_pct_hi')),g['player_grade'],g['team_grade'],g['verdict'],round(fr['spread'],2),g['money_z']
print('PICKED',run((.2,2.5,13)))
for b in itertools.product((.2,.5,.8),(2.5,5.0),(13,19.5)): print(run(b))
setb((.2,2.5,13)); r=V.fair_for(t,pool,growth,backup=True); cm,fr,_=(r if r else (V.comp_weights(t,pool,backup=True),None,None))
x=c.set_index('deal_id').loc[cm.deal_id]; 
s=pd.DataFrame({'player':x.player.values,'team':x.team.values,'yr':x.year_signed.values,'type':x.deal_type.values,'yrs':x.years.values,'term':x.term.values,'age':x.age.values,'prod':x.prod_pct.values,'start':x.starter_last.values,'games2':x.games_last2.values,'apy':x.apy.values,'pct':x.apy_pct.values,'apy26':x.apy_pct.values*CAP/100,'gtd%':x.gtd_share.values,'w':cm.weight.values/cm.weight.sum()})
print(s.round(3).head(20).to_string())
if fr: print({k:(np.round(v,2) if not isinstance(v,list) else v) for k,v in fr.items() if k in('steps','slope','age_slope','growth','n_eff','spread','gtd_share','years','smooth_k')})
# all long deals by backups
b=pool[(pool.position=='QB')&(pool.starter_last.fillna(0)<.75)&(pool.years>=2)&(pool.year_signed>=2017)&(pool.apy_pct<9)]
b=b[(b.years>=3)|((b.apy_pct>1.2)&(b.year_signed>=2020))].sort_values('year_signed',ascending=False)
print(b.assign(apy26=b.apy_pct*CAP/100,gtd26=b.guaranteed/b.cap*CAP)[['player','team','year_signed','deal_type','years','age','prod_pct','starter_last','games_last2','apy','apy26','gtd_share','gtd26']].round(2).to_string())
lr=lambda a:np.log(D.apy_pct/a); 
e=pd.DataFrame({'y':D.year_signed,'cur':lr(D.cur),'fb':lr(D.fb),'type':D.deal_type,'yrs':D.years}); h=e[e.y>=2023]
d=(h.fb.abs()-h.cur.abs()).values; rng=np.random.default_rng(1); bs=[d[rng.integers(0,len(d),len(d))].mean() for _ in range(5000)]
print('mean diff fb-cur',d.mean().round(4),'95%',np.percentile(bs,[2.5,97.5]).round(3))
for n,mk in {'yrs>=2':h.yrs>=2,'yrs>=3':h.yrs>=3,'rookie_ext all yrs':None}.items():
    z=h[mk] if mk is not None else e[e.type=='rookie_ext']; print(n,len(z),'cur',np.expm1(z.cur.abs().median()).round(2),'fb',np.expm1(z.fb.abs().median()).round(2))
print(D[D.deal_type=='rookie_ext'].round(2).to_string())
if fr:
    q=np.percentile(h.fb.dropna(),[10,25,50,75,90]); print('held-out log miss pcts',q.round(2)); mid=fr['apy_pct_mid']*CAP/100
    print('80% / 50% price band $M',(mid*np.exp(q)).round(2)); 
    from collections import Counter
    sp=min(fr['spread'],.45); vs=[V.verdict(50+50*math.tanh(math.log(t.apy_pct/(fr['apy_pct_mid']*math.exp(x)))/sp/1.5)) for x in h.fb.dropna()]
    print('verdict spread if middle is off like past misses',{k:round(v/len(vs),2) for k,v in Counter(vs).items()})
