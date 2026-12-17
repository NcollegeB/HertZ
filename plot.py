import argparse
import csv
import json
import math
from pathlib import Path


FIELDS = "mode voices workers ranks threads trials mean_ms median_ms min_ms max_ms sd_ms speedup efficiency_pct parallel_pct serial_pct amdahl max_error".split()
MODES = {
    "openmp": ("OpenMP", "#006ca5", "o"),
    "mpi": ("MPI", "#b34918", "s"),
    "hybrid": ("MPI + OpenMP", "#6541a4", "^"),
}


def read_data(path):
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if set(FIELDS) - set(reader.fieldnames or []):
            raise ValueError(f"Missing fields in {path}: {set(FIELDS) - set(reader.fieldnames or [])}")
        for item in reader:
            row = {"mode": item["mode"].strip().lower()}
            if row["mode"] not in (*MODES, "serial"):
                raise ValueError(f"Unknown mode {row['mode']}")
            for key in FIELDS[1:]:
                value = float(item[key])
                if not math.isfinite(value):
                    raise ValueError(f"Invalid {key} in {path} at row {reader.line_num}")
                row[key] = int(value) if key in FIELDS[1:6] else value
            group = groups.setdefault(row["voices"], {})
            group.setdefault(row["mode"], []).append(row)
    if not groups:
        raise ValueError("No measurements")
    for voices, group in groups.items():
        if len(group.get("serial", [])) != 1:
            raise ValueError(f"Need one serial reference for {voices} voices")
        for mode, rows in group.items():
            rows.sort(key=lambda row: row["workers"])
            if len(set(row["workers"] for row in rows)) != len(rows):
                raise ValueError(f"Repeated worker counts for {voices} voices in {mode}")
        if [r["workers"] for r in group["openmp"]] != [r["workers"] for r in group["mpi"]]:
            raise ValueError("OpenMP and MPI worker counts do not match")
    return dict(sorted(groups.items()))


def draw_charts(data, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MultipleLocator

    colors = {"openmp": "#2366a8", "mpi": "#cf5b18", "hybrid": "#24836b"}
    labels = {"openmp": "OpenMP", "mpi": "MPI", "hybrid": "Hybrid (MPI + OpenMP)"}
    style = {
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
        "font.size": 12, "axes.labelsize": 13.5, "axes.titlesize": 16.5,
        "axes.titleweight": "bold", "axes.titlepad": 14, "axes.labelcolor": "#222222",
        "axes.labelpad": 8, "text.color": "#202020", "axes.edgecolor": "#686868",
        "axes.linewidth": .85, "axes.axisbelow": True, "axes.spines.top": False,
        "axes.spines.right": False, "xtick.color": "#303030", "ytick.color": "#303030",
        "xtick.major.size": 3, "ytick.major.size": 0, "xtick.major.pad": 5,
        "ytick.major.pad": 7, "grid.color": "#d8dce0", "grid.linewidth": .75,
        "legend.fontsize": 12.3, "legend.frameon": False, "legend.handletextpad": .55,
        "legend.handlelength": 2.15, "legend.borderaxespad": .5, "legend.labelspacing": .55,
        "figure.facecolor": "white", "savefig.facecolor": "white",
    }

    def figure(top):
        fig, ax = plt.subplots(figsize=(8.6, 5.1))
        fig.subplots_adjust(left=.1, right=.968, top=top, bottom=.15)
        ax.set_ylabel("Speedup over serial (×)")
        ax.set_xlabel("Number of workers")
        ax.grid(axis="y")
        return fig, ax

    def save(fig, name):
        fig.savefig(destination / name, dpi=220, metadata={"Software": None})
        plt.close(fig)

    readings = [r for group in data.values() for mode in colors for r in group.get(mode, [])]
    peak = max(r["speedup"] for r in readings)
    upper = math.ceil(max(peak, max(r["amdahl"] for r in readings)))
    bar_top = math.ceil(peak * 1.1)
    with plt.rc_context(style):
        for voices, group in data.items():
            rows = group["openmp"]
            counts = [r["workers"] for r in rows]
            fig, ax = figure(.865)
            ax.set_title(f"Speedup vs. worker count ({voices} voices)")
            ax.set_xlim(counts[0] - .18, counts[-1] + .18)
            ax.set_ylim(0, upper)
            ax.set_xticks(counts)
            ax.yaxis.set_major_locator(MultipleLocator(math.ceil(upper / 6)))
            ax.grid(axis="x", color="#eceef1", linewidth=.55)
            for mode, marker, size in [("openmp", "o", 7.1), ("mpi", "s", 6.1)]:
                ax.plot(counts, [r["speedup"] for r in group[mode]], color=colors[mode],
                        lw=2.2, marker=marker, ms=size, markeredgecolor="white",
                        markeredgewidth=.85, label=labels[mode], zorder=3)
            ax.plot(counts, [r["amdahl"] for r in rows], color="#737980", lw=1.6,
                    ls=(0, (5, 3.5)), label="Amdahl’s prediction", zorder=2)
            ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=1,
                      edgecolor="none", borderpad=.55)
            save(fig, f"HertZ-{voices:02d}-voices.png")

            values = {m: {r["workers"]: r["speedup"] for r in group[m]} for m in colors if m in group}
            common = sorted(set.intersection(*(set(v) for v in values.values())))
            if not common:
                continue
            fig, ax = figure(.793)
            if len(common) == 3:
                title = f"Speedup at {common[0]}, {common[1]} and {common[2]} workers"
            else:
                title = "Speedup by method"
            ax.set_title(f"{title} ({voices} voices)", pad=36)
            ax.set_ylim(0, bar_top)
            ax.set_xlim(-.53, len(common) - .47)
            ax.set_yticks(range(0, bar_top + 1, math.ceil(bar_top / 10)))
            ax.set_xticks(range(len(common)), common)
            ax.tick_params(axis="x", length=0, pad=7)
            for i, (mode, series) in enumerate(values.items()):
                speeds = [series[n] for n in common]
                offset = (i - (len(values) - 1) / 2) * .262
                bars = ax.bar([j + offset for j in range(len(common))], speeds, width=.235,
                              color=colors[mode], label=labels[mode])
                if len(common) <= 3:
                    ax.bar_label(bars, labels=[f"{v:.2f}×" for v in speeds], padding=4, fontsize=11.4,
                                 bbox=dict(facecolor="white", edgecolor="none", pad=.55))
            ax.legend(loc="lower center", bbox_to_anchor=(.5, 1), ncol=len(values),
                      borderaxespad=0, handlelength=1.3, columnspacing=1.85)
            save(fig, f"HertZ-{voices:02d}-voices-bars.png")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HertZ · Render benchmarks</title>
