# Archived research, not part of the site build. Paths and the "load" helper are from the session that ran it.
import load,itertools,json,math,numpy as np,pandas as pd
import valuation as V
pd.set_option('display.width',250,'display.max_columns',40,'display.max_rows',300)
c,prod,res,growth=load.get(); pool=V.comp_pool(c)
gr={y:V.market_growth(c[c.year_signed<y]) for y in range(2019,2027)}
bk=pool[(pool.position=='QB')&(pool.starter_last.fillna(0)<.75)]
T=bk[bk.year_signed>=2019]
base=[bk[(bk.year_signed<t.year_signed)&(bk.year_signed>=t.year_signed-4)].apy_pct.median() for t in T.itertuples()]
def price(b):
    o=[]
    for _,t in T.iterrows():
        r=V.fair_for(t,pool,gr[int(t.year_signed)],prior_only=True,backup=b)
        o.append(np.nan if r is None else r[1]['apy_pct_mid'])
    return np.array(o)
D=T[['deal_id','player','year_signed','deal_type','years','term','age','prod_pct','apy','apy_pct']].copy(); D['base']=base
D['cur']=price(False)
dev=(D.year_signed<=2022).values
def ae(col): return np.log(D.apy_pct/col).abs()
m=lambda e: (round(float(np.expm1(e.median())),3),round(float(e.mean()),3),int(e.notna().sum()))
print('current dev',m(ae(D.cur)[dev]),'test',m(ae(D.cur)[~dev])); print('median-backup dev',m(ae(D.base)[dev]),'test',m(ae(D.base)[~dev]))
out=[]; P={}
for L,A,B in itertools.product((.2,.5,.8),(2.5,5.0),(13,19.5)):
    V.BACKUP_LEN_DECAY,V.BACKUP_AGE_BW,V.BACKUP_PROD_BW=L,A,B; P[(L,A,B)]=price(True)
    out.append(((L,A,B),m(ae(P[(L,A,B)])[dev])))
for o in sorted(out,key=lambda o:o[1][0]): print('dev',o)
best=min(out,key=lambda o:o[1][0])[0]; print('PICKED',best)
D['fb']=P[best]; json.dump(best,open('/home/claude/qbwork/best.json','w')); D.to_pickle('/home/claude/qbwork/D.pkl')
print('TEST fallback',m(ae(D.fb)[~dev]),'no price',D.fb[~dev].isna().sum())
