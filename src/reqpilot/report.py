"""Rapport HTML autonome (un seul fichier, sans serveur) : c'est aussi la démo en ligne du projet.

    python -m reqpilot.report data/novadrive_dev.json --out site/index.html

Onglets : synthèse, exigences (défauts, reformulation, cas de test), traçabilité, anomalies
(liens, doublons, sécurité) et, si les fichiers existent, évaluation chiffrée.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from .pipeline import Analysis, analyze, load_project

TEMPLATE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReqPilot – __TITLE__</title>
<style>
:root{--bg:#f7f7f5;--card:#fff;--fg:#1c1d20;--muted:#61646b;--line:#e3e3df;--accent:#1f5fbf;
--err:#b42318;--errbg:#fdecea;--warn:#8a5a00;--warnbg:#fff4dc;--ok:#1e7a3c;--okbg:#e6f4ea;--info:#4a5568;--infobg:#eef0f3}
@media (prefers-color-scheme:dark){:root{--bg:#141518;--card:#1c1e22;--fg:#e8e8e6;--muted:#a0a3aa;--line:#2e3137;
--accent:#7aa7ff;--err:#ff8a80;--errbg:#3a1d1b;--warn:#ffcf70;--warnbg:#3a2e14;--ok:#7bd88f;--okbg:#17301f;--info:#c3c8d1;--infobg:#262a31}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:28px 16px 8px;max-width:1100px;margin:auto}h1{font-size:24px;margin:0 0 4px}.sub{color:var(--muted)}
nav{max-width:1100px;margin:12px auto 0;padding:0 16px;display:flex;gap:6px;flex-wrap:wrap}
nav button{border:1px solid var(--line);background:var(--card);color:var(--fg);padding:7px 14px;border-radius:999px;cursor:pointer;font:inherit}
nav button.on{background:var(--accent);border-color:var(--accent);color:#fff}
main{max-width:1100px;margin:auto;padding:16px}section{display:none}section.on{display:block}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}.kpi b{display:block;font-size:26px}
.kpi span{color:var(--muted);font-size:13px}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:10px 0}
.row{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.id{font-weight:650;font-family:ui-monospace,monospace;font-size:13px}
.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--infobg);color:var(--info)}
.err{background:var(--errbg);color:var(--err)}.warning{background:var(--warnbg);color:var(--warn)}.ok{background:var(--okbg);color:var(--ok)}
.text{margin:6px 0;font-size:15px}.muted{color:var(--muted);font-size:13px}ul{margin:6px 0 0 18px;padding:0}li{margin:2px 0}
a{color:var(--accent)}.rw{border-left:3px solid var(--ok);padding-left:10px;margin-top:8px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:13px}
th,td{padding:7px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{background:var(--infobg)}
.tools{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}input,select{font:inherit;padding:7px 10px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg)}
.bar{height:8px;background:var(--line);border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.scroll{overflow-x:auto}footer{max-width:1100px;margin:auto;padding:20px 16px 40px;color:var(--muted);font-size:13px}
.md h1{font-size:20px}.md h2{font-size:17px;margin-top:18px}.md table{margin:8px 0}
</style></head><body>
<header><h1>ReqPilot <span class="sub">– __TITLE__</span></h1>
<div class="sub">Agent IA de revue des exigences ADAS et de tri des anomalies · mode __MODE__ · données fictives</div></header>
<nav id="nav"></nav><main id="main"></main>
<footer>Projet NovaDrive entièrement fictif, créé pour démontrer l'outil. Les niveaux ASIL ne proviennent d'aucune analyse
de risques réelle. Généré par ReqPilot – github.com/mohammed-mrabet/reqpilot</footer>
<script id="data" type="application/json">__DATA__</script>
<script id="evalmd" type="text/markdown">__EVAL__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);const EV=document.getElementById('evalmd').textContent.trim();
const E=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const sev=s=>s==='error'?'err':s==='warning'?'warning':'';
const tabs=[['synthese','Synthèse'],['exigences','Exigences'],['tracabilite','Traçabilité'],['anomalies','Anomalies']];
if(EV)tabs.push(['evaluation','Évaluation']);
const nav=document.getElementById('nav'),main=document.getElementById('main');
tabs.forEach(([k,l])=>{const b=document.createElement('button');b.textContent=l;b.onclick=()=>show(k);b.dataset.k=k;nav.append(b);
const s=document.createElement('section');s.id=k;main.append(s)});
function show(k){document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.k===k));
document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===k));try{history.replaceState(null,'','#'+k)}catch(e){}}
const S=D.summary,byReq={};D.requirements.forEach(r=>byReq[r.requirement_id]=r);
const extra={};[...D.consistency,...D.traceability].forEach(f=>(extra[f.requirement_id]??=[]).push(f));
// synthèse
const cov=S.coverage;document.getElementById('synthese').innerHTML=`<div class="grid">
<div class="kpi"><b>${S.requirements}</b><span>exigences analysées</span></div>
<div class="kpi"><b>${S.clean_requirements}</b><span>sans défaut</span></div>
<div class="kpi"><b>${S.errors}</b><span>défauts bloquants</span></div>
<div class="kpi"><b>${Math.round(100*cov.test_coverage)} %</b><span>exigences couvertes par un test</span></div>
<div class="kpi"><b>${S.issues_safety} / ${S.issues}</b><span>anomalies liées à la sécurité</span></div>
<div class="kpi"><b>${S.issues_duplicates}</b><span>doublons d'anomalies</span></div></div>
<div class="card"><b>Défauts par règle</b>${Object.entries(S.by_rule).map(([k,v])=>{const m=Math.max(...Object.values(S.by_rule));
return `<div class="row" style="margin-top:6px"><span class="id" style="width:140px">${E(k)}</span><div class="bar" style="flex:1"><i style="width:${100*v/m}%"></i></div><span>${v}</span></div>`}).join('')}</div>
${D.notes.length?`<div class="card"><b>Notes de l'analyse</b><ul>${D.notes.map(n=>`<li>${E(n)}</li>`).join('')}</ul></div>`:''}`;
// exigences
const ex=document.getElementById('exigences');
ex.innerHTML=`<div class="tools"><input id="q" placeholder="Rechercher (id, texte)…" size="28">
<select id="ff"><option value="">Toutes les fonctions</option>${[...new Set(D.requirements.map(r=>r.feature))].map(f=>`<option>${E(f)}</option>`).join('')}</select>
<select id="fd"><option value="">Toutes</option><option value="def">Avec défaut</option><option value="ok">Sans défaut</option></select></div><div id="rl"></div>`;
function renderReqs(){const q=document.getElementById('q').value.toLowerCase(),ff=document.getElementById('ff').value,fd=document.getElementById('fd').value;
document.getElementById('rl').innerHTML=D.requirements.filter(r=>{const all=[...r.findings,...(extra[r.requirement_id]||[])].filter(f=>f.severity!=='info');
if(ff&&r.feature!==ff)return false;if(fd==='def'&&!all.length)return false;if(fd==='ok'&&all.length)return false;
return !q||(r.requirement_id+' '+r.text).toLowerCase().includes(q)}).map(r=>{
const all=[...r.findings,...(extra[r.requirement_id]||[])];const bad=all.filter(f=>f.severity!=='info');
return `<div class="card" id="${E(r.requirement_id)}"><div class="row"><span class="id">${E(r.requirement_id)}</span>
<span class="tag">${E(r.level)} · ${E(r.feature)} · ASIL ${E(r.asil)}</span><span class="tag">EARS : ${E(r.ears_pattern)}</span>
${bad.length?'':'<span class="tag ok">aucun défaut</span>'}</div><div class="text">${E(r.text)}</div>
${all.length?`<ul>${all.map(f=>`<li><span class="tag ${sev(f.severity)}">${E(f.rule)}</span> ${E(f.message)} ${f.source==='llm'?'<span class="tag">LLM</span>':''}</li>`).join('')}</ul>`:''}
${r.rewrite?`<div class="rw"><span class="muted">Reformulation proposée (validée par la critique)</span><div>${E(r.rewrite)}</div></div>`:''}
${r.missing_information.length?`<div class="muted" style="margin-top:6px">À demander à l'ingénieur système :</div><ul>${r.missing_information.map(m=>`<li>${E(m)}</li>`).join('')}</ul>`:''}
${r.test_cases.length?`<div class="muted" style="margin-top:6px">Cas de test proposés :</div><ul>${r.test_cases.map(m=>`<li>${E(m)}</li>`).join('')}</ul>`:''}
${r.critic_notes.length?`<div class="muted">${r.critic_notes.map(E).join('<br>')}</div>`:''}</div>`}).join('')||'<p class="muted">Aucune exigence.</p>'}
['q','ff','fd'].forEach(i=>document.getElementById(i).addEventListener('input',renderReqs));renderReqs();
// traçabilité
document.getElementById('tracabilite').innerHTML=`<p class="muted">${cov.tested} exigences sur ${cov.requirements} vérifiées par au moins un test ;
${cov.sw_with_parent} exigences logicielles sur ${cov.sw_total} reliées à une exigence système.</p><div class="scroll"><table><tr><th>Exigence</th><th>ASIL</th><th>Parents</th><th>Enfants</th><th>Tests</th><th>Alertes</th></tr>
${D.matrix.map(m=>{const t=(extra[m.id]||[]).filter(f=>['ORPHAN','BROKEN_LINK','UNTESTED','ASIL_DOWNGRADE'].includes(f.rule));
return `<tr><td class="id">${E(m.id)}</td><td>${E(m.asil)}</td><td>${E(m.parents.join(', '))}</td><td>${E(m.children.join(', '))}</td>
<td>${m.tests.length?E(m.tests.join(', ')):'<span class="tag warning">aucun</span>'}</td><td>${t.map(f=>`<span class="tag ${sev(f.severity)}">${E(f.rule)}</span>`).join(' ')}</td></tr>`}).join('')}</table></div>`;
// anomalies
document.getElementById('anomalies').innerHTML=D.issues.map(i=>`<div class="card"><div class="row"><span class="id">${E(i.issue_id)}</span>
<b>${E(i.title)}</b>${i.safety_relevant?'<span class="tag err">sécurité</span>':''}${i.human_review_required?'<span class="tag warning">revue humaine</span>':''}
${i.duplicate_of?`<span class="tag">doublon de ${E(i.duplicate_of)}</span>`:''}</div><div class="text muted">${E(i.description)}</div>
<div>Exigences concernées : ${i.linked_requirements.map(r=>`<a class="id" href="#${E(r)}" onclick="show('exigences')">${E(r)}</a>`).join(', ')||'–'}</div>
${i.reasons.length?`<ul>${i.reasons.map(r=>`<li class="muted">${E(r)}</li>`).join('')}</ul>`:''}</div>`).join('');
// évaluation (markdown simple -> html)
if(EV){const md=EV.split('\\n');let out='',tbl=[];const flush=()=>{if(tbl.length){const rows=tbl.filter(r=>!/^\\|\\s*-/.test(r));
out+='<div class="scroll"><table>'+rows.map((r,i)=>'<tr>'+r.split('|').slice(1,-1).map(c=>{const v=E(c.trim()).replace(/\\*\\*(.+?)\\*\\*/g,'<b>$1</b>');return i?`<td>${v}</td>`:`<th>${v}</th>`}).join('')+'</tr>').join('')+'</table></div>';tbl=[]}};
md.forEach(l=>{if(l.startsWith('|')){tbl.push(l);return}flush();if(l.startsWith('## '))out+=`<h2>${E(l.slice(3))}</h2>`;else if(l.startsWith('# '))out+=`<h1>${E(l.slice(2))}</h1>`;
else if(l.startsWith('- '))out+=`<div>• ${E(l.slice(2)).replace(/\\*\\*(.+?)\\*\\*/g,'<b>$1</b>')}</div>`;else if(l.trim())out+=`<p>${E(l)}</p>`});flush();
document.getElementById('evaluation').innerHTML='<div class="md">'+out+'</div>'}
show((location.hash||'#synthese').slice(1).split('-')[0]in{synthese:1,exigences:1,tracabilite:1,anomalies:1,evaluation:1}?location.hash.slice(1)||'synthese':'synthese');
</script></body></html>"""


def render(analysis: Analysis, eval_markdown: str = "") -> str:
    data = json.dumps(analysis.to_json(), ensure_ascii=False).replace("</", "<\\/")
    return (TEMPLATE.replace("__TITLE__", html.escape(analysis.project.name))
            .replace("__MODE__", "LLM" if analysis.mode == "llm" else "hors ligne (règles)")
            .replace("__DATA__", data).replace("__EVAL__", eval_markdown.replace("</", "<\\/")))


def main(argv=None):
    p = argparse.ArgumentParser(description="Rapport HTML ReqPilot")
    p.add_argument("project")
    p.add_argument("--out", default="site/index.html")
    p.add_argument("--mode", choices=["auto", "offline", "llm", "replay"], default="auto")
    p.add_argument("--eval", help="rapport d'évaluation Markdown à inclure")
    a = p.parse_args(argv)
    analysis = analyze(load_project(a.project), mode=a.mode)
    ev = Path(a.eval).read_text(encoding="utf-8") if a.eval and Path(a.eval).is_file() else ""
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(analysis, ev), encoding="utf-8")
    print(f"Rapport ({analysis.mode}) -> {out}")


if __name__ == "__main__":
    main()