<style>
*{box-sizing:border-box}
:root{font-family:"Segoe UI",Arial,sans-serif;color:#162a39;background:#f0f3f4;--muted:#526471;--line:#dbe2e5;--ink:#162a39;--blue:#006ca5;font-variant-numeric:tabular-nums}
body{margin:0}
main{max-width:1390px;margin:auto;padding:28px clamp(12px,3.8vw,58px) 48px}
header,.row,nav,.legend,.series,.keys,footer{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,.row,footer{justify-content:space-between}
header{padding:0 0 22px;border-bottom:1px solid #c8d3d9}
header svg{width:46px;height:36px}
h1,h2,h3,p{margin:0}
h1{font-size:24px;letter-spacing:-.03em}
h1 span{font-weight:450;margin-left:12px;color:var(--muted);font-size:19px;letter-spacing:-.02em}
h2{font-size:17px;letter-spacing:-.015em;font-weight:650}
h3{font-size:14px;font-weight:600}
button,.btn,summary,input{cursor:pointer}
button,.btn{font:inherit;font-size:14px;font-weight:600;color:var(--ink);border:1px solid #c0cdd4;border-radius:6px;background:white;padding:8px 14px;text-decoration:none}
button:hover,.btn:hover{background:#ecf6fb}
button[aria-pressed=true]{background:var(--ink);color:white;border-color:var(--ink)}
:focus-visible{outline:3px solid #0085b2;outline-offset:3px}
.muted,header p,footer,.label{font-size:14px;color:var(--muted)}
.select{margin:21px 0 18px}
.select .label{font-weight:650;margin-right:6px;color:var(--ink);font-size:16px}
nav{gap:6px}
nav button{min-width:48px}
.surface{background:white;border:1px solid var(--line);box-shadow:0 3px 9px #162a3906;border-radius:10px}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);margin-top:10px;overflow:hidden}
.metric{display:grid;gap:5px;padding:18px 22px;border-right:1px solid var(--line)}
.metric:last-child{border:none}
.metric strong{font-size:clamp(21px,2vw,25px);letter-spacing:-.03em;font-weight:650}
.metric p{font-size:13px;color:var(--muted)}
.chartHead{display:flex;flex-wrap:wrap;gap:12px 22px;align-items:center;justify-content:space-between;padding:17px 22px;border-bottom:1px solid var(--line)}
.legend{gap:10px 20px}
.series{font-size:14px;font-weight:600;gap:7px;white-space:nowrap}
.series svg{width:20px;height:14px}
#title{font-size:21px;margin-bottom:5px}
.charts{display:grid;grid-template-columns:minmax(0,1fr) 306px}
.graph{padding:20px 18px 12px}
.graph svg#chart{display:block;width:100%;touch-action:pan-y;cursor:crosshair}
.graph svg text{font:14px "Segoe UI",Arial,sans-serif;fill:var(--muted)}
.graph svg .value{font-weight:700;fill:var(--ink)}
.keys{padding:19px 21px;background:#f5f8fa;border-left:1px solid var(--line);display:block}
.keys label{font-size:18px;font-weight:650}
.keys input{display:block;width:100%;margin:13px 0 17px;accent-color:var(--blue)}
.keys strong{font-size:22px;letter-spacing:-.02em}
.keys p{margin:8px 0 0;font-size:13px}
.compare{margin:14px 0 18px}
.track{background:#dce5e9;border-radius:3px;overflow:hidden;margin:5px 0}
.track div{height:7px}
.model{border-top:1px solid var(--line);padding-top:12px}
.check{font-size:14px;display:flex;align-items:center;gap:5px;color:var(--muted);cursor:pointer}
.check input{margin:0;accent-color:var(--blue);width:16px;height:16px}
@media print{.check:has(input:checked){display:flex}}
#best{margin-top:22px}
.row.legend{margin:0 0 9px;min-height:22px}
.scroll{overflow-x:auto}
table{width:100%;font-size:14px;text-align:right;white-space:nowrap;border-collapse:collapse}
th{font-size:13px;font-weight:600;color:var(--muted)}
td,th{border-bottom:1px solid #e4eaec;padding:10px 13px}
td:first-child,th:first-child{text-align:left;padding-left:22px}
td:last-child,th:last-child{padding-right:22px}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:#f6fafc}
.spot{background:#eff7fb}
details{margin-top:14px}
summary{font-weight:600;padding:15px 22px}
footer{padding-top:16px;font-size:13px;gap:12px}
.actions{display:flex;gap:8px}
@media(max-width:900px){.charts{grid-template-columns:100%}.metrics{grid-template-columns:1fr 1fr}.metric{padding:14px 16px;border-bottom:1px solid var(--line)}.metric:nth-child(even){border-right:0}.keys{border-left:0;border-top:1px solid var(--line)}.keys input{display:inline-block;width:55%;margin:0 0 0 10px;vertical-align:middle}.keys label{font-size:16px}#selected{display:grid;grid-template-columns:repeat(3,1fr);gap:17px}.compare .row{display:block}.compare strong{display:block;margin-top:3px}.compare{margin:12px 0}.compare p{margin:4px 0 0}.keys strong{font-size:19px}}
@media(max-width:520px){h1{font-size:20px}h1 span{font-size:16px;margin-left:6px}main{padding-top:17px}.metric p{font-size:12px}.metric{padding:13px 9px}.series{font-size:12px;gap:3px}.graph{padding:15px 6px 5px}.chartHead,.keys{padding:13px}.select{margin:12px 0}.legend{gap:7px 10px}.keys strong{font-size:18px}.keys p{font-size:12px}#selected{gap:7px}.series svg{width:16px}button{padding:7px 10px}nav{flex-wrap:wrap}#title{font-size:18px}}
@media(max-width:380px){#selected{display:block}.compare .row{display:flex}.compare{margin:8px 0}.compare p{margin:2px 0}.track{margin:2px 0}}
@page{size:landscape;margin:11mm}
@media print{body,:root{background:white;color:black;print-color-adjust:exact;-webkit-print-color-adjust:exact}main{padding:0}header{padding-bottom:8px}.select{margin:8px 0}.actions,nav button[aria-pressed=false],input,footer,.check{display:none}.metrics{grid-template-columns:repeat(4,1fr);margin-bottom:7px}.metric{padding:7px 12px;gap:0}.metric strong{font-size:22px}.surface{box-shadow:none}.chartHead,.keys{padding:7px 14px}.charts{grid-template-columns:minmax(0,1fr) 260px}.graph{padding:6px}.graph svg#chart{height:52mm}.keys strong{font-size:15px}.compare{margin:6px 0}.compare p{margin:3px 0}#selected{display:block}.compare .row{display:flex}.keys label{font-size:14px}#best{margin-top:8px}.keys p{width:auto}.scroll{overflow:visible}table,th,td,.series{font-size:11px}th,td{padding:5px 7px}.keys,.muted{font-size:12px}details:not([open]){display:none}details[open]{break-before:page}tr{break-inside:avoid}}
</style>
</head>
<body>
<main>
<header><div class="row"><svg viewBox="0 0 46 36" aria-hidden="true"><path d="M2 18H6C12 -4 16 -4 22 18S32 40 38 18H44" fill="none" stroke="#006ca5" stroke-width="3.3" stroke-linecap="round"/></svg><h1>HertZ<span>Render benchmarks</span></h1></div><p>1 node &nbsp; / &nbsp; 6 cores &nbsp; / &nbsp; 12 logical CPUs</p></header>
<div class="row select"><nav id="voices" aria-label="Voice count"><span class="label">Voices</span></nav><p class="muted" id="fraction"></p></div>
<section class="surface">
<div class="chartHead">
<div><h2 id="title"></h2><p class="muted" id="guide"></p></div>
<nav aria-label="Measurement"><button id="speedup">Speedup</button><button id="efficiency_pct">Efficiency</button></nav>
</div>
<div class="charts">
<div class="graph"><div class="row legend"><div class="legend" id="legend"></div><label class="check" id="overlay"><input type="checkbox" id="model"><span id="modelLabel"></span></label></div><svg id="chart" role="img"></svg></div>
<div class="keys">
<label for="worker"><output id="count" for="worker"></output></label><input id="worker" type="range" min="1" max="12" value="8">
<div id="selected"></div>
<p class="muted model" id="predicted"></p>
</div>
</div>
<div class="scroll"><table aria-label="Measurements at selected worker count"><thead><tr><th>Method</th><th>Speedup</th><th>Mean (ms)</th><th>Efficiency</th><th>Ranks × threads</th><th>SD (ms)</th><th>Max. error</th></tr></thead><tbody id="comparison"></tbody></table></div>
</section>
<h2 id="best">Best mean speedup by method</h2>
<section class="surface metrics" id="metrics" aria-labelledby="best"></section>
<details class="surface"><summary id="detailTitle">All measurements</summary><div class="scroll"><table aria-label="All measurements for the selected voice count"><thead><tr><th>Method</th><th>Workers</th><th>Trials</th><th>Mean (ms)</th><th>Median</th><th>Min.</th><th>Max.</th><th>SD</th><th>Speedup</th><th>Efficiency</th><th>Max. error</th></tr></thead><tbody id="all"></tbody></table></div></details>
<footer><p>Speedup = serial mean / parallel mean &nbsp; · &nbsp; Efficiency (%) = 100 × speedup / workers &nbsp; · &nbsp; Amdahl = 1 / (1 − P + P / workers)</p><div class="actions"><a class="btn" id="csv">Save CSV</a><button id="print">Print</button></div></footer>
</main>
<script>
"use strict";
const data=__DATA__, modes=__MODES__, fields=__FIELDS__;
const el=id=>document.getElementById(id);
const fmt=(n,d=2)=>n.toFixed(d);
const err=n=>n===0?"0":n.toExponential(2);
const symbol=(mode,x,y,s=5)=> {
 const c=modes[mode][1], a='fill="'+c+'" stroke="white" stroke-width="1.25"';
 if(mode==="mpi")return '<rect x="'+(x-s)+'" y="'+(y-s)+'" width="'+(2*s)+'" height="'+(2*s)+'" '+a+'/>';
 if(mode==="hybrid")return '<path d="M'+x+' '+(y-s-1)+'l'+(s+1)+' '+(2*s+1)+'h-'+(2*s+2)+'z" fill="none" stroke="'+c+'" stroke-width="2" stroke-linejoin="round"/>';
 return '<circle cx="'+x+'" cy="'+y+'" r="'+s+'" '+a+'/>';
};
function label(mode) {
 if(mode==="serial")return "Serial";
 const mark=mode==="model"?'<path d="M0 7H20" stroke="#526471" stroke-width="2" stroke-dasharray="4 3"/>':symbol(mode,10,7);
 return '<span class="series"><svg viewBox="0 0 20 14" aria-hidden="true">'+mark+'</svg>'+(mode==="model"?"Amdahl prediction":modes[mode][0])+'</span>';
}
const rows=(items,mapper)=>items.map(r=>"<tr>"+mapper(r).map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("");
const item=(tag,val,foot)=>'<div class="metric"><h3>'+tag+'</h3><strong>'+val+'</strong><p>'+foot+'</p></div>';
let group,active,reference,worker=8,key="speedup";
const chartKeys=["speedup","efficiency_pct"];
function draw() {
 const svg=el("chart"), speed=key==="speedup", suffix=speed?"×":"%";
 const width=Math.max(310,svg.clientWidth||620),height=width<440?241:314;
 const x0=speed?40:50,x1=width-17,y0=17,y1=height-48;
 const predict=speed&&el("model").checked;
 const upper=Math.max(...active.flatMap(m=>group[m].map(r=>r[key])),...(predict?reference.map(r=>r.amdahl):[speed?1:100]));
 const step=speed?(upper>=8?2:upper>=3.5?1:.5):20, top=Math.ceil(upper*1.02/step)*step;
 const max=reference.at(-1).workers,X=n=>x0+(x1-x0)*(n-1)/Math.max(1,max-1),Y=n=>y1-(y1-y0)*n/top;
 const text=(x,y,t,a="middle",cls="")=>'<text x="'+x+'" y="'+y+'" text-anchor="'+a+'" class="'+cls+'">'+t+'</text>';
 const line=(x,y,a,b,color,stroke=1,dash="")=>'<line x1="'+x+'" y1="'+y+'" x2="'+a+'" y2="'+b+'" stroke="'+color+'" stroke-width="'+stroke+'" stroke-dasharray="'+dash+'"/>';
 const curve=(series,k,c,dash="")=>'<polyline fill="none" stroke="'+c+'" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="'+dash+'" points="'+series.map(r=>X(r.workers)+","+Y(r[k])).join(" ")+'"/>';
 let s=line(X(worker),y0,X(worker),y1,"#e1edf3",Math.min(32,(x1-x0)/max*.78));
 const baseline=speed?1:100;
 for(let i=0;i<=top;i+=step) {
  if(i===baseline)continue;
  s+=line(x0,Y(i),x1,Y(i),i===0?"#8d9fa7":"#dbe2e5")+text(x0-8,Y(i)+5,i+suffix,"end");
 }
 s+=line(x0,Y(baseline),x1,Y(baseline),"#647f8e",1.4)+text(x0-8,Y(baseline)+5,baseline+suffix,"end","value");
 for(const r of reference)s+=text(X(r.workers),y1+21,r.workers,"middle",worker===r.workers?"value":"");
 s+=text((x0+x1)/2,height-5,"Workers");
 if(predict)s+=curve(reference,"amdahl","#526471","6 6");
 for(const mode of active)if(mode!=="hybrid")s+=curve(group[mode],key,modes[mode][1]);
 for(const mode of active){
  for(const r of group[mode])s+=symbol(mode,X(r.workers),Y(r[key]),(r.workers===worker?6.5:4.4)+(mode==="hybrid"?1:0));
 }
 svg.setAttribute("viewBox","0 0 "+width+" "+height);
 svg.innerHTML=s;
 svg.onpointermove=svg.onclick=evt=>{
  const bounds=svg.getBoundingClientRect();
  const n=Math.max(1,Math.min(max,Math.round(1+((evt.clientX-bounds.left)*width/bounds.width-x0)*(max-1)/(x1-x0))));
  if(worker!==n)pick(n);
 };
}
function pick(n){
 worker=n;
 el("worker").value=n;
 el("count").value=n+(n===1?" worker":" workers");
 el("predicted").textContent="Amdahl prediction   "+fmt(reference.find(r=>r.workers===n).amdahl)+"×";
 const selected=active.flatMap(m=>group[m]).filter(r=>r.workers===n);
 const speed=key==="speedup",limit=Math.max(speed?1:100,...active.flatMap(m=>group[m].map(r=>r[key])));
 el("selected").innerHTML=active.map(m=>{
  const r=selected.find(row=>row.mode===m),color=modes[m][1];
  const value=r?(speed?fmt(r.speedup)+"×":fmt(r.efficiency_pct,1)+"%"):"–";
  const desc=r?fmt(r.mean_ms)+" ms": "Tested at "+group[m].map(t=>t.workers).join(", ")+" workers";
  const bar=r?'<div class="track"><div style="width:'+100*r[key]/limit+'%;background:'+color+'"></div></div>':"";
  return '<div class="compare"><div class="row">'+label(m)+'<strong style="color:'+color+'">'+value+'</strong></div>'+bar+'<p class="muted">'+desc+'</p></div>';
 }).join("");
 el("comparison").innerHTML=rows(selected,r=>[label(r.mode),"<b>"+fmt(r.speedup)+"×</b>",fmt(r.mean_ms),fmt(r.efficiency_pct,1)+"%",r.ranks+" × "+r.threads,fmt(r.sd_ms),err(r.max_error)]);
 draw();
}
function toggle(metric){
 key=metric;
 const speed=key==="speedup",serial=group.serial[0];
 for(const id of chartKeys)el(id).setAttribute("aria-pressed",String(id===key));
 el("overlay").style.display=speed?"":"none";
 el("title").textContent=(speed?"Speedup over serial":"Parallel efficiency")+"  ·  "+serial.voices+" voices";
 el("guide").textContent=speed?"1× = serial ("+fmt(serial.mean_ms)+" ms). At 2×, the render takes half the time.":"100% means speedup equals the number of workers.";
 el("chart").setAttribute("aria-label",el("title").textContent+" by worker count");
 el("legend").innerHTML=active.map(label).join("");
 el("modelLabel").innerHTML=label("model");
 pick(Math.min(worker,reference.at(-1).workers));
}
function choose(v){
 group=data[v];
 active=Object.keys(modes).filter(mode=>group[mode]?.length);
 reference=group.openmp;
 const serial=group.serial[0],first=reference[0];
 for(const button of el("voices").querySelectorAll("button"))button.setAttribute("aria-pressed",String(button.value===String(v)));
 el("fraction").textContent="Parallel (P)  "+fmt(first.parallel_pct)+"%    ·    Serial  "+fmt(first.serial_pct)+"%";
 el("metrics").innerHTML=item("Serial mean",fmt(serial.mean_ms)+" ms",serial.trials+" timed trials")+active.map(mode=>{
  const best=group[mode].reduce((a,b)=>a.mean_ms<=b.mean_ms?a:b);
  return item(label(mode),fmt(best.speedup)+"×","Best at "+best.workers+(best.workers===1?" worker":" workers")+"  ·  "+fmt(best.mean_ms)+" ms");
 }).join("");
 const sheet=[serial,...active.flatMap(m=>group[m])];
 el("detailTitle").textContent="All measurements   /   "+v+" voices";
 el("all").innerHTML=rows(sheet,r=>[label(r.mode),r.workers,r.trials,fmt(r.mean_ms),fmt(r.median_ms),fmt(r.min_ms),fmt(r.max_ms),fmt(r.sd_ms),fmt(r.speedup)+"×",fmt(r.efficiency_pct,1)+"%",err(r.max_error)]);
 const content=[fields.join(","),...sheet.map(r=>fields.map(key=>r[key]).join(","))].join("\r\n");
 el("csv").href="data:text/csv;charset=utf-8,"+encodeURIComponent(content);
 el("csv").download="HertZ-"+v+"-voices.csv";
 el("worker").max=reference.at(-1).workers;
 toggle(key);
}
for(const v of Object.keys(data)){
 const b=document.createElement("button");
 b.textContent=b.value=v;
 b.onclick=()=>choose(v);
 el("voices").append(b);
}
el("worker").oninput=e=>pick(Number(e.target.value));
el("print").onclick=()=>window.print();
for(const id of chartKeys)el(id).onclick=()=>toggle(id);
el("model").onchange=()=>toggle(key);
window.addEventListener("resize",draw);
choose(data[8]?8:Object.keys(data)[0]);
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", nargs="?", type=Path, default=Path("results/summary.csv"))
    parser.add_argument("destination", nargs="?", type=Path, default=Path("charts"))
    parser.add_argument("--html-only", action="store_true")
    args = parser.parse_args()
    data = read_data(args.input)
    args.destination.mkdir(parents=True, exist_ok=True)
    html = PAGE.replace("__DATA__", json.dumps(data, separators=(",", ":"))).replace("__MODES__", json.dumps(MODES)).replace("__FIELDS__", json.dumps(FIELDS))
    (args.destination / "HertZ.html").write_text(html, encoding="utf-8")
    if not args.html_only:
        draw_charts(data, args.destination)


if __name__ == "__main__":
    main()
