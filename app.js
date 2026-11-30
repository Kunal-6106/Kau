const $ = id => document.getElementById(id);
let recognition=null, recorder=null, stream=null, chunks=[], audioBlob=null, recording=false, seconds=0, timer=null;
let questions=[], qi=0, answers=[], draftId=null, lastAnswer="", activeQuestion=null;
let autosaveTimer=null, autosavePromise=Promise.resolve(), autosaveRevision=0;

async function api(url,opt={}) {
  const r=await fetch(url,opt); let d={};
  try { d=await r.json(); } catch {}
  if(!r.ok) throw Error(d.error||`Request failed (${r.status})`);
  return d;
}
function toast(s){const t=$("toast");t.textContent=s;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),2600)}
function go(v){
  document.querySelectorAll(".view").forEach(x=>x.classList.toggle("active",x.id===v));
  document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x.dataset.view===v));
  $("crumb").textContent=({home:"Overview",capture:"Capture knowledge",library:"Knowledge library",learn:"Learn from masters"})[v];
  if(v==="library")loadLibrary(); if(v==="home")stats(); window.scrollTo(0,0);
}
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>go(b.dataset.view));
document.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>go(b.dataset.go));
function wispr(){$("modal").classList.remove("hidden")}
$("wisprTop").onclick=wispr; $("wisprInline").onclick=wispr;
$("closeModal").onclick=()=>$("modal").classList.add("hidden");
document.querySelectorAll("[data-wispr-focus]").forEach(button=>button.onclick=()=>{
  const field=$(button.dataset.wisprFocus);
  field?.focus();
  if(field)toast("Field ready. Activate your Wispr Flow shortcut to dictate here.");
});

function dictate(el,lang,continuous=false){
  const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SR){toast("Browser dictation unavailable. Use Wispr Flow or type.");return}
  try{
    recognition=new SR(); recognition.lang=lang; recognition.continuous=continuous; recognition.interimResults=true;
    let final=el.value;
    recognition.onresult=e=>{
      let interim="";
      for(let i=e.resultIndex;i<e.results.length;i++){
        const t=e.results[i][0].transcript;
        if(e.results[i].isFinal) final+=(final?" ":"")+t; else interim+=t;
      }
      el.value=(final+" "+interim).trim();
    };
    recognition.onerror=e=>toast("Speech issue: "+e.error+". Review or repeat.");
    recognition.start();
  }catch{toast("Could not start speech recognition.")}
}
function speak(t,lang=$("language")?.value||"hi-IN"){
  if(!window.speechSynthesis)return;
  speechSynthesis.cancel(); const u=new SpeechSynthesisUtterance(t);u.lang=lang;speechSynthesis.speak(u);
}
function fmt(s){return String(Math.floor(s/60)).padStart(2,"0")+":"+String(s%60).padStart(2,"0")}

async function start(){
  if(!$("consent").checked)return toast("Consent is required before recording.");
  if(!navigator.mediaDevices?.getUserMedia)return toast("Use localhost/HTTPS and allow microphone access.");
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:true});chunks=[];
    recorder=new MediaRecorder(stream);
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    recorder.onstop=()=>{audioBlob=new Blob(chunks,{type:recorder.mimeType||"audio/webm"});stream?.getTracks().forEach(t=>t.stop())};
    recorder.start();recording=true;seconds=0;
    $("record").classList.add("recording");$("record").textContent="■";
    $("recTitle").textContent="Listening to your story…";
    $("recHint").textContent="Speak naturally. Stop when you have finished.";
    $("recState").textContent="● RECORDING";
    timer=setInterval(()=>$("timer").textContent=fmt(++seconds),1000);
    dictate($("transcript"),$("language").value,true);
  }catch(e){toast("Microphone permission unavailable. Use Wispr Flow or type.")}
}
function stop(){
  try{recognition?.stop()}catch{}
  if(recorder&&recorder.state!=="inactive")recorder.stop();
  recording=false;clearInterval(timer);
  $("record").classList.remove("recording");$("record").textContent="●";
  $("recTitle").textContent="Recording captured.";
  $("recHint").textContent="Review and correct the transcript before saving.";
  $("recState").textContent="● READY";toast("Recording stopped.");
}
$("record").onclick=()=>recording?stop():start();
$("listen").onclick=()=>speak($("transcript").value);

