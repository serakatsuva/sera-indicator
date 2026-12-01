/* Sera Trader — prendre une position Deriv Multipliers depuis l'app, après confirmation.
   API Deriv Options v1 (2026) : jeton personnel (PAT) + App ID -> REST /accounts -> OTP -> WebSocket authentifié.
   Le jeton reste dans le navigateur de l'utilisateur et n'est envoyé qu'à api.derivws.com.
   Les aperçus de prix (proposal) passent par la connexion publique, sans identifiant. */
(()=>{
  "use strict";
  const API="https://api.derivws.com/trading/v1/options";
  const WS_PUBLIC="wss://api.derivws.com/trading/v1/options/ws/public?app_id=1089";
  const RAW="https://raw.githubusercontent.com/serakatsuva/sera-indicator/main/data/";
  const KEY_PAT="sera.deriv.pat",KEY_APP="sera.deriv.appid",KEY_ACC="sera.deriv.account";
  const $=id=>document.getElementById(id);
  const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const num=v=>{const n=Number(v);return Number.isFinite(n)?n:null;};
  const fmt=(v,d)=>{const n=num(v);if(n==null)return"—";return n.toLocaleString("fr-FR",{maximumFractionDigits:d??(Math.abs(n)>=1000?2:Math.abs(n)>=10?3:5)});};
  const usd=v=>{const n=num(v);return n==null?"—":`${n<0?"−":""}${Math.abs(n).toLocaleString("fr-FR",{minimumFractionDigits:2,maximumFractionDigits:2})} $`;};

  const st={pat:"",app:"",accounts:[],account:null,ws:null,wsReady:null,req:0,pending:new Map(),balance:null,currency:"USD",
    contracts:new Map(),signals:[],symbols:[],sel:null,spot:null,multipliers:[],preview:null};

  /* ---------- stockage du jeton (cet appareil uniquement) ---------- */
  const store=()=>localStorage.getItem(KEY_PAT)?localStorage:sessionStorage;
  function loadCreds(){
    for(const s of [localStorage,sessionStorage]){const p=s.getItem(KEY_PAT);if(p){st.pat=p;st.app=s.getItem(KEY_APP)||"";return true;}}
    return false;
  }
  function saveCreds(pat,app,remember){
    for(const s of [localStorage,sessionStorage]){s.removeItem(KEY_PAT);s.removeItem(KEY_APP);}
    const s=remember?localStorage:sessionStorage;s.setItem(KEY_PAT,pat);s.setItem(KEY_APP,app);
    st.pat=pat;st.app=app;
  }
  function forget(){
    for(const s of [localStorage,sessionStorage]){s.removeItem(KEY_PAT);s.removeItem(KEY_APP);s.removeItem(KEY_ACC);}
    try{st.ws?.close();}catch{}
    Object.assign(st,{pat:"",app:"",accounts:[],account:null,ws:null,wsReady:null,balance:null});st.contracts.clear();
    renderAuth();renderPositions();
  }

  /* ---------- REST : comptes et OTP ---------- */
  async function rest(path,method="GET"){
    const r=await fetch(API+path,{method,headers:{Authorization:`Bearer ${st.pat}`,"Deriv-App-ID":st.app}});
    const text=await r.text();let j=null;try{j=JSON.parse(text);}catch{}
    if(!r.ok)throw new Error(j?.error?.message||j?.message||text.trim()||`HTTP ${r.status}`);
    return j;
  }
  const accId=a=>a?.account_id??a?.accountId??a?.loginid??a?.id;
  const accType=a=>String(a?.account_type??a?.type??(String(accId(a)).startsWith("DOT")||a?.is_virtual?"demo":"real")).toLowerCase();
  async function fetchAccounts(){
    const j=await rest("/accounts");
    const list=Array.isArray(j)?j:Array.isArray(j?.data)?j.data:Array.isArray(j?.data?.accounts)?j.data.accounts:Array.isArray(j?.accounts)?j.accounts:[];
    st.accounts=list.filter(a=>accId(a));
    if(!st.accounts.length)throw new Error("Aucun compte Options trouvé avec ce jeton.");
    const saved=store().getItem(KEY_ACC);
    st.account=st.accounts.find(a=>accId(a)===saved)||st.accounts.find(a=>accType(a).includes("demo"))||st.accounts[0];
  }

  /* ---------- WebSocket authentifié (OTP à usage unique) ---------- */
  function connect(){
    if(st.ws&&st.ws.readyState===1)return Promise.resolve();
    if(st.wsReady)return st.wsReady;
    st.wsReady=(async()=>{
      const j=await rest(`/accounts/${encodeURIComponent(accId(st.account))}/otp`,"POST");
      const url=j?.data?.url||j?.url;
      if(!url)throw new Error("Deriv n'a pas renvoyé d'adresse de connexion (OTP).");
      await new Promise((res,rej)=>{
        const ws=new WebSocket(url);st.ws=ws;
        const t=setTimeout(()=>rej(new Error("Connexion Deriv trop lente.")),15000);
        ws.onopen=()=>{clearTimeout(t);res();};
        ws.onerror=()=>{clearTimeout(t);rej(new Error("Connexion Deriv refusée."));};
        ws.onclose=()=>{st.ws=null;st.wsReady=null;setStatus("Déconnecté de Deriv — reconnexion à la prochaine action.","warning");};
        ws.onmessage=onMessage;
      });
      send({balance:1,subscribe:1}).catch(()=>{});
      send({proposal_open_contract:1,subscribe:1}).catch(()=>{});
    })();
    st.wsReady.catch(()=>{st.wsReady=null;});
    return st.wsReady;
  }
  function send(msg,ws=st.ws){
    return new Promise((res,rej)=>{
      if(!ws||ws.readyState!==1)return rej(new Error("Non connecté à Deriv."));
      const id=++st.req;st.pending.set(id,{res,rej});
      ws.send(JSON.stringify({...msg,req_id:id}));
      setTimeout(()=>{if(st.pending.has(id)){st.pending.delete(id);rej(new Error("Pas de réponse de Deriv."));}},20000);
    });
  }
  function onMessage(ev){
    let m;try{m=JSON.parse(ev.data);}catch{return;}
    if(m.msg_type==="balance"&&m.balance){st.balance=num(m.balance.balance);st.currency=m.balance.currency||st.currency;renderAuth();}
    if(m.msg_type==="proposal_open_contract"&&m.proposal_open_contract?.contract_id){
      const c=m.proposal_open_contract;
      if(c.is_sold||c.status==="sold"||c.status==="won"||c.status==="lost")st.contracts.delete(c.contract_id);else st.contracts.set(c.contract_id,c);
      renderPositions();
    }
    const p=st.pending.get(Number(m.req_id));
    if(p){
      st.pending.delete(Number(m.req_id));
      m.error?p.rej(new Error(m.error.message||m.error.code)):p.res(m);
    }
  }

  /* ---------- connexion publique (prix, contrats, aperçu) ---------- */
  let pub=null,pubReady=null;
  function publicWs(){
    if(pub&&pub.readyState===1)return Promise.resolve(pub);
    if(pubReady)return pubReady;
    pubReady=new Promise((res,rej)=>{
      const ws=new WebSocket(WS_PUBLIC);
      ws.onopen=()=>{pub=ws;res(ws);};
      ws.onerror=()=>{pubReady=null;rej(new Error("Flux public Deriv indisponible."));};
      ws.onclose=()=>{pub=null;pubReady=null;};
      ws.onmessage=ev=>{let m;try{m=JSON.parse(ev.data);}catch{return;}
        if(m.msg_type==="tick"&&m.tick&&st.sel&&(m.tick.underlying_symbol||m.tick.symbol)===st.sel.symbol){st.spot=num(m.tick.quote);renderSpot();}
        onMessage(ev);};
    });
    return pubReady;
  }
  const pubSend=async msg=>send(msg,await publicWs());

  /* ---------- signaux Sera ---------- */
  async function load(name){
    for(const url of [`${RAW}${name}?t=${Date.now()}`,`./data/${name}?t=${Date.now()}`]){
      try{const r=await fetch(url,{cache:"no-store"});if(r.ok)return await r.json();}catch{}
    }
    return null;
  }
  async function loadSignals(){
    const [lt,pb]=await Promise.all([load("live-targets.json"),load("playbook-signals.json")]);
    const out=[],seen=new Set();
    const add=s=>{const k=s.symbol+"|"+s.side;if(!s.symbol||!["BUY","SELL"].includes(s.side)||seen.has(k))return;seen.add(k);out.push(s);};
    for(const r of pb?.markets||[])if(["BUY","SELL"].includes(r.final_verdict)&&r.levels&&r.liquidity_sweep)
      add({status:"VALID",symbol:r.symbol,side:r.final_verdict,title:`${r.market} · ${r.final_verdict} · Dérive`,entry:num(r.levels.entry),sl:num(r.levels.sl),tp1:num(r.levels.tp1),tp2:num(r.levels.tp2),tp3:num(r.levels.tp3)});
    for(const t of lt?.trades||[])add({status:"VALID",symbol:t.symbol,side:t.side,title:`${t.market} · ${t.side} · ${t.source==="drift"?"Dérive":"Swing"}`,entry:t.entry,sl:t.sl,tp1:t.tp1,tp2:t.tp2,tp3:t.tp3});
    for(const p of lt?.pending||[])add({status:"PENDING",symbol:p.symbol,side:p.side,title:p.title,entry:p.entry,sl:p.sl,tp1:p.tp1});
    st.signals=out;renderSignals();
  }
  async function loadSymbols(){
    try{
      const m=await pubSend({active_symbols:"brief"});
      st.symbols=(m.active_symbols||[]).filter(s=>s.exchange_is_open!==0&&["synthetic_index","forex"].includes(s.market))
        .map(s=>({symbol:s.underlying_symbol||s.symbol,name:s.underlying_symbol_name||s.display_name||s.symbol,market:s.market}))
        .sort((a,b)=>a.market.localeCompare(b.market)||a.name.localeCompare(b.name,"fr"));
      const sel=$("trSymbol");
      sel.innerHTML=`<option value="">— choisir un marché —</option>`+["synthetic_index","forex"].map(g=>`<optgroup label="${g==="forex"?"Forex":"Indices synthétiques"}">${
        st.symbols.filter(s=>s.market===g).map(s=>`<option value="${esc(s.symbol)}">${esc(s.name)}</option>`).join("")}</optgroup>`).join("");
    }catch(e){setStatus(e.message,"error");}
  }

  /* ---------- sélection d'un marché / signal ---------- */
  async function select(sym,signal){
    st.sel={symbol:sym,signal:signal||null};st.spot=null;st.preview=null;
    $("trSymbol").value=sym;
    if(signal){$("trSide").value=signal.side;$("trSlPrice").value=signal.sl??"";$("trTpPrice").value=signal.tp1??"";
      $("trTpPick").innerHTML=["tp1","tp2","tp3"].filter(k=>signal[k]).map(k=>`<option value="${signal[k]}">${k.toUpperCase()} · ${fmt(signal[k])}</option>`).join("")||`<option value="">—</option>`;}
    $("trTpPick").closest("label").hidden=!signal;
    renderPreview();
    if(signal?.status==="PENDING")setStatus("🟠 Ce signal n'est <b>pas encore validé</b> : la stratégie conseille d'attendre le 🟢 avant d'entrer.","warning");
    try{
      const ws=await publicWs();
      if(st.subscribed?.length)try{ws.send(JSON.stringify({forget_all:"ticks"}));}catch{}
      ws.send(JSON.stringify({ticks:sym,subscribe:1}));st.subscribed=[sym];
      const c=await pubSend({contracts_for:sym});
      const mult=(c.contracts_for?.available||[]).find(x=>x.contract_type==="MULTUP");
      st.multipliers=mult?.multiplier_range||[];
      $("trMult").innerHTML=st.multipliers.map(m=>`<option value="${m}">x${m}</option>`).join("");
      if(!st.multipliers.length)setStatus("Ce marché n'accepte pas les Multipliers sur Deriv.","warning");
      else {suggestMultiplier();if(signal?.status!=="PENDING")setStatus("","");}
    }catch(e){setStatus(e.message,"error");}
  }

  /* Montant en $ d'un mouvement de prix pour une position Multipliers : mise × multiplicateur × variation relative. */
  const amountAt=(stake,mult,spot,level)=>stake*mult*Math.abs(level-spot)/spot;
  function suggestMultiplier(){
    const stake=num($("trStake").value),sl=num($("trSlPrice").value),spot=st.spot;
    if(!stake||!sl||!spot||!st.multipliers.length)return;
    // plus grand multiplicateur dont le SL coûte au plus 90 % de la mise (sinon le stop-out passe avant le SL)
    const ok=st.multipliers.filter(m=>amountAt(stake,m,spot,sl)<=0.9*stake);
    const m=ok.length?Math.max(...ok):Math.min(...st.multipliers);
    $("trMult").value=String(m);
  }

  function orderFromForm(){
    const sym=$("trSymbol").value,side=$("trSide").value,stake=num($("trStake").value),mult=num($("trMult").value);
    const slPrice=num($("trSlPrice").value),tpPrice=num($("trTpPrice").value),spot=st.spot;
    if(!sym)throw new Error("Choisis un marché.");
    if(!stake||stake<=0)throw new Error("Indique une mise en $.");
    if(!mult)throw new Error("Choisis un multiplicateur.");
    if(spot&&slPrice&&((side==="BUY"&&slPrice>=spot)||(side==="SELL"&&slPrice<=spot)))throw new Error(`Le SL doit être ${side==="BUY"?"sous":"au-dessus"} du prix actuel.`);
    if(spot&&tpPrice&&((side==="BUY"&&tpPrice<=spot)||(side==="SELL"&&tpPrice>=spot)))throw new Error(`Le TP doit être ${side==="BUY"?"au-dessus":"sous"} du prix actuel.`);
    const limit={};
    if(spot&&slPrice){const a=Math.round(amountAt(stake,mult,spot,slPrice)*100)/100;if(a<stake)limit.stop_loss=Math.max(0.1,a);}
    if(spot&&tpPrice)limit.take_profit=Math.max(0.1,Math.round(amountAt(stake,mult,spot,tpPrice)*100)/100);
    return {proposal:1,amount:stake,basis:"stake",contract_type:side==="BUY"?"MULTUP":"MULTDOWN",currency:st.currency||"USD",
      multiplier:mult,underlying_symbol:sym,...(Object.keys(limit).length?{limit_order:limit}:{})};
  }

  async function preview(){
    try{
      if(!st.spot)throw new Error("Prix en direct pas encore reçu, réessaie dans 2 secondes.");
      const order=orderFromForm();
      setStatus("Calcul de l'aperçu chez Deriv…","loading");
      const m=await pubSend(order);
      st.preview={order,proposal:m.proposal};
      setStatus("","");
    }catch(e){st.preview=null;setStatus(e.message,"error");}
    renderPreview();
  }

  /* ---------- ouverture après confirmation ---------- */
  function askConfirm(html,label,danger){
    return new Promise(res=>{
      const box=$("trConfirm");$("trConfirmBody").innerHTML=html;
      const ok=$("trConfirmOk");ok.textContent=label;ok.classList.toggle("danger",!!danger);
      box.hidden=false;
      const done=v=>{box.hidden=true;ok.onclick=null;$("trConfirmCancel").onclick=null;res(v);};
      ok.onclick=()=>done(true);$("trConfirmCancel").onclick=()=>done(false);
    });
  }
  const isDemo=()=>accType(st.account).includes("demo");
  async function openPosition(){
    if(!st.account)return setStatus("Connecte d'abord ton compte Deriv (étape 1).","warning");
    if(!st.preview)return setStatus("Clique d'abord sur « Prévisualiser ».","warning");
    const {order,proposal:p}=st.preview,lo=p.limit_order||{};
    const early=st.sel?.signal?.status==="PENDING"?`<p class="sell">🟠 Signal pas encore validé — entrée anticipée.</p>`:"";
    const ok=await askConfirm(early+`
      <div class="tr-acc ${isDemo()?"demo":"real"}">${isDemo()?"COMPTE DÉMO":"⚠️ COMPTE RÉEL — ARGENT RÉEL"}</div>
      <p><b>${esc(nameOf(order.underlying_symbol))}</b> · <b class="${order.contract_type==="MULTUP"?"buy":"sell"}">${order.contract_type==="MULTUP"?"BUY (hausse)":"SELL (baisse)"}</b></p>
      <p>Mise <b>${usd(order.amount)}</b> · multiplicateur <b>x${order.multiplier}</b> · commission ${usd(p.commission)}</p>
      <p>SL ${lo.stop_loss?`<b>${fmt(lo.stop_loss.value)}</b> (${usd(lo.stop_loss.order_amount)})`:"aucun"} · TP ${lo.take_profit?`<b>${fmt(lo.take_profit.value)}</b> (${usd(lo.take_profit.order_amount)})`:"aucun"}</p>
      <p>Perte maximale : <b>${usd(-order.amount)}</b> (stop-out à ${fmt(lo.stop_out?.value)})</p>`,"Confirmer et ouvrir",!isDemo());
    if(!ok)return setStatus("Ouverture annulée.","warning");
    try{
      setStatus("Connexion sécurisée à Deriv…","loading");
      await connect();
      const fresh=await send({...order,currency:st.currency||order.currency});
      const r=await send({buy:fresh.proposal.id,price:order.amount});
      const b=r.buy||{};
      setStatus(`✅ Position ouverte · contrat ${esc(b.contract_id)} · payé ${usd(b.buy_price)}. Elle apparaît dans « Mes positions ».`,"success");
      st.preview=null;renderPreview();
      send({proposal_open_contract:1,contract_id:b.contract_id,subscribe:1}).catch(()=>{});
    }catch(e){setStatus(`Ouverture refusée par Deriv : ${esc(e.message)}`,"error");}
  }
  async function closePosition(id){
    const c=st.contracts.get(Number(id))||st.contracts.get(id);if(!c)return;
    const ok=await askConfirm(`<p>Clôturer <b>${esc(c.display_name||nameOf(c.underlying_symbol||c.underlying))}</b> maintenant au prix du marché ?</p>
      <p>Résultat actuel : <b class="${num(c.profit)>=0?"buy":"sell"}">${usd(c.profit)}</b></p>`,"Clôturer maintenant",true);
    if(!ok)return;
    try{await connect();const r=await send({sell:c.contract_id,price:0});setStatus(`Position clôturée · vendue ${usd(r.sell?.sold_for)}.`,"success");st.contracts.delete(c.contract_id);renderPositions();}
    catch(e){setStatus(`Clôture refusée : ${esc(e.message)}`,"error");}
  }

  /* ---------- rendu ---------- */
  const nameOf=sym=>st.symbols.find(s=>s.symbol===sym)?.name||sym;
  function setStatus(html,kind){const el=$("trStatus");if(!el)return;el.className=`notice ${kind||""}`;el.innerHTML=html;el.hidden=!html;}
  function renderAuth(){
    const on=!!st.account;
    $("trAuthForm").hidden=on;$("trAuthOn").hidden=!on;
    if(on){
      $("trAccount").innerHTML=st.accounts.map(a=>`<option value="${esc(accId(a))}" ${accId(a)===accId(st.account)?"selected":""}>${accType(a).includes("demo")?"DÉMO":"RÉEL"} · ${esc(accId(a))} · ${esc(a.currency||"")}</option>`).join("");
      $("trBalance").textContent=st.balance==null?"…":`${usd(st.balance).replace(" $","")} ${st.currency}`;
      $("trAccBadge").textContent=isDemo()?"DÉMO":"RÉEL";$("trAccBadge").className=`tr-badge ${isDemo()?"demo":"real"}`;
    }
  }
  function renderSignals(){
    const box=$("trSignals");if(!box)return;
    box.innerHTML=st.signals.length?st.signals.map((s,i)=>`<button type="button" class="tr-sig ${s.status==="VALID"?"valid":"pending"}" data-sig="${i}">
      <span>${s.status==="VALID"?"🟢":"🟠"} ${esc(s.title)}</span><small>Entrée ${fmt(s.entry)} · SL ${fmt(s.sl)} · TP1 ${fmt(s.tp1)}${s.status==="PENDING"?" · attendre 🟢":""}</small></button>`).join("")
      :`<p class="tr-muted">Aucun signal 🟢 ou 🟠 pour le moment. Tu peux choisir un marché à la main ci-dessous.</p>`;
  }
  function renderSpot(){const el=$("trSpot");if(el)el.textContent=st.spot==null?"…":fmt(st.spot);if(!st.preview)renderRisk();}
  function renderRisk(){
    const el=$("trRisk");if(!el)return;
    const stake=num($("trStake").value),mult=num($("trMult").value),sl=num($("trSlPrice").value),tp=num($("trTpPrice").value),spot=st.spot;
    if(!stake||!mult||!spot){el.textContent="";return;}
    const slA=sl?amountAt(stake,mult,spot,sl):null,tpA=tp?amountAt(stake,mult,spot,tp):null;
    el.innerHTML=`Exposition ${usd(stake*mult)} · ${sl?`perte au SL ≈ <b class="sell">${usd(-Math.min(slA,stake))}</b>${slA>=stake?" ⚠️ le stop-out (toute la mise) arrive avant ton SL : baisse le multiplicateur":""}`:"pas de SL : perte max = la mise"} · ${tp?`gain au TP ≈ <b class="buy">${usd(tpA)}</b>`:"pas de TP"}`;
  }
  function renderPreview(){
    renderRisk();
    const el=$("trPreview");if(!el)return;
    if(!st.preview){el.innerHTML="";$("trOpen").disabled=true;return;}
    const {order,proposal:p}=st.preview,lo=p.limit_order||{};
    el.innerHTML=`<div class="tr-prev">
      <div><small>Prix actuel</small><b>${fmt(p.spot)}</b></div>
      <div><small>Commission</small><b>${usd(p.commission)}</b></div>
      <div class="sell"><small>Stop loss</small><b>${lo.stop_loss?`${fmt(lo.stop_loss.value)} · ${usd(lo.stop_loss.order_amount)}`:"—"}</b></div>
      <div class="buy"><small>Take profit</small><b>${lo.take_profit?`${fmt(lo.take_profit.value)} · ${usd(lo.take_profit.order_amount)}`:"—"}</b></div>
      <div class="sell"><small>Stop-out (mise perdue)</small><b>${fmt(lo.stop_out?.value)} · ${usd(lo.stop_out?.order_amount)}</b></div>
      <div><small>Mise / exposition</small><b>${usd(order.amount)} / ${usd(order.amount*order.multiplier)}</b></div></div>`;
    $("trOpen").disabled=false;
  }
  function renderPositions(){
    const box=$("trPositions");if(!box)return;
    const list=[...st.contracts.values()];
    if(!st.account){box.innerHTML=`<p class="tr-muted">Connecte ton compte pour voir tes positions.</p>`;return;}
    box.innerHTML=list.length?`<table><thead><tr><th>Marché</th><th>Sens</th><th>Mise</th><th>Prix</th><th>Résultat</th><th></th></tr></thead><tbody>${list.map(c=>`<tr>
      <td>${esc(c.display_name||nameOf(c.underlying_symbol||c.underlying))}</td>
      <td class="${String(c.contract_type).includes("UP")?"buy":"sell"}">${String(c.contract_type).includes("UP")?"BUY":"SELL"} x${esc(c.multiplier)}</td>
      <td>${usd(c.buy_price)}</td><td>${fmt(c.current_spot)}</td>
      <td class="${num(c.profit)>=0?"buy":"sell"}"><b>${usd(c.profit)}</b></td>
      <td><button type="button" class="tr-close" data-close="${esc(c.contract_id)}">Clôturer</button></td></tr>`).join("")}</tbody></table>`
      :`<p class="tr-muted">Aucune position ouverte.</p>`;
  }

  /* ---------- liens profonds : #trader?sym=CRASH500&side=BUY&sl=..&tp=.. ---------- */
  function deepLink(){
    const q=new URLSearchParams((location.hash.split("?")[1])||"");
    const sym=q.get("sym");if(!sym)return;
    const s={symbol:sym,side:q.get("side")==="SELL"?"SELL":"BUY",sl:num(q.get("sl")),tp1:num(q.get("tp")),entry:num(q.get("entry")),title:sym,status:"VALID"};
    select(sym,s);
  }

  async function connectFromForm(){
    const pat=$("trPat").value.trim(),app=$("trApp").value.trim();
    if(!pat||!app)return setStatus("Colle ton jeton personnel Deriv et ton App ID.","warning");
    saveCreds(pat,app,$("trRemember").checked);
    $("trPat").value="";
    await signIn();
  }
  async function signIn(){
    try{
      setStatus("Vérification du jeton chez Deriv…","loading");
      await fetchAccounts();renderAuth();
      await connect();
      setStatus(`Connecté · compte ${isDemo()?"DÉMO":"RÉEL"} ${esc(accId(st.account))}.`,"success");
    }catch(e){
      setStatus(`Connexion impossible : ${esc(e.message)}. Vérifie le jeton (droit « Trade ») et l'App ID.`,"error");
      st.account=null;renderAuth();
    }
    renderPositions();
  }

  function bind(){
    $("trConnect").addEventListener("click",connectFromForm);
    $("trForget").addEventListener("click",()=>{forget();setStatus("Jeton effacé de cet appareil.","success");});
    $("trAccount").addEventListener("change",async e=>{
      st.account=st.accounts.find(a=>accId(a)===e.target.value);store().setItem(KEY_ACC,accId(st.account));
      try{st.ws?.close();}catch{};st.ws=null;st.wsReady=null;st.contracts.clear();st.balance=null;renderAuth();renderPositions();
      try{await connect();setStatus(`Compte ${isDemo()?"DÉMO":"RÉEL"} sélectionné.`,isDemo()?"success":"warning");}catch(err){setStatus(esc(err.message),"error");}
    });
    $("trSignals").addEventListener("click",e=>{const b=e.target.closest("[data-sig]");if(!b)return;const s=st.signals[Number(b.dataset.sig)];select(s.symbol,s);});
    $("trSymbol").addEventListener("change",e=>{if(e.target.value)select(e.target.value,null);});
    $("trTpPick").addEventListener("change",e=>{$("trTpPrice").value=e.target.value;st.preview=null;renderPreview();});
    for(const id of ["trSide","trStake","trMult","trSlPrice","trTpPrice"])$(id).addEventListener("input",()=>{st.preview=null;renderPreview();});
    $("trStake").addEventListener("change",suggestMultiplier);
    $("trPreviewBtn").addEventListener("click",preview);
    $("trOpen").addEventListener("click",openPosition);
    $("trRefresh").addEventListener("click",loadSignals);
    $("trPositions").addEventListener("click",e=>{const b=e.target.closest("[data-close]");if(b)closePosition(b.dataset.close);});
  }

  async function init(){
    if(!$("trader"))return;
    bind();renderAuth();renderPositions();
    await loadSymbols();
    loadSignals();setInterval(loadSignals,60000);
    if(location.hash.startsWith("#trader"))deepLink();
    window.addEventListener("hashchange",()=>{if(location.hash.startsWith("#trader?"))deepLink();});
    if(loadCreds())signIn();
  }
  window.SeraTrader={amountAt};
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init);else init();
})();
