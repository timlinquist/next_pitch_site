'use strict';
let data=JSON.parse(document.getElementById('initial-data').textContent), revision=null, editing=false, dirty=false, timer=null, saving=null, disk=false;
const root=document.getElementById('report'), status=document.getElementById('status');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function value(path){return path.split('.').reduce((o,k)=>o[k],data)}
function field(path,tag='span'){return `<${tag} data-path="${path}">${esc(value(path))}</${tag}>`}
function head(){return `<header class="letterhead"><div class="brand">__WORDMARK__<div class="brand-tag">Athlete progress report</div></div><div class="contact"><strong>thenextpitch.org</strong><br>(971) 266-3377<br>Coach ${field('coach')}</div></header>`}
function foot(n){return `<footer class="footer"><span>ADVANCED THROWING · PITCHING MECHANICS · ARM CARE · MENTAL FOCUS</span><span>${n === 1 ? 'Progress' : 'Development plan'}</span></footer>`}
function table(key,headers){return `<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${data[key].map((row,i)=>`<tr>${row.map((cell,j)=>`<td>${field(`${key}.${i}.${j}`)}${j===0?`<button class="edit-only remove" data-remove="${key}" data-index="${i}" aria-label="Remove ${esc(cell)} row">Remove row</button>`:''}</td>`).join('')}</tr>`).join('')}</tbody></table></div><button class="edit-only add" data-add="${key}" data-columns="${headers.length}">+ Add row</button>`}
function render(){
 document.title=`${data.athlete} · Progress report | THE NEXT PITCH`;
 root.innerHTML=`<section class="page">${head()}<div class="hero"><div><div class="eyebrow">Progress / ${field('period')}</div><h1>${field('athlete')}</h1><p class="muted">${field('subtitle')}</p><div class="meta">Development plan: ${field('phase')}</div></div><div class="hero-stat"><div class="label">Fastball velocity · mph</div><div class="metric-value">${field('velocity')}</div><div class="gain">${field('gain')}</div><div class="metric-note">${field('velocity_note')}</div></div></div><div class="lead">${field('summary')}</div><h2>Progress to date</h2><div class="cards">${data.highlights.map((c,i)=>`<article class="card"><div class="label">${field(`highlights.${i}.label`)}</div><h3>${field(`highlights.${i}.title`)}</h3><p>${field(`highlights.${i}.text`)}</p><button class="edit-only remove" data-remove="highlights" data-index="${i}" aria-label="Remove highlight ${i+1}">Remove highlight</button></article>`).join('')}</div><button class="edit-only add" data-add="highlights">+ Add highlight</button><h2>Development priorities</h2>${table('priorities',['Priority','Current level','Measurement'])}<div class="lead">${field('measurement_schedule')}</div>${foot(1)}</section>
 <section class="page">${head()}<div class="eyebrow">Development / ${field('phase')}</div><h2>Plan for next phase of development</h2><p class="muted">${field('plan_intro')}</p>${table('plan',['Training component','Routine'])}<h2>Throwing routine</h2><p>${field('warmup')}</p><h2>Target outcomes and measurement</h2>${table('outcomes',['Focus','Target outcome','How we will measure progress'])}${foot(2)}</section>`;
 applyMode();
}
function applyMode(){document.body.classList.toggle('editing',editing);document.querySelector('.edit-hint').hidden=!editing;root.querySelectorAll('[data-path]').forEach(el=>{el.contentEditable=editing?'true':'false';if(editing){el.setAttribute('role','textbox');el.setAttribute('aria-label',el.dataset.path.replaceAll('.',' '));}else{el.removeAttribute('role');el.removeAttribute('aria-label')}});for(const id of ['edit','preview']){let on=id==='edit'?editing:!editing;document.getElementById(id).setAttribute('aria-pressed',String(on));document.getElementById(id).classList.toggle('selected',on)}}
function message(text,error=false){status.textContent=text;status.classList.toggle('error',error)}
function changed(){dirty=true;message(disk?'Unsaved changes…':'Local file preview: export data to keep edits.');clearTimeout(timer);if(disk)timer=setTimeout(()=>save(),500)}
root.addEventListener('input',e=>{const el=e.target.closest('[data-path]');if(!el||!editing)return;const keys=el.dataset.path.split('.');const last=keys.pop();keys.reduce((o,k)=>o[k],data)[last]=el.innerText; // Treat report content as plain text.
// Keep repeated coach fields in sync without replacing the active editor.
root.querySelectorAll('[data-path]').forEach(other=>{if(other!==el&&other.dataset.path===el.dataset.path)other.textContent=el.innerText});changed()});
root.addEventListener('paste',e=>{const el=e.target.closest('[data-path]');if(!el||!editing)return;e.preventDefault();const text=e.clipboardData.getData('text/plain');const selection=window.getSelection();if(!selection.rangeCount)return;const range=selection.getRangeAt(0);if(!el.contains(range.commonAncestorContainer))return;range.deleteContents();const node=document.createTextNode(text);range.insertNode(node);range.setStartAfter(node);range.collapse(true);selection.removeAllRanges();selection.addRange(range);el.dispatchEvent(new Event('input',{bubbles:true}))});
root.addEventListener('click',e=>{const b=e.target.closest('button');if(!b||!editing)return;if(b.dataset.add){data[b.dataset.add].push(b.dataset.add==='highlights'?{label:'',title:'',text:''}:Array(Number(b.dataset.columns)).fill(''));render();changed()}if(b.dataset.remove){data[b.dataset.remove].splice(Number(b.dataset.index),1);render();changed()}});
async function save() {
  clearTimeout(timer);
  if (saving) {
    const ok = await saving;
    return ok && dirty ? save() : ok;
  }
  if (!dirty) return true;
  if (!disk) {
    message('No disk connection. Use Export data to keep your edits.', true);
    return false;
  }
  const snapshot = JSON.stringify(data);
  dirty = false;
  message('Saving…');
  saving = (async () => {
    try {
      const res = await fetch('/api/report', {
        method: 'POST',
        headers: {'Content-Type':'application/json', 'If-Match':revision},
        body: snapshot
      });
      if (!res.ok) {
        const result = await res.json().catch(() => ({}));
        throw new Error(res.status === 409
          ? 'Another window changed this report. Export your edits before reloading.'
          : `${result.error || 'Save failed'}. Export data to keep your edits.`);
      }
      revision = (await res.json()).revision;
      message(dirty ? 'Unsaved changes…' : 'Saved to report.json');
      return true;
    } catch (error) {
      dirty = true;
      message(error.message, true);
      return false;
    }
  })();
  const ok = await saving;
  saving = null;
  return ok && dirty ? save() : ok;
}

document.getElementById('edit').onclick=()=>{editing=true;applyMode()};document.getElementById('preview').onclick=()=>{editing=false;render();save()};document.getElementById('save').onclick=()=>save();
document.getElementById('export').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='progress-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
document.getElementById('print').onclick=async()=>{const ok=await save();if(!ok&&disk)return;editing=false;render();if(document.fonts)await document.fonts.ready;window.print()};window.addEventListener('beforeunload',e=>{if(dirty||saving){e.preventDefault();e.returnValue=''}});
async function boot(){if(location.protocol!=='file:'){try{const r=await fetch('/api/report',{cache:'no-store'});if(!r.ok)throw Error();const loaded=await r.json();data=loaded.data;revision=loaded.revision;disk=true;message('Saved report loaded · Preview mode')}catch{message('Cannot load saved data. Open this report with report.py serve before editing.',true);document.getElementById('edit').disabled=true;document.getElementById('save').disabled=true}}else{message('Portable preview · Export data to keep edits. Start the local server for automatic disk saves.')};render()}
boot();
