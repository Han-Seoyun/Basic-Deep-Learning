"""Matched predictions. Shade each endpoint independently, never pool endpoints."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import pandas as pd
import numpy as np
from panel import OUT, rows

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'savefig.dpi':300})
frame = pd.read_csv(OUT/'comparison.csv').set_index('id')
order = ['CHEMBL4931814','CHEMBL5952135','CHEMBL38434','CHEMBL973'] + sorted(i for i in frame.index if i.startswith('M2M'))
df = frame.loc[order]
values = df[['AttentiveFP','ExtraTrees','CNNscore','CNNaffinity','Solubility_AqSolDB','AMES','hERG','DILI']].to_numpy()
shades = (values-values.min(axis=0))/np.ptp(values,axis=0)
shades[:,5:] = 1-shades[:,5:]
fig,ax = plt.subplots(figsize=(9.2,5.15))
fig.subplots_adjust(left=.202,right=.982,top=.775,bottom=.133)
fig.suptitle('DHODH activity, docking and ADMET predictions',x=.034,y=.98,ha='left',fontsize=16,weight='bold',color='#142e46')
fig.text(.035,.881,'Matched 11-structure panel    /    One input per structure    /    6J3B docking',color='#475e70')
ax.imshow(shades,aspect='auto',vmin=0,vmax=1,cmap=LinearSegmentedColormap.from_list('endpoints',['#f8d6b8','#fafafa','#82c9c3']))
ax.set_xticks(range(8),['AttentiveFP\npIC50 ↑','ExtraTrees\npIC50 ↑','CNNscore\n↑','CNNaffinity\n↑','logS\n↑','AMES\n↓','hERG\n↓','DILI\n↓'],fontsize=9)
ax.xaxis.tick_top()
unknown = {r['id'] for r in rows('candidate_context/analogue_deltas.csv') if r['unspecified']=='True'}
ax.set_yticks(range(len(df)),[r['name']+('*' if i in unknown else '') for i,r in df.iterrows()],fontsize=9)
ax.get_yticklabels()[0].set_weight('bold')
ax.tick_params(length=0,pad=6,colors='#193750')
for (r,c),val in np.ndenumerate(values):
    ax.text(c,r,f'{val:.3f}',ha='center',va='center',fontsize=9.4,color='#102d43',weight='bold' if r==0 else 'normal')
for y in [1.5,3.5]:
    ax.axhline(y,color='#405b70',lw=1)
for x in [1.5,3.5,4.5]:
    ax.axvline(x,color='white',lw=2.5)
for spine in ax.spines.values():
    spine.set_visible(False)
fig.text(.035,.062,'Teal follows the arrow, amber the opposite. Each column spans its own observed range.',fontsize=9,color='#234b5e')
fig.text(.035,.023,'* Unassigned stereochemistry. Docking uses the highest CNNscore pose from three outputs.',fontsize=9,color='#405769')
fig.savefig(OUT/'matched_comparison.png')
plt.close(fig)