async function beginInterview(){
  const transcript=$("transcript").value.trim();
  if(!transcript)return toast("Record or dictate a story first.");
  if(!$("consent").checked)return toast("Consent is required before saving.");
  try{
    const draft=await api("/api/drafts",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({craft:$("craft").value,artisan:$("artisan").value,experience:$("experience").value,
        language:$("language").value,transcript,consent:true})});
    draftId=draft.id; answers=[];
    autosaveTimer&&clearTimeout(autosaveTimer);autosavePromise=Promise.resolve();
    const q=await api("/api/interview/questions?craft="+encodeURIComponent($("craft").value));
    questions=q.questions||[]; qi=0;
    $("title").value=$("craft").value+": artisan knowledge";
    $("materials").value="Not separately identified. Add only materials named by the artisan.";
    $("steps").value=transcript;
    $("precautions").value="Not documented. Ask the artisan before adding precautions.";
    $("unknowns").value="Materials, decision rules, timings and failure conditions must be confirmed by the artisan.";
    $("review").classList.add("hidden");$("complete").classList.add("hidden");
    $("questions").classList.remove("hidden");
    $("qstatus").textContent="Guided interview. Each answer is saved immediately. No AI wait.";
    activeQuestion={question:questions[0],adaptive:false};
    showQ();toast("Interview started. Your opening story is saved.");
  }catch(e){toast(e.message)}
}
$("extract").onclick=beginInterview;

function showQ(next=activeQuestion){
  activeQuestion=next;
  if(!activeQuestion){
    $("questions").classList.add("hidden");$("review").classList.remove("hidden");
    $("qstatus").textContent="Interview complete. Your answers are saved. Review the guide before approval.";
    return;
  }
  $("question").textContent=activeQuestion.question;
  $("answer").value="";
  $("answerSaveState").textContent="";
  $("qstatus").textContent=activeQuestion.adaptive?"A follow-up based on your answer · Saved before moving on":"Craft question · Your answer is saved before the next question";
  speak(activeQuestion.question);
}
function updateLocalAnswer(current,answer){
  const old=answers.find(item=>item.question===current.question);
  if(old){old.answer=answer;old.adaptive=current.adaptive;}
  else answers.push({question:current.question,answer,adaptive:current.adaptive});
}
async function persistAnswer(current,answer){
  return api(`/api/drafts/${draftId}/answer`,{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({question:current.question,answer,adaptive:current.adaptive,topic:current.topic})});
}
$("answer").addEventListener("input",()=>{
  clearTimeout(autosaveTimer);
  if(!draftId||!activeQuestion||!$("answer").value.trim()){
    $("answerSaveState").textContent="";return;
  }
  $("answerSaveState").textContent="Your answer will save as you dictate…";
  autosaveTimer=setTimeout(()=>{
    const current=activeQuestion, answer=$("answer").value.trim(), revision=++autosaveRevision;
    autosavePromise=autosavePromise.catch(()=>{}).then(()=>persistAnswer(current,answer)).then(()=>{
      updateLocalAnswer(current,answer);
      if(revision===autosaveRevision&&activeQuestion?.question===current.question)
        $("answerSaveState").textContent="Saved to this interview";
    }).catch(e=>{
      if(revision===autosaveRevision)$("answerSaveState").textContent="Save paused. Keep this field open and try again.";
      console.warn("Interview autosave failed",e);
    });
  },700);
});
async function saveCurrentAnswer(skip=false){
  if(!draftId)return toast("Start a new interview first.");
  const answer=skip?"":$("answer").value.trim();
  const current=activeQuestion;
  if(!current)return;
  try{
    clearTimeout(autosaveTimer);
    await autosavePromise;
    const result=await persistAnswer(current,answer);
    updateLocalAnswer(current,answer);
    activeQuestion=result.next;
    qi++;showQ(activeQuestion);
  }catch(e){toast("Could not save this answer: "+e.message)}
}
$("answerMic").onclick=()=>dictate($("answer"),$("language").value);
$("skip").onclick=()=>saveCurrentAnswer(true);
$("saveAnswer").onclick=()=>saveCurrentAnswer(false);

