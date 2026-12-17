"""Korean figures for the separate Mol2Mol follow-up. No external visual assets."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
import numpy as np
import pandas as pd
from analogue_summary import OUT, EXP, read

navy='#16334C'
teal='#007B70'
blue='#3C71AB'
orange='#AE5121'
muted='#506678'
grey='#B4C1CF'
grid='#E0E8EF'
font_manager.findfont('Malgun Gothic',fallback_to_default=False)
plt.rcParams.update({'font.family':'Malgun Gothic','font.size':11,'axes.unicode_minus':False,
    'text.color':navy,'axes.labelcolor':navy,'xtick.color':muted,'ytick.color':muted,
    'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#BDC9D3',
    'axes.titleweight':'bold','axes.titlepad':12,'axes.labelpad':7,'axes.titlecolor':navy,
    'xtick.major.size':0,'ytick.major.size':0,'legend.frameon':False,'legend.fontsize':10})

def canvas(title,subtitle,foot):
    fig=plt.figure(figsize=(13,6.45),dpi=100,facecolor='white')
    fig.suptitle(title,x=.055,y=.968,ha='left',fontsize=20,fontweight='bold')
    fig.text(.055,.866,subtitle,color=muted,fontsize=11.5)
    fig.add_artist(plt.Line2D([.055,.95],[.831,.831],transform=fig.transFigure,color=grid,lw=1.2))
    fig.text(.055,.036,foot,fontsize=10,color=muted)
    a,b=fig.subplots(1,2,gridspec_kw={'width_ratios':[1.13,1]})
    fig.subplots_adjust(left=.085,right=.949,wspace=.32,bottom=.18,top=.728)
    for ax in [a,b]:
        ax.set_axisbelow(True)
        ax.grid(axis='x',color=grid,linewidth=.7)
    return fig,a,b

def save(fig,path):
    fig.savefig(path,dpi=300,facecolor='white')
    plt.close(fig)

def screening(x,failed,path):
    n=len(x)
    both=x.joint_pass.sum()
    fig,a,b=canvas(f'유사체 {n}개 중 {both}개가 활성·ADMET 기준을 모두 충족',
        f'활성만 충족 {sum(x.activity_pass & ~x.admet_pass)}개     |     ADMET만 충족 {sum(~x.activity_pass & x.admet_pass)}개     |     두 기준 모두 미충족 {sum(~x.activity_pass & ~x.admet_pass)}개',
        '두 모델의 예측 pIC50이 모두 6 이상이고 절대 차이가 1.5 이하이면 활성 기준을 충족한다. ADMET 미충족 사유는 한 유사체에 여러 개가 해당할 수 있다.')
    a.set_title('두 활성 모델의 예측 비교',loc='left')
    a.grid(axis='y',color=grid,lw=.7)
    for v in [a.axvline,a.axhline]: v(6,color=muted,ls='--',lw=1)
    a.set(xlim=(4.9,8.2),ylim=(4.9,7.65),xlabel='AttentiveFP 예측 pIC50',ylabel='ExtraTrees 예측 pIC50')
    for mask,c,lab,marker in [(~x.admet_pass,grey,'ADMET 미충족','o'),(x.admet_pass & ~x.activity_pass,blue,'ADMET만 충족','s'),(x.joint_pass,teal,'모두 충족','o')]:
        a.scatter(x.loc[mask,'gnn_pIC50_mean'],x.loc[mask,'ecfp_extratrees_pIC50'],s=32,color=c,
                  edgecolor='white',linewidth=.45,alpha=.86,marker=marker,label=lab)
    a.legend(loc='upper left',fontsize=9.4,handletextpad=.25,labelspacing=.35)
    b.set_title('ADMET 기준별 미충족 건수',loc='left')
    labels={'hERG':'hERG ≥ 0.5','DILI':'DILI ≥ 0.7','AMES':'AMES ≥ 0.5','logP':'logP 범위 밖','logS':'logS < -5'}
    names=sorted((k for k,v in failed.items() if v),key=lambda k:-failed[k])
    vals=np.array([failed[k] for k in names])
    b.barh(np.arange(len(vals)),vals,height=.51,color=[orange]+[blue]*(len(vals)-1))
    for i,v in enumerate(vals): b.text(v+1.6,i,f'{v}개  ({v/n:.1%})',va='center',fontsize=10.5)
    b.set_yticks(range(len(vals)),[labels[k] for k in names])
    b.invert_yaxis()
    b.set(xlim=(0,100),xlabel='유사체 수 (개)')
    b.spines['left'].set_visible(False)
    save(fig,path)

def docking(x,s,path):
    d=x[x.dock_available]
    parent=pd.read_csv(EXP/'expanded_screen/expected/pareto_scenarios.csv').query("id=='CHEMBL4931814'").iloc[0]
    fig,a,b=canvas(f'유사체 {len(d)}개의 docking 예측과 scaffold별 선별 결과',
        f'기존 조건 {sum(x.dock_status=="standard")}개     |     입력 구조 사용 {x.supplementary.sum()}개     |     docking 제외 {len(x)-len(d)}개     |     대표 pose의 22개 검사 통과 {x.pose_pass.sum()}개',
        '점 하나는 유사체 하나를 나타낸다. 별은 기존 모화합물의 참조값이다. 오른쪽은 scaffold별 유사체 수다. 유사체가 하나인 scaffold는 합산했다.')
    a.set_title('활성 예측과 GNINA 친화도 예측',loc='left')
    a.grid(axis='y',color=grid,lw=.7)
    for mask,c,label in [(~d.joint_pass,grey,'기준 미충족'),(d.joint_pass,teal,'활성·ADMET 충족')]:
        a.scatter(d.loc[mask,'gnn_pIC50_mean'],d.loc[mask,'best_CNNaffinity'],s=34,color=c,edgecolor='white',linewidth=.45,alpha=.9,label=label)
    a.scatter(parent.gnn_pIC50_mean,parent.best_CNNaffinity,s=195,marker='*',facecolor=orange,edgecolor='white',lw=.8,label='모화합물',zorder=4)
    a.set(xlabel='AttentiveFP 예측 pIC50',ylabel='GNINA CNNaffinity')
    a.margins(y=.17)
    a.legend(loc='upper left',ncol=3,handletextpad=.13,columnspacing=.75,fontsize=9.3)
    b.set_title(f'Scaffold {len(s)}종의 유사체 구성',loc='left')
    rows=[(r.scaffold_id,r.n,r.joint_pass_n) for r in s[s.n>=4].itertuples()]
    for lo,hi,name in [(2,3,'2~3개'),(1,1,'1개')]:
        block=s[s.n.between(lo,hi)]
        rows.append((f'{name}씩 {len(block)}종',block.n.sum(),block.joint_pass_n.sum()))
    assert sum(v for _,v,_ in rows)==len(x)
    for i,(name,n,v) in enumerate(rows):
        b.barh(i,n,color=grey,height=.54)
        b.barh(i,v,color=teal,height=.54)
        b.text(n+1.6,i,f'{v} / {n}',va='center',fontsize=10)
    b.set_yticks(range(len(rows)),[name for name,_,_ in rows])
    b.invert_yaxis()
    b.set(xlabel='활성·ADMET 동시 충족 / 전체 (개)',xlim=(0,130))
    b.spines['left'].set_visible(False)
    save(fig,path)

if __name__=='__main__':
    results=pd.read_csv(OUT/'analogue_results.csv')
    s=pd.read_csv(OUT/'scaffold_summary.csv')
    screening(results,read(OUT/'summary.json')['admet_failure_counts_overlapping'],OUT/'01_activity_admet.png')
    docking(results,s,OUT/'02_docking_scaffolds.png')

