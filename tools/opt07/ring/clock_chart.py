"""Render a portable clock comparison with embedded verified sweep medians."""
import csv, json, sys
from pathlib import Path

folder=Path(sys.argv[1])
rows=list(csv.DictReader((folder/'curve.csv').open()))
fits=json.loads((folder/'fits.json').read_text())
a=fits['reciprocal']['coefficient']
if len(rows)!=9 or float(rows[-1]['cap_mhz'])!=1368:raise ValueError('unexpected caps')
html="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orange Pi clock sweep</title>
<style>
body{margin:auto;max-width:950px;padding:4vw;font:16px/1.5 system-ui;color:#132e3a;background:#f5f7f6}
h1{font-size:clamp(26px,4vw,42px);letter-spacing:-.04em;margin:.35em 0}small{font-size:13px;letter-spacing:.08em}
section{background:white;border:1px solid #d6dedf;border-radius:12px;padding:3%;margin:20px 0}
svg{width:100%;display:block}text{font:15px system-ui;fill:#34525b}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;text-align:right;font-size:clamp(11px,2vw,16px)}
td,th{border-bottom:1px solid #dfe7e9;padding:.45em .15em}
tr.active{background:#d6f5eb}button{border:0;background:none;cursor:pointer;font:inherit;color:#075e64;text-decoration:underline}
input{width:100%;accent-color:#007968}output{font-weight:650;font-size:1.18em}p{max-width:78ch}
</style>
<small>ORANGE PI PRIME · QWEN3 0.6B · 45 VERIFIED RUNS</small>
<h1>How much speed does a lower clock cost?</h1>
<p>Four boards generated the same 12 tokens at each setting. The default ceiling of 1,368 MHz sets the baseline at 100%. Each point shows the median of five runs.</p>
<section>
<svg viewBox="0 0 820 325" role="img" aria-label="Speed rose from 55 percent at 480 MHz to 100 percent at 1368 MHz with diminishing gains"></svg>
<label for="cap">Choose a tested frequency</label>
<input type="range" min="0" max="8" value="2" id="cap">
<output id="readout" for="cap"></output>
</section>
<table><thead><tr><th>MHz</th><th>Mean MHz</th><th>Tokens/s</th><th>Min–max</th><th>Speed</th><th>Peak °C</th></tr></thead><tbody></tbody></table>
<p>The solid line estimates speed as <b>100 / (1 − a + a × 1368 / MHz)</b>, where a = COEFF. Dots show measured medians. The fit applies only to this four-board workload and tested range. The mean absolute error on held-out rounds was ERR percentage points.</p>
<p>Workers 10, 12, 14 and 16 used the same Q8_0 weights and FP32 communication. Peak temperature spans the timed workloads at each cap. Each run started after cooling. The results do not measure sustained temperatures or wall power.</p>
<script>
const rows=DATA,a=COEFF,svg=document.querySelector('svg'),slider=document.querySelector('input');
const X=f=>65+710*(f-480)/888,Y=p=>275-4.8*(p-50);
let s='';
for(let p=50;p<=100;p+=10)s+='<path stroke="#d6dedf" d="M65 '+Y(p)+'H775"/><text x="55" y="'+(Y(p)+5)+'" text-anchor="end">'+p+'%</text>';
let d='';
for(let f=480;f<=1368;f+=4)d+=(d?'L':'M')+X(f)+' '+Y(100/(1-a+a*1368/f));
s+='<path d="'+d+'" stroke="#007968" fill="none" stroke-width="3"/>';
rows.forEach((r,i)=>{
const x=X(r.cap_mhz),y=Y(r.percent);
s+='<circle cx="'+x+'" cy="'+y+'" r="5" fill="#173b52"/><text x="'+x+'" y="'+(i==4?320:301)+'" text-anchor="middle">'+r.cap_mhz+'</text>';
document.querySelector('tbody').insertAdjacentHTML('beforeend','<tr><td><button onclick="choose('+i+')">'+r.cap_mhz+'</button></td><td>'+r.observed_mhz+'</td><td>'+Number(r.median_tps).toFixed(3)+'</td><td>'+Number(r.low).toFixed(2)+'–'+Number(r.high).toFixed(2)+'</td><td>'+r.percent+'%</td><td>'+r.peak_c+'</td></tr>');
});
svg.innerHTML=s+'<circle id="selected" r="10" fill="none" stroke="#d46a16" stroke-width="3"/>';
function choose(i){
slider.value=i;const r=rows[i],c=document.querySelector('#selected');
c.setAttribute('cx',X(r.cap_mhz));c.setAttribute('cy',Y(r.percent));
document.querySelectorAll('tbody tr').forEach((tr,j)=>tr.classList.toggle('active',i==j));
document.querySelector('output').textContent=r.cap_mhz+' MHz · '+r.percent+'% speed · '+r.median_tps+' tokens/s · '+r.peak_c+' °C peak';
}
slider.oninput=()=>choose(+slider.value);choose(2);
</script></html>"""
(folder/'clock.html').write_text(html.replace('COEFF',str(a)).replace('ERR',str(fits['reciprocal']['heldout_mae_points'])).replace('DATA',json.dumps(rows)))
