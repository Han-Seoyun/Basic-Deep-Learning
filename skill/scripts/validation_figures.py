"""Replay new research panels and construct the compact evidence actually sent to Solar."""
from pathlib import Path
import argparse, hashlib, json, tempfile
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from rdkit import Chem
from rdkit.Chem import Draw
# Data and stored image checks must also work without the reference renderer.
REFERENCE_RENDERER=Path("C:/Windows/Fonts/malgun.ttf").is_file()
if REFERENCE_RENDERER:
    from figures import BLUE, TEAL, RED, INK, KOREAN_FONT

ROOT=Path(__file__).resolve().parents[2]
EXP=ROOT/"experiment"
OUT=EXP/"validation_figures"
ROB="robustness/"
CV="validation_cv/"
BEN="benchmark/"
DOCK="docking_controls/"
G,T="gnn_pIC50_mean","ecfp_extratrees_pIC50"
def read(p):
    return pd.read_csv(EXP/p)
def load(p):
    return json.loads((EXP/p).read_bytes())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p, obj):
    p.write_bytes((json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode())
def frame(title,sub,h=4.7):
    f=plt.figure(figsize=(10.6,h))
    f.suptitle(title,x=.035,y=.966,ha='left',fontsize=18,weight='bold')
    f.text(.035,1-.85/h,sub,fontsize=11)
    return f
def clean(ax,axis="x"):
    ax.grid(axis=axis,lw=.7)
    ax.tick_params(length=0,pad=5)
    ax.spines[['left','bottom']].set_visible(False)

def sensitivity():
    d=read(ROB+'threshold.csv')
    d=d[d.activity=='AttentiveFP']
    f=frame('유사도 기준과 선별 순서에 따른 후보 수','각 Pareto 집합에서 최근접 학습 분자와의 Tanimoto similarity가 기준 이상인 구조를 집계했다.',4.95)
    for ix,(scope,col,label) in enumerate([('initial',BLUE,'최초 선별'),('followup',TEAL,'Mol2Mol')]):
        ax=f.add_axes([.08+ix*.493,.226,.39,.455])
        v=d[(d.scope==scope)&d.threshold.between(.37,.43)]
        # The path changes at actual molecule similarities, not a linear interpolation of sampled counts.
        if not ix:
            src=read('research_analysis/pareto_scenarios.csv')
            sim=src.loc[src.front_activity_docking_admet,'nearest_train_tanimoto']
        else:
            src=read('analogue_evaluation/analogue_results.csv')
            sim=src.loc[src.pareto_6,'nearest_train_tanimoto']
        xs=np.unique(np.r_[.37,.43,sim[sim.between(.37,.43)].values])
        ys=[(sim>=x).sum() for x in xs]
        ax.step(xs,ys,where='pre',lw=2.3,color=col)
        ax.axvline(.4,ls='--',color=RED,lw=1.1)
        for x in [.39,.40,.41]:
            y=int(v.loc[v.threshold==x,'retained'].item())
            assert y==int((sim>=x).sum())
            c=RED if x==.4 else col
            ax.scatter(x,y,color=c,zorder=4)
            ax.annotate(str(y),(x,y),xytext=(6,8),textcoords='offset points',color=c,weight='bold')
        ax.set(xlim=(.369,.431),ylim=(-.35,max(ys)*1.2),ylabel='남은 구조 수',xticks=[.37,.38,.39,.4,.41,.42,.43])
        ax.set_title(label+f'   ·   Pareto {len(sim):,}개',loc='left',weight='bold',fontsize=12)
        ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True,nbins=5))
        clean(ax,'y')
    orders=read(ROB+'order.csv').query("activity=='AttentiveFP'")
    f.text(.52,.105,'최소 Tanimoto similarity',ha='center')
    f.text(.035,.027,'0.40을 먼저 적용하고 Pareto를 계산하면  '+ '     /     '.join(f'{name} {r.domain_first} → {r.reverse}개' for name,r in zip(['최초','후속'],orders.itertuples())),weight='bold')
    return f