$("aiEnhance").onclick=async()=>{
  if(!draftId)return toast("Start an interview first.");
  const btn=$("aiEnhance");btn.disabled=true;btn.textContent="Trying local AI…";
  $("aiStatus").textContent="Optional local enhancement. Your saved interview is safe if this times out.";
  try{
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),48000);
    const r=await fetch("/api/extract",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({craft:$("craft").value,language:$("language").value,transcript:$("transcript").value,answers}),
      signal:controller.signal});
    clearTimeout(timeout);const d=await r.json();
    if(!r.ok)throw Error(d.error||"Local AI failed");
    const g=d.result||{};
    $("title").value=g.title||$("title").value;
    $("materials").value=g.materials||$("materials").value;
    $("steps").value=g.steps||$("steps").value;
    $("precautions").value=g.precautions||$("precautions").value;
    $("unknowns").value=(g.unknowns||[]).join("\n");
    $("aiStatus").textContent=d.mode==="ollama_local"?"Local AI draft received. Verify every detail before approval.":"Local AI unavailable. Kept the artisan's original transcript and answers.";
    toast(d.mode==="ollama_local"?"Optional AI draft ready. Review carefully.":"No AI enhancement; your interview is intact.");
  }catch(e){
    $("aiStatus").textContent="Local AI did not respond in time. Your saved answers are safe; continue with manual review.";
    toast("AI timed out. Your work is safe.");
  }finally{btn.disabled=false;btn.textContent="✧ Try local AI enhancement (optional)";}
};

$("approve").onclick=async()=>{
  if(!draftId)return toast("No draft to approve.");
  if(!$("consent").checked)return toast("Consent is required.");
  try{
    const guide={title:$("title").value,materials:$("materials").value,steps:$("steps").value,precautions:$("precautions").value};
    await api(`/api/drafts/${draftId}/guide`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(guide)});
    const f=new FormData();if(audioBlob)f.append("audio",audioBlob,"artisan-recording.webm");
    const r=await api(`/api/drafts/${draftId}/approve`,{method:"POST",body:f});
    $("completeText").textContent=`${guide.title} is approved and added to the library. ${r.audio_saved?"Original audio stored.":"Transcript and interview answers stored; no audio file was captured."}`;
    $("review").classList.add("hidden");$("complete").classList.remove("hidden");
    stats();toast("Guide approved and published.");
  }catch(e){toast(e.message)}
};
$("newSession").onclick=()=>location.reload();

async function stats(){try{$("guideCount").textContent=(await api("/api/knowledge")).length}catch{}}
function esc(s){return String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function loadLibrary(){
  try{
    const rows=await api("/api/knowledge?q="+encodeURIComponent($("search").value||""));
    $("guides").innerHTML=rows.length?rows.map(r=>`<article class="guide"><small class="approved">✓ EXPERT APPROVED</small><h3>${esc(r.title)}</h3><p>${esc(r.craft)} · ${esc(r.artisan)}</p><p>${esc((r.steps||"").slice(0,150))}</p><button class="outline" data-id="${r.id}">Read guide →</button></article>`).join(""):'<div class="empty">No approved guides yet. Preserve a skill to begin the archive.</div>';
    document.querySelectorAll("[data-id]").forEach(b=>b.onclick=()=>openGuide(b.dataset.id));
  }catch(e){$("guides").textContent=e.message}
}
$("search").oninput=loadLibrary;
async function openGuide(id){
  const r=await api("/api/knowledge/"+id);
  $("learnerQuestion").value="Tell me about "+r.title;
  const qa=(r.answers||[]).filter(x=>x.answer).map(x=>`Q: ${x.question}\nA: ${x.answer}`).join("\n\n");
  $("answerBox").textContent=`${r.title}\n${r.craft} · ${r.artisan}\n\nMaterials & tools:\n${r.materials}\n\nArtisan's knowledge:\n${r.steps}\n\nInterview notes:\n${qa}\n\nPrecautions:\n${r.precautions}`;
  $("answerBox").classList.remove("hidden");go("learn");
}
$("learnerMic").onclick=()=>dictate($("learnerQuestion"),"hi-IN");
$("ask").onclick=async()=>{
  const q=$("learnerQuestion").value.trim();if(!q)return toast("Ask a question first.");
  try{
    const r=await api("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:q})});
    lastAnswer=r.answer;
    $("answerBox").innerHTML=`${esc(r.answer).replace(/\n/g,"<br>")}${r.sources?.length?`<hr><small>Sources: ${r.sources.map(s=>esc(s.title)+" · "+esc(s.artisan)).join("; ")}</small>`:"<hr><small>No approved source matched this question.</small>"}`;
    $("answerBox").classList.remove("hidden");$("speakAnswer").classList.remove("hidden");
  }catch(e){toast(e.message)}
};
$("speakAnswer").onclick=()=>speak(lastAnswer,"hi-IN");
(async()=>{
  try{
    const h=await api("/api/health");
    $("backend").textContent=h.ai_configured?"Ollama optional · adaptive interview":"Adaptive interview · no AI wait";
  }catch{$("backend").textContent="Backend unavailable"}
  stats();
})();
