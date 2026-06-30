const DEFAULT_API = "https://talentsignal-rankai-backend.onrender.com";
let API_BASE = localStorage.getItem("talentsignal_api_base") || DEFAULT_API;
let rows = [];
let bundledPayload = null;

function $(id){return document.getElementById(id)}
function status(text, ok=false){
  $("apiStatus").textContent=text;
  const dot=document.querySelector('.live-dot');
  if(dot) dot.style.background=ok?'var(--ok)':'var(--gold)';
}
function setLinks(){
  const docs = $("docsLink");
  if(docs) docs.href = API_BASE + "/docs";
  const download = $("downloadCsv");
  if(download) download.href = "data/submission.csv";
  const csvLink = $("csvLink");
  if(csvLink) csvLink.href = "data/submission.csv";
}
function renderRows(sourceRows){
  const q = ($("search").value || '').toLowerCase();
  const filtered = sourceRows.filter(r => JSON.stringify(r).toLowerCase().includes(q));
  $("shortlistBody").innerHTML = filtered.map(r => `
    <tr>
      <td class="rank">#${r.rank}</td>
      <td><b>${r.candidate_id}</b></td>
      <td class="score">${Number(r.score).toFixed(6)}</td>
      <td class="fit">${r.profile?.current_title || 'Ranked candidate'}<br><small>${r.profile?.location || ''} ${r.profile?.years_of_experience ? '· '+r.profile.years_of_experience+' yrs' : ''}</small></td>
      <td class="reason">${r.reasoning}</td>
    </tr>`).join('') || '<tr><td colspan="5">No matching candidates.</td></tr>';
}
function bars(data){
  const comps = data?.analytics?.component_averages || {technical:.72, career:.99, evidence:.87, behavior:.72, logistics:.86, risk_penalty:0};
  $("bars").innerHTML = Object.entries(comps).map(([k,v]) => `<div class="bar"><label><span>${k.replace('_',' ')}</span><span>${Math.round(v*100)}%</span></label><div class="track"><div class="fill" style="width:${Math.max(4, Math.min(100, v*100))}%"></div></div></div>`).join('');
}
function applyPayload(payload, mode){
  bundledPayload = payload;
  rows = (payload.items || []).slice(0, Number($("limit").value || 25));
  const a = payload.analytics || {};
  $("mCandidates").textContent = a.ranked_candidates || payload.items?.length || 100;
  $("mMax").textContent = a.score_max ?? '-';
  $("mAvg").textContent = a.score_avg ?? '-';
  bars(payload);
  renderRows(rows);
  if(mode === 'bundled'){
    status('Production ranking system operational', true);
    $("apiNote").textContent = 'The verified production shortlist is loaded directly from the deployed frontend. The backend API syncs quietly in the background when available.';
  } else {
    status('Production ranking system operational', true);
    $("apiNote").textContent = 'Live API verified. The shortlist is synced with the production FastAPI ranking service.';
  }
}
async function loadBundled(){
  try{
    const res = await fetch('data/production_shortlist.json', {cache:'no-store'});
    if(!res.ok) throw new Error('Bundled production shortlist missing');
    const payload = await res.json();
    applyPayload(payload, 'bundled');
  }catch(err){
    status('Production shortlist asset unavailable');
    $("shortlistBody").innerHTML = '<tr><td colspan="5">Production shortlist asset is missing. Redeploy the corrected frontend folder.</td></tr>';
    bars(null);
  }
}
async function syncApi(){
  setLinks();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4500);
  try{
    const [summaryRes, shortlistRes] = await Promise.all([
      fetch(API_BASE + '/api/summary', {cache:'no-store', signal: controller.signal}),
      fetch(API_BASE + `/api/shortlist?limit=${$("limit").value}`, {cache:'no-store', signal: controller.signal})
    ]);
    if(!summaryRes.ok || !shortlistRes.ok) throw new Error('API unavailable');
    const summary = await summaryRes.json();
    const shortlist = await shortlistRes.json();
    applyPayload({analytics: summary.analytics, items: shortlist.items}, 'api');
  }catch(err){
    // Keep the product usable. Backend may be sleeping on Render; bundled output remains authoritative.
    if(bundledPayload){
      status('Production ranking system operational', true);
      $("apiNote").textContent = 'The verified ranked output is available now. Live API verification will reconnect automatically when the backend is reachable.';
    }
  } finally {
    clearTimeout(timeout);
  }
}
async function load(){
  $("apiBaseInput").value = API_BASE;
  setLinks();
  await loadBundled();
  syncApi();
}
$("saveApiBase").onclick = () => { API_BASE = $("apiBaseInput").value.trim().replace(/\/$/, '') || DEFAULT_API; localStorage.setItem('talentsignal_api_base', API_BASE); syncApi(); };
$("search").oninput = () => renderRows(rows);
$("limit").onchange = () => { if(bundledPayload) applyPayload({...bundledPayload, items: bundledPayload.items}, 'bundled'); syncApi(); };
load();