def matched():
    d=read(ROB+'diversity.csv')
    f=frame('분자 생성 방식에 따른 다양성과 모화합물 유사도','동일 예산으로 3회씩 생성했다. 각 점은 한 seed의 결과, 가로 막대는 3회 평균이다.',4.9)
    for i,(key,label) in enumerate([('unique_nonparent','모화합물 제외 고유 구조'),('ring_scaffolds','고리 scaffold 수'),('IntDiv','내부 다양성  ·  IntDiv'),('parent_similarity','모화합물 평균 유사도')]):
        ax=f.add_axes([.15+(i%2)*.47,.526-(i//2)*.36,.302,.183])
        for k,(tag,c) in enumerate([('prior',BLUE),('mol2mol',TEAL)]):
            s=d[d.method==tag].sort_values('seed')[key].values
            ax.barh(1-k,s.mean(),height=.5,color=c,alpha=.22)
            ax.scatter(s,1-k+np.array([-.12,0,.12]),color=c,s=25,zorder=3)
            ax.text(1.02,1-k,format(s.mean(),'.1f' if i<2 else '.3f'),transform=ax.get_yaxis_transform(),va='center',weight='bold',color=c)
        ax.set(yticks=[1,0],yticklabels=['prior','Mol2Mol'],ylim=(-.55,1.55),xlim=(0,520 if i<2 else 1))
        ax.set_title(label,loc='left',fontsize=12,weight='bold')
        clean(ax)
    f.text(.035,.018,'각 512회 요청   ·   seed 41, 73, 103   ·   유효 표본 전체의 Morgan Tanimoto로 IntDiv 및 유사도를 계산했다.',fontsize=10)
    return f

def alternatives():
    d=read(ROB+'candidates.csv')
    f=frame('활성 목적을 바꿀 때 선택되는 두 구조','나머지 다섯 목적과 유사도 기준을 고정했다. 기존 선별과 사후 비교의 우선 후보를 구분했다.',5.35)
    for i,r in enumerate(d.itertuples()):
        left=.035+i*.493
        col=[BLUE,TEAL][i]
        f.text(left,.75,r.id+'    '+['기존 AttentiveFP','ExtraTrees 또는 평균'][i],weight='bold',color=col,fontsize=12)
        ax=f.add_axes([left,.39,.423,.33])
        ax.imshow(Draw.MolToImage(Chem.MolFromSmiles(r.canonical_smiles),size=(950,360)))
        ax.axis('off')
        ax=f.add_axes([left+.107,.203,.294,.155])
        for j,val in enumerate([getattr(r,G),getattr(r,T)]):
            ax.scatter(val,1-j,s=42,color=col,marker=['o','s'][j])
            ax.text(val+.069,1-j,f'{val:.3f}',va='center',weight='bold',color=col)
        ax.axvline(6,color=RED,ls='--',lw=1)
        ax.set(xlim=(5.85,8.1),ylim=(-.6,1.6),yticks=[1,0],yticklabels=['AttentiveFP','ExtraTrees'],xticks=[6,6.5,7,7.5,8],xlabel='예측 pIC50')
        clean(ax)
        f.text(left,.028,f'CNNaffinity  {r.best_CNNaffinity:.3f}     logS  {r.Solubility_AqSolDB:.3f}     DILI  {r.DILI:.3f}',fontsize=10)
    return f

def domain():
    o=read(CV+'oof_predictions.csv')
    x=o[o.validation_mode=='scaffold_5fold']
    c=read(CV+'candidate_uncertainty.csv').query("candidate_set=='parent_comparison'")
    test=read('research_analysis/test_similarity_error_diagnostics.csv')
    f=frame('낮은 학습 유사도에서 본 두 후보의 예측 불확실성','왼쪽은 scaffold 5-fold 검증 오차, 오른쪽은 같은 검증 잔차의 90% 분위수를 적용한 경험적 범위다.',5.25)
    ax=f.add_axes([.08,.25,.417,.441])
    edges=[0,.4,.5,.6,.7,.8,1.001]
    group=np.digitize(x.nearest_inner_train_tanimoto,edges)-1
    for (model,lab,col,marker) in [('attentivefp_mean','AttentiveFP',BLUE,'o'),('extratrees','ExtraTrees',TEAL,'s')]:
        error=(x[model]-x.pIC50)**2
        rmse=[error[group==i].mean()**.5 for i in range(6)]
        ax.plot(range(6),rmse,color=col,label=lab,marker=marker,lw=2,markersize=6)
    ax.axvspan(.55,1.45,color='#FCEAE3',zorder=-1)
    ax.set(xticks=range(6),xticklabels=[f'{lab}\n{sum(group==i)}' for i,lab in enumerate(['<.40','.40–.50','.50–.60','.60–.70','.70–.80','≥.80'])],ylabel='RMSE (pIC50)',xlabel='유사도 구간 (하한 포함, 상한 제외)  /  분자 수')
    ax.tick_params(axis='x',labelsize=9)
    ax.legend(loc='lower left',bbox_to_anchor=(-.03,.97),ncol=2,fontsize=9,frameon=False)
    ax.set_title('최근접 학습 유사도와 RMSE',loc='left',fontsize=12,weight='bold',pad=21)
    clean(ax,'y')
    ax=f.add_axes([.666,.25,.29,.441])
    ax.set_title('후보별 예측과 오차 범위',fontsize=12,weight='bold',loc='left',pad=21)
    ax.axvline(6,ls='--',lw=1.3,color=RED)
    for i,r in enumerate(c.itertuples()):
        for key,prefix,off,col,marker in [(G,'attentivefp',.13,BLUE,'o'),(T,'extratrees',-.13,TEAL,'s')]:
            v=getattr(r,key)
            half=getattr(r,prefix+'_global_q90')
            ax.errorbar(v,1-i+off,xerr=half,color=col,fmt=marker,capsize=4,lw=1.9)
            ax.annotate(f'{v:.2f}',(v,1-i+off),xytext=(0,8 if off>0 else -16),textcoords='offset points',ha='center',color=col,weight='bold',fontsize=10)
    ax.set(yticks=[1,0],yticklabels=c.id,ylim=(-.52,1.52),xlabel='예측 pIC50   ·   점선은 선별 기준 6')
    ax.tick_params(axis='y',labelsize=9)
    clean(ax)
    n=(test.nearest_train<=c.nearest_train_tanimoto.iloc[0]).sum()
    f.text(.035,.026,f'두 후보 모두 0.40–0.50 구간에 속한다. 기존 후보 이하의 유사도는 원 시험집합 {len(test)}개 중 {n}개다.',fontsize=10)
    return f

def resources():
    b=read(BEN+'benchmark.csv')
    f=frame('동일 시험 분자에 대한 추론 시간과 메모리 사용량','동일한 253개 구조로 측정했다. 추론은 warm-up 후 3회 중앙값이며 가중치 로딩과 입력 변환 시간은 제외했다.',5.42)
    yi=np.arange(len(b))[::-1]
    palette=[BLUE if v=='cpu' else TEAL for v in b.device]
    for i,(key,title,left,width) in enumerate([('inference_median_seconds','추론 시간 (ms, 로그축)',.262,.228),('peak_rss_mib','프로세스 RSS (MiB)',.57,.155),('peak_cuda_allocated_mib','GPU 할당 (MiB)',.811,.133)]):
        ax=f.add_axes([left,.207,width,.475])
        val=b[key].values*(1000 if i==0 else 1)
        for j,y in enumerate(yi):
            if i==2 and b.device.iloc[j]=='cpu':
                ax.text(.05,y,'해당 없음',transform=ax.get_yaxis_transform(),va='center',color='#65768B',fontsize=9)
                continue
            if i==0:
                ax.set_xscale('log')
                ax.scatter(val[j],y,color=palette[j],s=38)
            else:
                ax.barh(y,val[j],height=.44,color=palette[j],alpha=.88)
            ax.annotate(format(val[j],',.1f' if i==0 else ',.0f'),(val[j],y),xytext=(6,0),textcoords='offset points',va='center',fontsize=9,weight='bold')
        if i==0:
            ax.set_xlim(val.min()*.7,val.max()*4)
        else:
            ax.set_xlim(0,val.max()*1.10)
            ax.xaxis.set_major_locator(plt.MaxNLocator(nbins=3))
        if i==0:
            ax.set_xticks([30,100,300,1000],['30','100','300','1,000'])
            ax.minorticks_off()
        ax.set_title(title,loc='left',fontsize=11,weight='bold',pad=13)
        ax.set(ylim=(-.65,len(b)-.35),yticks=yi,yticklabels=[row.model.replace(' ensemble (3 seeds)','').replace('ECFP ','').replace('Frozen ','')+'  /  '+row.device.upper() for row in b.itertuples()] if not i else [])
        ax.tick_params(labelsize=9)
        clean(ax)
    f.text(.035,.035,'RSS는 프로세스 최대 상주 메모리, GPU는 PyTorch 최대 할당량이다. 두 값은 따로 해석한다.',fontsize=10)
    return f

def controls():
    d=read(DOCK+'control_scores.csv')
    f=frame('독립 시험 구조에서 관찰한 GNINA 점수 분포','각 점은 서로 다른 scaffold의 구조 하나다. 두 집단은 실측 pIC50을 기준으로 같은 수씩 뽑았다.',4.5)
    for i,key in enumerate(['CNNscore','CNNaffinity']):
        ax=f.add_axes([.076+i*.493,.224,.386,.438])
        for j,(group,col) in enumerate([(d[d.pIC50<6],BLUE),(d[d.pIC50>=7],TEAL)]):
            vals=group[key].values
            x=j+np.random.default_rng(17).uniform(-.13,.13,size=len(vals))
            ax.scatter(x,vals,s=32,c=col,alpha=.68,edgecolors='white',linewidths=.4)
            ax.hlines(np.median(vals),j-.22,j+.22,lw=2.5,color=INK)
        high=d.loc[d.pIC50>=7,key].to_numpy()[:,None]
        low=d.loc[d.pIC50<6,key].to_numpy()
        auc=((high>low)+.5*(high==low)).mean()
        ax.set_title(f'{key}    ·    AUROC {auc:.3f}',loc='left',weight='bold',fontsize=12)
        ax.set(xticks=[0,1],xticklabels=[f'pIC50 < 6   (n={len(low)})',f'pIC50 ≥ 7   (n={len(high)})'],xlim=(-.46,1.46))
        clean(ax,'y')
    f.text(.035,.046,'가로선은 중앙값이다. 이 패널의 집단 구성과 전체 라이브러리의 활성 비율은 다르다.',fontsize=10)
    return f

def folds():
    o=read(CV+'oof_predictions.csv')
    f=frame('구조와 assay를 분리했을 때의 예측 오차','점은 각 fold의 RMSE, 마름모는 1,396개 예측을 합친 RMSE다. 두 모델의 학습·검증 분자는 동일하다.',5.08)
    y_max=0
    axes=[]
    for i,(mode,lab) in enumerate([('scaffold_5fold','Murcko scaffold'),('assay_component_5fold','assay 연결 성분')]):
        d=o[o.validation_mode==mode]
        ax=f.add_axes([.081+i*.49,.225,.388,.455])
        axes.append(ax)
        for j,(model,name,col) in enumerate([('attentivefp_mean','AttentiveFP',BLUE),('extratrees','ExtraTrees',TEAL)]):
            errs=(d.pIC50-d[model])**2
            per=errs.groupby(d.outer_fold).mean().pow(.5)
            overall=np.sqrt(errs.mean())
            offset=[-.10,.10][j]
            ax.scatter(per.index+offset,per.values,label=name,marker=['o','s'][j],s=43,color=col)
            ax.scatter(6+offset,overall,marker='D',color=col,s=51)
            y_max=max(y_max,per.max())
        ax.axvspan(5.5,6.55,color='#EAF2F6',zorder=-1)
        ax.set_title(lab,loc='left',weight='bold',fontsize=12)
        ax.set(xlim=(.53,6.55),xticks=range(1,7),xticklabels=[f'{k}\n{v}' for k,v in d.groupby('outer_fold').size().items()]+['통합'],xlabel='fold 번호  /  분자 수',ylabel='RMSE (pIC50)')
        clean(ax,'y')
    for ax in axes:
        ax.set_ylim(0,y_max*1.15)
    axes[0].legend(loc='lower left',ncol=2,frameon=False,fontsize=9)
    f.text(.035,.022,'외부 시험 253개는 학습 및 checkpoint 선택에서 제외했다. 두 분할 방식의 fold 번호는 서로 다른 분자 집합을 나타낸다.',fontsize=9.5)
    return f

PANELS=[
("group_validation",folds,"model_selection","Scaffold와 assay 연결 성분을 분리한 두 검증의 fold별 RMSE와 OOF 통합 성능. 각 fold의 표본 수를 병기한다.",[CV+"oof_predictions.csv"]),
("domain_validation",domain,"model_selection","Scaffold OOF RMSE와 두 후보의 전역 경험적 90% 오차 범위. 색칠한 유사도 구간은 0.40 이상 0.50 미만이다.",[CV+"oof_predictions.csv",CV+"candidate_uncertainty.csv","research_analysis/test_similarity_error_diagnostics.csv"]),
("resource_profile",resources,"model_selection","253개 시험 구조, 같은 입력 순서로 기록한 모델별 추론 중앙값과 최대 메모리. CPU와 CUDA 관측치를 각각 해석한다.",[BEN+"benchmark.csv"]),
("objective_order",sensitivity,"model_selection","활성 목적을 AttentiveFP로 고정한 Pareto 이후의 유사도 민감도와 반대 순서의 통과 수.",[ROB+"threshold.csv",ROB+"order.csv","research_analysis/pareto_scenarios.csv","analogue_evaluation/analogue_results.csv"]),
("candidate_pair",alternatives,"candidate_structure","기본 후보와 사후 대안의 원자 연결, 입체표기, 두 모델의 예측값 및 물성 차이.",[ROB+"candidates.csv"]),
("matched_sampling",matched,"expanded_search","REINVENT4 prior와 Mol2Mol을 같은 512회씩 세 seed로 비교한 별도 실험. 262개 원래 유사체와 따로 집계했다.",[ROB+"diversity.csv"]),
("docking_controls",controls,"model_selection","실측 활성 양극단을 동일 수로 표집한 GNINA 대조 패널. 점은 화합물이며 선은 중앙값이다.",[DOCK+"control_scores.csv"])]

def diagnostic_replay(o,d,b):
    """Recompute reported statistics directly from raw repeats, scores and OOF rows."""
    a=read('research_analysis/test_similarity_error_diagnostics.csv')
    cmp=d.merge(a[['chembl_id','gnn_mean','ecfp_extratrees']],on='chembl_id',validate='1:1')
    if len(cmp)!=40 or cmp.scaffold.nunique()!=40:
        raise ValueError('Control membership changed')
    def auc(x,y):
        return ((x[:,None]>y)+.5*(x[:,None]==y)).mean()
    scores={}
    rng=np.random.default_rng(52)
    pos=rng.integers(0,20,(5000,20))
    neg=rng.integers(0,20,(5000,20))
    hl=cmp.pIC50>=7
    cmp['rank_mean_activity']=cmp[['gnn_mean','ecfp_extratrees']].rank(pct=True).mean(axis=1)
    cmp['rank_plus_docking']=(cmp.rank_mean_activity+cmp.CNNaffinity.rank(pct=True))/2
    for key in ['CNNscore','CNNaffinity','gnn_mean','ecfp_extratrees','rank_mean_activity','rank_plus_docking']:
        x,y=cmp.loc[hl,key].to_numpy(),cmp.loc[~hl,key].to_numpy()
        pa,pb=x[pos][:,:,None],y[neg][:,None,:]
        reps=((pa>pb)+.5*(pa==pb)).mean(axis=(1,2))
        top=cmp.sort_values([key,'id'],ascending=[False,True]).head(10)
        value=auc(x,y)
        scores[key]=dict(AUROC=float(value),bootstrap95=np.quantile(reps,[.025,.975]).tolist(),
                         high_in_top10=int((top.pIC50>=7).sum()))
        if key in ['CNNscore','CNNaffinity']:
            assert np.isclose(value,load(DOCK+'summary.json')['metrics'][key]['case_control_auroc'])
    data=load(BEN+'summary.json')['models']
    if len(data)!=6:
        raise ValueError("Expected four CPU and two CUDA runs")
    if len(data)!=len(b) or len({r['test_ids_sha256'] for r in data})!=1:
        raise ValueError('Resource runs have different inputs')
    bench=[]
    for r in data:
        if digest(ROOT/r["checkpoint"]) != r["checkpoint_sha256"]:
            raise ValueError('Benchmark weights changed')
        if "head_checkpoint" in r and digest(ROOT/r["head_checkpoint"]) != r["head_checkpoint_sha256"]:
            raise ValueError('Ridge weights changed')
        for rel,sha in r.get("checkpoint_sha256_all",{}).items():
            if digest(EXP/'models'/rel)!=sha:
                raise ValueError('Ensemble weights changed')
        row=b[(b.model==r['model']) & (b.device==r['device'])].iloc[0]
        runs=r['inference_repetitions']
        times=[s['wall_seconds'] for s in runs]
        if len(runs)!=3 or not np.isclose(np.median(times),row.inference_median_seconds):
            raise ValueError('Resource median mismatch')
        for field,column in [('peak_rss_bytes','peak_rss_mib'),('peak_cuda_allocated_bytes','peak_cuda_allocated_mib')]:
            if not np.isclose(max(s[field] for s in runs)/2**20,row[column]):
                raise ValueError('Memory peak mismatch')
        bench.append(dict(model=r['model'],device=r['device'],cpu_seconds_median=float(np.median([s['process_cpu_seconds'] for s in runs])),
                          ms_median=round(float(np.median(times)*1000),3),ms_min=round(min(times)*1000,3),ms_max=round(max(times)*1000,3)))
    calibration=[]
    subset=o[o.validation_mode=='scaffold_5fold']
    for pred,testpred,prefix in [('attentivefp_mean','gnn_mean','attentivefp'),('extratrees','ecfp_extratrees','extratrees')]:
        err=np.sort((subset.pIC50-subset[pred]).abs().values)
        q=err[int(np.ceil((len(err)+1)*.90))-1]
        c=read(CV+'candidate_uncertainty.csv')
        if not np.allclose(c[prefix+'_global_q90'],q):
            raise ValueError('Interval changed')
        for name,mask in [('all',a.pIC50.notna()),('below_0.5',a.nearest_train<.5),('0.5_to_below_0.7',a.nearest_train.between(.5,.7,inclusive='left')),('0.7_plus',a.nearest_train>=.7)]:
            err=(a.loc[mask,'pIC50']-a.loc[mask,testpred]).abs()
            n=len(err)
            if n==0:
                continue
            prop=(err<=q).mean()
            z=1.95996398454
            den=1+z*z/n
            center=(prop+z*z/(2*n))/den
            half=z*np.sqrt(prop*(1-prop)/n+z*z/(4*n*n))/den
            calibration.append(dict(model=pred,stratum=name,n=n,q90=q,observed_coverage=prop,Wilson95_descriptive=[center-half,center+half]))
    contacts=read(DOCK+'candidate_interactions.csv').drop_duplicates(['id','protein_residue','interaction'])
    diagnostics=read(DOCK+'posebusters_controls_candidates.csv')
    mask=diagnostics.id.isin(d.id)
    expected=load(DOCK+'summary.json')['posebusters']
    status=diagnostics[expected["checks"]].fillna(False).all(axis=1)
    if not status.equals(diagnostics.all_22_pass) or int(status.sum())!=expected["all_22_pass_n"] or mask.sum()!=40:
        raise ValueError('Pose diagnostics mismatch')
    check=read('research_analysis/pareto_scenarios.csv')
    candidate_states=set(check.loc[check.id.isin(['CHEMBL4931814','CHEMBL5952135']),'best_state_id'])
    if set(contacts.id)!=candidate_states|{'B5O_crystal'} or set(diagnostics.loc[~mask,'id'])!=candidate_states:
        raise ValueError('Pose state mismatch')
    redock=read(DOCK+'b5o_redocking.csv')
    if not np.allclose(redock.symmetry_corrected_RMSD_A,load(DOCK+'summary.json')['redocking']['rmsd_A']):
        raise ValueError('RMSD changed')
    return dict(control_pose_pass=int(status[mask].sum()),candidate_pose_pass=int(status[~mask].sum()),
                unique_residues=contacts.groupby('id').protein_residue.nunique().to_dict(),
                unique_contact_types_by_residue=contacts.groupby(['id','interaction']).size().unstack(fill_value=0).to_dict('index'),
                docking_scores=scores,benchmark_replay=bench,calibration=calibration,
                note='Control ranking is post hoc on the same fixed 40 structures. rank_mean_activity averages two percentile ranks. rank_plus_docking averages that score and CNNaffinity rank. 5000 stratified bootstrap samples, seed 52. Wilson intervals are descriptive; dependence within scaffold possible.')

def evidence():
    v=load(CV+'summary.json')
    o=read(CV+'oof_predictions.csv')
    u=read('training/DHODH_split.csv')
    dev=set(u.loc[u.split!='test','chembl_id'])
    test=set(u.loc[u.split=='test','chembl_id'])
    assert len(dev)==1396 and len(test)==253 and not test&dev
    assert o.validation_mode.nunique()==2
    hashes=load(CV+'run_metadata.json')['checkpoint_sha256']
    if len(hashes)!=30 or any(digest(EXP/path)!=value for path,value in hashes.items()):
        raise ValueError('Validation checkpoints missing or changed')
    groups=[]
    for name,d in o.groupby('validation_mode'):
        assert len(d)==len(dev) and set(d.chembl_id)==dev and d.outer_fold.nunique()==5
        if 'assay' in name:
            grp=d.assign(assay=d.assay_ids.str.split(';')).explode('assay').groupby('assay')
        else:
            grp=d.groupby('scaffold',dropna=False)
        if grp.outer_fold.nunique().max()!=1:
            raise ValueError('Cross-fold leakage')
        if not np.allclose(d.pIC50,d.chembl_id.map(u.set_index('chembl_id').pIC50)):
            raise ValueError('OOF labels changed')
        if not np.allclose(d.attentivefp_mean,d[[f'attentivefp_seed{i}' for i in (17,29,43)]].mean(axis=1)):
            raise ValueError('Ensemble means changed')
        for col in ['attentivefp_mean','extratrees']:
            rmse=np.sqrt(((d.pIC50-d[col])**2).mean())
            matches=[m for m in v['aggregate_metrics'] if m['validation_mode']==name and col.split('_')[0] in m['model'].lower()]
            if len(matches)!=1 or not np.isclose(rmse,matches[0]['RMSE']):
                raise ValueError('OOF summary mismatch')
            groups.append(dict(protocol=name,model=col,pooled_RMSE=rmse,n=len(d)))
    support=read(CV+'candidate_uncertainty.csv')
    assert len(support)==9 and support.id.is_unique
    d=read(DOCK+'control_scores.csv')
    assert len(d)==40 and set(d.id)<=test and d.id.is_unique and (d.pIC50>=7).sum()==20 and (d.pIC50<6).sum()==20
    assert np.allclose(d.pIC50,d.id.map(u.set_index('chembl_id').pIC50))
    b=read(BEN+'benchmark.csv')
    assert b.n.eq(253).all() and not b.duplicated(['model','device']).any()
    assert b.model.nunique()==4 and b.inference_median_seconds.gt(0).all()
    assert b.device.eq("cuda").any() and b.loc[b.device=='cuda','peak_cuda_allocated_mib'].gt(0).all()
    b=b.drop(columns=['checkpoint','checkpoint_sha256'],errors='ignore')
    return dict(diagnostics=diagnostic_replay(o,d,b),research=load(ROB+'summary.json'),validation=v,independent_recalculation=groups,
                candidate_intervals=support.round(6).to_dict('records'),docking=load(DOCK+'summary.json'),
                benchmark=b.round(6).to_dict('records'),unsupported=load(BEN+'summary.json')['unsupported'],hardware=load(BEN+'extratrees_cpu.json')['environment'])

def check_frozen():
    """Validate registered PNG bytes and rebuild all statistics without drawing."""
    pins={r['path']:r['sha256'] for r in load('reproduction.json')['files']}
    index=load('validation_figures/index.json')
    expected={'experiment/validation_figures/'+p[0]+'.png' for p in PANELS}
    if {item['path'] for item in index['figures']}!=expected or len(index['figures'])!=len(expected):
        raise ValueError('Wrong frozen validation figure set')
    for path in [*expected,'experiment/validation_figures/index.json','experiment/validation_figures/evidence.json']:
        if pins.get(path)!=digest(ROOT/path):
            raise ValueError('Unverified validation artifact: '+path)
    for item in index['figures']:
        if item['sha256']!=pins[item['path']]:
            raise ValueError('Validation index disagrees with PNG')
    with tempfile.TemporaryDirectory() as tmp:
        replay=Path(tmp)/'evidence.json'
        write(replay,evidence())
        if digest(replay)!=digest(OUT/'evidence.json'):
            raise ValueError('Recalculated validation data disagree with stored evidence')
    print('Validation evidence recalculated; registered PNGs verified by hash without re-rendering')


def build(folder):
    if not REFERENCE_RENDERER:
        raise RuntimeError('Regenerating the reference PNGs requires the pinned Malgun renderer')
    folder.mkdir(exist_ok=True)
    rec=[]
    for name,fn,q,desc,sources in PANELS:
        f=fn()
        file=folder/(name+'.png')
        f.savefig(file,dpi=300,facecolor='white')
        plt.close(f)
        rec.append(dict(path='experiment/validation_figures/'+file.name,description=desc,
                        question_id=q,inputs=['experiment/'+s for s in sources],
                        sha256=digest(file),function=fn.__name__))
    write(folder/'index.json',dict(font=KOREAN_FONT,dpi=300,figures=rec))
    write(folder/'evidence.json',evidence())

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    checking=ap.parse_args().check
    if checking and not REFERENCE_RENDERER:
        check_frozen()
    elif checking:
        with tempfile.TemporaryDirectory() as tmp:
            build(Path(tmp))
            for source in Path(tmp).iterdir():
                if digest(source)!=digest(OUT/source.name):
                    raise ValueError('Validation replay mismatch: '+source.name)
        print('Validation data, group separation and all new Matplotlib panels verified')
    else:
        build(OUT)