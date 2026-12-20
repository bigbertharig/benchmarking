"""Print published Phase 9 coverage and prepare the missing public quality blocks."""
import argparse
import json
from pathlib import Path

COHORT = ('qwen4:35b-a3b','qwen3.8:27b','qwen3.8-flash-next:q2_0','ornith-1.5:35b-a3b',
          'inkling-2:mini','gemma-4:31b','gemma-4:26b-a4b','gemma-4:12b',
          'ternary-bonsai-2.5:27b')
TARGET = {'bbh':1350,'gsm8k':50,'drop':50,'ifeval':50,'mmlu-pro':280,'humaneval+':164,'mbpp+':378}

def coverage(item, scenarios):
    rows = [r for r in scenarios if r['model']==item['model'] and r['status']=='qualified']
    gaps = []
    for label, minimum in TARGET.items():
        score = item['scores'].get(label,{})
        if (score.get('n') or 0)<minimum or score.get('run_class') not in ('validated','full'):
            gaps.append(label)
    speed = [m for m in item.get('runtime_metrics',[]) if m['workload']=='window-64k-fixed'
             and m['context']==65536 and m['slots']==1 and m['samples']>=2]
    best = max(speed,key=lambda m:m['decode_tps'],default=None)
    reviews = {r['comparison_group']:round(r['score']*24) for r in rows
               if r['task'] in ('code_analysis','repository_review') and r['score'] is not None}
    slots = {str(c):max((r['slots'] for r in rows if r['task']=='recall' and
             r['context_per_slot']==c and r['verified_input_tokens']>=c*0.75
             and r['layout']=='single_gpu'),default=None) for c in (65536,131072)}
    return dict(quality_gaps=gaps, best_measured_64k=best, slots=slots, grounded_of_24=reviews)

def manifest(items, cards):
    if not cards or len(set(cards))!=len(cards) or min(cards)<0:
        raise ValueError('select distinct GPU indices')
    blocks=[]
    for i,item in enumerate(items):
        if item['status']!='active':
            continue
        gaps=item['qualification']['quality_gaps']
        groups=[('bench-reasoning',50,[k for k in ('gsm8k','bbh','drop','ifeval') if k in gaps]),
                ('bench-reasoning',20,['mmlu_pro'] if 'mmlu-pro' in gaps else []),
                ('bench-code',None,[k[:-1] for k in ('humaneval+','mbpp+') if k in gaps])]
        for j,(suite,limit,tasks) in enumerate(groups):
            if not tasks:
                continue
            block=dict(id=f'm{i}_t{j}',model=item['model'],suite=suite,gpus=cards,
                       runtime_group=f'model_{i}',suite_args=['--tasks',','.join(tasks)])
            if limit:
                block['limit']=limit
            blocks.append(block)
    for block in blocks:
        if sum(b["model"] == block["model"] for b in blocks) == 1:
            del block["runtime_group"]
    return dict(name='cohort_quality',defaults=dict(run_class='validated'),blocks=blocks)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--quality-gpus',type=lambda v:list(map(int,v.split(','))))
    ap.add_argument('--model',choices=COHORT,action='append')
    args=ap.parse_args()
    data=json.loads((Path(__file__).resolve().parents[2]/'model_library_export.json').read_text())
    index={m['model']:m for m in data['summary']['models']}
    items=[index[k] for k in args.model or COHORT]
    if args.quality_gpus is not None:
        print(json.dumps(manifest(items,args.quality_gpus),indent=2))
        return
    print('# Phase 9 qualification matrix\n')
    print('Published source `'+data['source_sha256']+'`. Scores are percentages. An asterisk marks a screening result or insufficient sample count.\n')
    print('| Model | '+' | '.join(TARGET)+' | 64K slots | 128K slots | Best 64K tok/s | Original /24 | Harness 64K /24 | Research v2 /24 |')
    print('|---'*14+'|')
    for m in items:
        q=m['qualification']
        scores=[f"{m['scores'][k]['score']*100:.1f}"+('*' if k in q['quality_gaps'] else '') if k in m['scores'] else '—' for k in TARGET]
        speed=q['best_measured_64k']
        extra=[q['slots'][str(c)] for c in (65536,131072)]+[round(speed['decode_tps'],2) if speed else None]
        extra += [q['grounded_of_24'].get(k) for k in
                  ('blind_26930d3_grounded_24','harness_26930d3_64k_24',
                   'harness_26930d3_64k_research_v2_24')]
        print('| '+' | '.join([m['model']]+scores+[str(x) if x is not None else '—' for x in extra])+' |')
    print('\nSlots are verified working counts on one GPU at ≥75% fill. Speed uses only the fixed 63,488 input / 2,048 output workload. A dash means no qualifying result. Repository methods are scored separately.')
if __name__=='__main__':
    main()
