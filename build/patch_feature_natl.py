#!/usr/bin/env python3
"""
Olympus — a second featured event: the North Atlantic cold blob. And El Niño,
brought up to date.

David, 27 Nov 2026: update the El Niño section; add a section on the cold blob
in the North Atlantic, with the anomaly visible on the maps, toggled on and off.

What that takes
---------------
  - Two layers, because "the cold blob" names two different things and a
    reader should be able to switch them separately:
      natl   this week's SST anomaly against 1991-2020 (NOAA OISST v2.1 minus
             NOAA PSL's 1991-2020 daily climatology), pale-blue contours at
             -0.5 (dashed), -1 and -2 °C, the stated box, and the cold patch's
             centre. On by default. Drawn on the globe and the Arctic disc,
             which reaches 45°N and so holds most of the box.
      hole   the warming hole: NOAA ERSSTv5's linear trend 1900 -> last
             complete year, per 2° cell, as a lavender line where the trend is
             zero (the sea there has not warmed in 125 years) and a thinner one
             at -0.2 °C per century. Off by default.
    Both are contours, like El Niño's, so the map keeps one colour scale.

  - The right rail's featured card becomes two tabs, El Niño and Cold blob.
    The blob has no agency status to quote, so its card says that every number
    on it is computed here from NOAA's fields, and what each one is.

  - It says what the data says this week, which is not the headline: the box as
    a whole is close to its 1991-2020 normal; the cold is a patch east of
    Newfoundland. The long-term signal is the box falling behind the rest of
    the ocean, and the chart shows exactly that series.

  - El Niño: the field's base is corrected (it was 1971-2000, labelled
    1991-2020; see ingest/oisst.py), NOAA's probability sentence is back on the
    card (the parser missed November's wording), and the card gains the weekly
    relative Niño-3.4 over the three years the page carries.

  - The Deck log gets the blob too: a "This month" group, both layers in the
    layer table, a Series entry with CSV, and a Sources card. The same edits
    are applied to build/decklog/decklog.js so a rebuild of the log keeps them.

Exact-string anchors, applied in order; each must match once or nothing is
written.

  python build/patch_feature_natl.py [--dry]     # patches dist/deck.html and build/decklog/decklog.js
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

CSS = r'''
/* ---------- featured events: two tabs ---------- */
.ftabs{display:flex;gap:0;border-bottom:1px solid var(--line)}
.ftabs button{flex:1;font-family:var(--disp);font-size:10px;letter-spacing:.16em;text-transform:uppercase;padding:8px 6px 7px;color:var(--ink3);border:0;border-bottom:2px solid transparent;background:none;cursor:pointer}
.ftabs button[aria-pressed="true"]{color:var(--ink);border-bottom-color:#F2C6A4}
.ftabs button[data-ft="natl"][aria-pressed="true"]{border-bottom-color:#9CCBF0}
.ftabs button:hover,.ftabs button:focus-visible{color:var(--ice)}
.feat.natl{background:linear-gradient(180deg,rgba(110,170,230,.10),rgba(110,170,230,0) 70%)}
.feat.natl h3{color:#BFE0FA}
.feat.natl .fk .tag{background:rgba(110,170,230,.2);color:#BFE0FA}
.feat.natl .out{border-left-color:rgba(130,190,240,.6)}
.feat .chart2 canvas{height:62px}
html[data-skin="lab"] .ftabs button{font-size:11px;letter-spacing:.02em;text-transform:none;font-weight:500}
html[data-skin="lab"] .ftabs button[aria-pressed="true"]{color:#1D2731;border-bottom-color:#A2481B}
html[data-skin="lab"] .ftabs button[data-ft="natl"][aria-pressed="true"]{border-bottom-color:#2C6FA8}
html[data-skin="lab"] .feat.natl{background:linear-gradient(180deg,rgba(44,111,168,.07),rgba(44,111,168,0) 70%)}
html[data-skin="lab"] .feat.natl h3{color:#24618F}
html[data-skin="lab"] .feat.natl .fk .tag{background:rgba(44,111,168,.12);color:#24618F}
html[data-skin="lab"] .feat.natl .out{border-left-color:rgba(44,111,168,.5)}
'''

PANEL_OLD = '''<section class="col rrail">
      <div class="feat" id="feat" hidden></div>'''
PANEL_NEW = '''<section class="col rrail">
      <div class="ftabs" id="ftabs" role="group" aria-label="Featured events">
        <button data-ft="enso" aria-pressed="true" data-ex="featured_event">El Niño</button>
        <button data-ft="natl" aria-pressed="false" data-ex="cold_blob">N. Atlantic cold blob</button>
      </div>
      <div class="feat" id="feat" hidden></div>
      <div class="feat natl" id="featNA" hidden></div>'''

LAYER_OLD = ''' {id:"enso", nm:"El Niño · SST anomaly this week", src:"NOAA OISST v2.1 · 7-day mean · tropical Pacific · contours", live:"enso", on:true, ex:"enso_contours"},'''
LAYER_NEW = ''' {id:"enso", nm:"El Niño · SST anomaly this week", src:"NOAA OISST v2.1 − 1991–2020 · 7-day mean · tropical Pacific · contours", live:"enso", on:true, ex:"enso_contours"},
 {id:"natl", nm:"N. Atlantic cold blob · SST anomaly this week", src:"NOAA OISST v2.1 − 1991–2020 · 7-day mean · 25–72°N · contours", live:"natl", on:true, ex:"natl_contours"},
 {id:"hole", nm:"N. Atlantic warming hole · trend since 1900", src:"NOAA ERSSTv5 · 2° · linear trend per cell · derived", on:false, ex:"warming_hole"},'''

GLOBE_OLD = '''  if(st.lay.enso) drawEnso(g,B,cx,cy,s);
'''
GLOBE_NEW = '''  if(st.lay.enso) drawEnso(g,B,cx,cy,s);
  // ---- the second featured event: the North Atlantic, this week and since 1900
  if(st.lay.natl || st.lay.hole) drawNatl(g, natlGlobe(B,cx,cy,s), false);
'''

DISC_OLD = '''  if(st.lay.grat){
    g.strokeStyle="rgba(122,150,175,.16)"; g.lineWidth=1;
    for(const lat of (S?[-80,-70,-60,-50]:[80,70,60,50])){'''
DISC_NEW = '''  // the North Atlantic cold blob: the Arctic disc reaches 45°N, which holds
  // most of the box (40-65°N); what lies south of the cut is on the globe
  if(!S && (st.lay.natl || st.lay.hole)) drawNatl(g, natlDisc(cx,cy,s), compact);

  if(st.lay.grat){
    g.strokeStyle="rgba(122,150,175,.16)"; g.lineWidth=1;
    for(const lat of (S?[-80,-70,-60,-50]:[80,70,60,50])){'''

JS = r'''
/* ---------------- the second featured event: the North Atlantic cold blob ----------------
   Built from LIVE.natl (ingest/natl.py). Two registers, two layers:
     natl  this week's OISST anomaly against 1991-2020, contoured (pale blue)
     hole  ERSSTv5's trend since 1900 per 2° cell, the zero line (lavender)
   No agency issues an alert for the blob, so nothing here is quoted: every
   number is Olympus's own, computed from NOAA's fields, and says so. */
function natlData(){ return (typeof LIVE !== "undefined" && LIVE && LIVE.natl) ? LIVE.natl : null; }
// a projector returns [px, py] or null when the point is not drawn on this view
function natlGlobe(B,cx,cy,s){
  return (lon,lat)=>{ const q=gproj(lon,lat,B); return q[2]>=0 ? [cx+q[0]*s, cy-q[1]*s, q[2]] : null; };
}
function natlDisc(cx,cy,s){
  return (lon,lat)=>{ if(lat<43) return null; const p=proj(lon,lat,false);
    if(p[0]*p[0]+p[1]*p[1]>1.06) return null; return [cx+p[0]*s, cy-p[1]*s, 1]; };
}
function natlPath(g,flat,P){
  let on=false;
  for(let i=0;i<flat.length;i+=2){
    const q=P(flat[i],flat[i+1]);
    if(!q){ on=false; continue; }
    if(!on){ g.moveTo(q[0],q[1]); on=true; } else g.lineTo(q[0],q[1]);
  }
}
function natlBox(N){
  const b=N.box, ring=[];
  for(let lon=b.lon[0];lon<=b.lon[1];lon+=2) ring.push(lon,b.lat[1]);
  for(let lat=b.lat[1];lat>=b.lat[0];lat-=1) ring.push(b.lon[1],lat);
  for(let lon=b.lon[1];lon>=b.lon[0];lon-=2) ring.push(lon,b.lat[0]);
  for(let lat=b.lat[0];lat<=b.lat[1];lat+=1) ring.push(b.lon[0],lat);
  return ring;
}
function drawNatl(g,P,compact){
  const N=natlData(); if(!N) return;
  const labels=[];
  g.save(); g.lineJoin="round"; g.lineCap="butt";
  if(st.lay.hole && N.hole){
    for(const c of N.hole.contours){
      const zero = c.level===0;
      g.strokeStyle = zero ? "rgba(196,164,255,.98)" : "rgba(196,164,255,.7)";
      g.lineWidth = zero ? 2.6 : 1.3; g.setLineDash(zero ? [5,3] : [2,3]);
      g.beginPath(); for(const L of c.lines) natlPath(g,L,P); g.stroke();
    }
    g.setLineDash([]);
    const cq=P(N.hole.core.lon, N.hole.core.lat);
    if(cq){ labels.push({px:cq[0], py:cq[1]+14, t:"NOT WARMED SINCE "+N.hole.y0, col:"rgba(222,208,255,.96)", al:"center"});
            HOT.push({x:cq[0],y:cq[1]+10,r:30,ex:"warming_hole"}); }
  }
  if(st.lay.natl && N.week){
    for(const c of N.week.contours){
      const lv=Math.abs(c.level), dash=lv<0.75;
      g.strokeStyle = "rgba(170,214,248,"+(dash?0.62:(0.55+0.18*lv)).toFixed(2)+")";
      g.lineWidth = dash ? 0.9 : 0.8+0.6*lv; g.setLineDash(dash ? [3,3] : []);
      g.beginPath(); for(const L of c.lines) natlPath(g,L,P); g.stroke();
    }
    g.setLineDash([]);
    g.strokeStyle="rgba(127,227,245,.9)"; g.lineWidth=1.2; g.setLineDash([6,4]);
    g.beginPath(); natlPath(g,natlBox(N),P); g.stroke(); g.setLineDash([]);
    const qb=P(N.box.lon[0]+1, N.box.lat[1]+1.2);
    if(qb && !compact){
      labels.push({px:qb[0], py:qb[1]-4, t:"SUBPOLAR BOX · "+esgn(N.week.box_mean,2)+"°C THIS WEEK", col:"rgba(127,227,245,.98)", al:"left"});
      HOT.push({x:qb[0]+60,y:qb[1]-8,r:30,ex:"natl_week"});
    }
    const cc=N.week.cold_centre, qc=cc && P(cc[0],cc[1]);
    if(qc){
      g.fillStyle="rgba(170,214,248,.95)"; g.beginPath(); g.arc(qc[0],qc[1],2.4,0,7); g.fill();
      if(!compact) labels.push({px:qc[0]+6, py:qc[1]+3, t:"COLD PATCH · < −1°C", col:"rgba(196,228,252,.98)", al:"left"});
      HOT.push({x:qc[0],y:qc[1],r:24,ex:"natl_contours"});
    }
  }
  g.font="600 10px 'Saira Condensed', sans-serif";
  for(const L of labels){
    g.textAlign=L.al||"center";
    g.lineWidth=2.6; g.strokeStyle="rgba(4,8,13,.9)"; g.strokeText(L.t,L.px,L.py);
    g.fillStyle=L.col; g.fillText(L.t,L.px,L.py);
  }
  g.restore();
}

function featTab(k){
  FEAT.tab=k;
  for(const b of document.querySelectorAll("#ftabs button")) b.setAttribute("aria-pressed", String(b.dataset.ft===k));
  const a=$("#feat"), n=$("#featNA");
  if(a) a.style.display = k==="enso" ? "" : "none";
  if(n) n.style.display = k==="natl" ? "" : "none";
  try{ if(k==="enso"){ featChart(); featWeekly(); } else featNAChart(); }catch(e){}
}

function featureNA(){
  const el=$("#featNA"), N=natlData();
  const tabs=$("#ftabs");
  if(!el) return;
  if(!N){ el.hidden=true; if(tabs) tabs.hidden=true; return; }
  const W=N.week, H=N.hole, lm=H.latest;
  const esc = t => String(t).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const ll = (lon,lat) => Math.abs(lat).toFixed(0)+"°"+(lat>=0?"N":"S")+" "+Math.abs(lon).toFixed(0)+"°"+(lon<0?"W":"E");
  const mo = ym => MSHORT[+ym.slice(5,7)-1]+" "+ym.slice(0,4);
  const area = W.cold_km2>=1e6 ? (W.cold_km2/1e6).toFixed(2)+" million km²" : Math.round(W.cold_km2/1e3).toLocaleString("en")+" thousand km²";
  el.innerHTML =
    '<div class="fk" data-ex="cold_blob">Featured event<span class="tag" data-ex="blob_numbers">Derived · NOAA fields</span></div>'+
    '<h3 data-ex="cold_blob">North Atlantic cold blob</h3>'+
    '<p class="syn" data-ex="cold_blob">The one stretch of open ocean that has barely warmed in a century: the subpolar North Atlantic, south of Greenland and Iceland. '+
      'No agency issues an alert for it. Every number on this card is computed here from NOAA’s fields, and says which.</p>'+
    '<div class="nums">'+
      '<div data-ex="natl_week"><div class="lab">Box · this week</div>'+
        '<div class="v">'+esgn(W.box_mean,2)+'<small>°C</small></div>'+
        '<div class="sub">vs 1991–2020 · wk '+fmtDay(W.week).replace(/ \d{4}$/,"")+'<br>'+
        (W.cold_centre ? area+' below −1 °C, near '+ll(W.cold_centre[0],W.cold_centre[1]) : 'nothing below −1 °C')+'</div></div>'+
      '<div data-ex="warming_hole"><div class="lab">Since '+H.y0+' · box − ocean</div>'+
        '<div class="v">'+esgn(H.trend_rel,2)+'<small>°C/100 y</small></div>'+
        '<div class="sub">box '+esgn(H.trend_box,2)+', ocean '+esgn(H.trend_global,2)+' per century<br>core '+ll(H.core.lon,H.core.lat)+': '+esgn(H.core.trend,2)+'</div></div>'+
    '</div>'+
    '<div class="chart" data-ex="hole_chart"><canvas id="featNAChart"></canvas>'+
      '<div class="cap"><span>'+H.y0+'</span><span>box − global ocean, yearly</span><span>'+H.y1+'</span></div></div>'+
    '<div class="out" data-ex="blob_month">'+mo(lm.month)+', ERSSTv5: the box '+esgn(lm.box,2)+' °C, the global ocean (60°S–60°N) '+esgn(lm.global,2)+' °C — '+
      (lm.rel<0 ? Math.abs(lm.rel).toFixed(2)+' °C behind.' : esgn(lm.rel,2)+' °C ahead.')+'</div>'+
    '<div class="out" data-ex="blob_amoc">Why it matters: the blob sits where the Atlantic overturning (AMOC) delivers its heat north. '+
      'A 2026 study attributes its long cooling to less heat arriving by ocean currents; another finds the link to the AMOC changes over time. '+
      'Sea-surface temperature alone does not measure the AMOC.</div>'+
    '<div class="acts">'+
      '<button id="naGo" data-ex="natl_contours">Centre on the blob</button>'+
      '<button id="naHole" data-ex="warming_hole">'+(st.lay.hole?'Hide':'Show')+' the trend since '+H.y0+'</button>'+
      '<button id="naPole" data-ex="natl_contours">See it from the pole</button>'+
    '</div>'+
    '<div class="lnk">'+N.links.map(([n,u])=>'<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(n)+'</a>').join('')+'</div>'+
    '<div class="pv"><span class="prov" data-ex="blob_numbers"><b>OISST '+W.days[0].slice(6,8)+'–'+W.days[W.days.length-1].slice(6,8)+' '+MSHORT[+W.days[0].slice(4,6)-1]+
      ' · ERSSTv5 to '+mo(lm.month)+' · box 40–65°N 60–20°W</b><span class="tag arch">DERIVED</span></span></div>';
  el.hidden=false;
  if(tabs) tabs.hidden=false;
  $("#naGo").addEventListener("click",()=>{ if(st.mode!=="GLOBE") setMode("GLOBE"); if(!st.lay.natl){ st.lay.natl=true; layers(); } featFly(50,-38); });
  $("#naHole").addEventListener("click",()=>{
    st.lay.hole=!st.lay.hole; layers(); featureNA(); featTab("natl");
    if(st.lay.hole){ if(st.mode!=="GLOBE") setMode("GLOBE"); featFly(52,-35); }
  });
  $("#naPole").addEventListener("click",()=>{ if(!st.lay.natl){ st.lay.natl=true; layers(); } setMode("N"); });
}

/* The long signal, as a series: each year's box anomaly minus the global
   ocean's, both against 1991-2020. Below the line the box is behind. */
function featNAChart(){
  const N=natlData(), cv=$("#featNAChart"); if(!N||!cv||!cv.clientWidth) return;
  const v=N.hole.rel, n=v.length, dpr=Math.min(2,window.devicePixelRatio||1);
  const w=cv.clientWidth||300, h=cv.clientHeight||84;
  cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr);
  const g=cv.getContext("2d"); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const lo=Math.min(-1.2,...v), hi=Math.max(1.2,...v), pt=6, pb=4;
  const X=i=>2+i/(n-1)*(w-4), Y=t=>pt+(hi-t)/(hi-lo)*(h-pt-pb), y0=Y(0), bw=Math.max(1,(w-4)/n-0.6);
  for(let i=0;i<n;i++){
    g.fillStyle = v[i]<0 ? "rgba(120,180,236,.75)" : "rgba(236,132,72,.55)";
    const y=Y(v[i]); g.fillRect(X(i)-bw/2, Math.min(y,y0), bw, Math.abs(y-y0)||0.5);
  }
  g.strokeStyle="rgba(147,167,186,.45)"; g.lineWidth=1; g.beginPath(); g.moveTo(0,y0); g.lineTo(w,y0); g.stroke();
  // the linear trend of the same series, drawn from the number on the card
  const xs=[...Array(n).keys()], mx=(n-1)/2, my=v.reduce((a,b)=>a+b,0)/n;
  const b=N.hole.trend_rel/100, a=my-b*mx;
  const lab = document.documentElement.dataset.skin==="lab";
  g.setLineDash([5,3]); g.lineWidth=1.8; g.strokeStyle = lab ? "rgba(98,64,170,.9)" : "rgba(206,186,255,.95)"; g.beginPath(); g.moveTo(X(0),Y(a)); g.lineTo(X(n-1),Y(a+b*(n-1))); g.stroke(); g.setLineDash([]);
  g.font="9px 'IBM Plex Mono', monospace"; g.textBaseline="top"; g.fillStyle = lab ? "rgba(84,52,150,.95)" : "rgba(222,208,255,.95)"; g.textAlign="right";
  g.fillText("trend "+esgn(N.hole.trend_rel,2)+" °C/century", w-3, h-12);
  void xs;
}

/* Three years of the weekly relative Niño-3.4, the series the card's first
   number is the last point of. */
function featWeekly(){
  const E=ensoData(), cv=$("#featWk"); if(!E||!cv||!cv.clientWidth) return;
  const v=E.weekly.series34, n=v.length, dpr=Math.min(2,window.devicePixelRatio||1);
  const w=cv.clientWidth||300, h=cv.clientHeight||62;
  cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr);
  const g=cv.getContext("2d"); g.setTransform(dpr,0,0,dpr,0,0); g.clearRect(0,0,w,h);
  const lo=Math.min(-1.6,...v), hi=Math.max(2.8,...v), pt=5, pb=3;
  const X=i=>2+i/(n-1)*(w-4), Y=t=>pt+(hi-t)/(hi-lo)*(h-pt-pb), y0=Y(0);
  g.fillStyle="rgba(95,114,134,.10)"; g.fillRect(0,Y(0.5),w,Y(-0.5)-Y(0.5));
  g.strokeStyle="rgba(147,167,186,.45)"; g.lineWidth=1; g.beginPath(); g.moveTo(0,y0); g.lineTo(w,y0); g.stroke();
  g.lineWidth=1.4; g.strokeStyle="rgba(242,198,164,.95)"; g.beginPath();
  for(let i=0;i<n;i++){ const x=X(i), y=Y(v[i]); if(i) g.lineTo(x,y); else g.moveTo(x,y); } g.stroke();
  g.fillStyle="#F2C6A4"; g.beginPath(); g.arc(X(n-1),Y(v[n-1]),2.4,0,7); g.fill();
  g.font="9px 'IBM Plex Mono', monospace"; g.textBaseline="bottom"; g.textAlign="right"; g.fillStyle="rgba(221,232,241,.85)";
  g.fillText(esgn(v[n-1],1), X(n-1)-4, Y(v[n-1])-2);
}
'''

ENSO_CARD_OLD = '''    (S.outlook && S.outlook.length ? '<div class="out" data-ex="el_nino">'+S.outlook.map(o=>'“'+esc(o)+'”').join(' ')+'</div>' : '')+'''
ENSO_CARD_NEW = '''    '<div class="chart chart2" data-ex="nino_relative"><canvas id="featWk"></canvas>'+
      '<div class="cap"><span>'+fmtDay(W.series_t0).replace(/^\\d+ /,"")+'</span><span>weekly Niño-3.4, relative</span><span>'+fmtDay(W.week).replace(/^\\d+ /,"")+'</span></div></div>'+
    (S.outlook && S.outlook.length ? '<div class="out" data-ex="el_nino">'+S.outlook.map(o=>'“'+esc(o)+'”').join(' ')+'</div>' : '')+'''

ENSO_CHART_OLD = '''  featChart();
}

/* The official index since 1950.'''
ENSO_CHART_NEW = '''  featChart(); featWeekly();
}

/* The official index since 1950.'''

EXPL_OLD = '''enso_heat:{k:"mech",t:"Why El Niño years are hot years",'''
EXPL_NEW = r'''cold_blob:{k:"mech",t:"The North Atlantic cold blob",
 b:"South of Greenland and Iceland is the one stretch of open ocean that has hardly warmed since 1900 while almost everywhere else has. It is also called the <b>warming hole</b>. It sits where the Atlantic overturning circulation, the AMOC, gives up the heat it carries north from the tropics; that heat is a large part of why north-west Europe is mild for its latitude. A sea that stops warming there can mean less heat is arriving. That is why the blob is watched, and why it is easy to over-read: wind, cloud and the heat the sea loses to the air in winter also set its temperature from year to year.",
 p:"Box used here: 40–65°N, 60–20°W, Olympus’s own, chosen to cover the open subpolar gyre. Not an index anyone publishes. See also RAPID at 26.5°N, the deck’s measured AMOC."},
natl_week:{k:"num",t:"The box, this week",
 b:"The mean sea-surface temperature anomaly over the whole box for the same seven days as the El Niño index, against 1991–2020, from satellites, ships and buoys. The second line is the area inside the box that is more than 1 °C colder than normal for these days, and where its centre is. When the box as a whole is close to normal and the cold is one patch, the card says so, rather than calling the basin cold.",
 p:"NOAA OISST v2.1 daily SST, 0.25°, 7-day mean, minus NOAA PSL’s 1991–2020 daily climatology of the same product. Cosine-weighted; cells with more than 15 % sea ice left out. Area from 0.25° cells. Computed by ingest/natl.py."},
natl_contours:{k:"obj",t:"The pale-blue lines",
 b:"This week’s sea-surface temperature against its 1991–2020 average for the same days, drawn across the North Atlantic from 25°N to 72°N: dashed at −0.5 °C, solid at −1 °C, heavier at −2 °C. Only the cold side is drawn, because the cold is the subject; the warm water elsewhere is left unmarked rather than coloured, so the map keeps one colour scale. The dashed cyan rectangle is the box the card’s numbers are taken over. A one-week picture: next week the patch will have moved.",
 p:"NOAA OISST v2.1 minus PSL 1991–2020 daily climatology, 7-day mean, 1° block means, 3 × 3 smoothing; lines shorter than six cells dropped. On the globe and on the Arctic disc, which stops at 45°N."},
warming_hole:{k:"obj",t:"The lavender line: not warmed since 1900",
 b:"Where the line runs, the linear trend of the sea surface since 1900 is zero: 125 years of global warming have not raised the temperature there at all. The thinner line inside it is −0.2 °C per century, the sea that has cooled. Everything outside it has warmed, most of the ocean by around 0.8 °C a century. This is the long signal people mean by the cold blob. It is a trend computed from a reconstruction, not a measurement of this week: the early decades rest on sparse ship observations.",
 p:"NOAA ERSSTv5, 2° monthly, annual means 1900 to the last complete year, least-squares trend per cell, in °C per century. Core: the coldest trend in the open ocean of the box, 45–60°N. North of 60°N the box reaches the East Greenland shelf, where ice-edge cells give trends not worth quoting."},
hole_chart:{k:"num",t:"Falling behind the rest of the ocean",
 b:"Each bar is one year: the box’s temperature anomaly minus the global ocean’s, both against 1991–2020. Below the line the box was cooler, relative to its own normal, than the ocean as a whole. The bars swing for decades at a time, the box was ahead in the 1930s and 2000s, and the dashed line is the linear trend through all of them: the box falling behind at the rate printed on the card.",
 p:"NOAA ERSSTv5. Box 40–65°N, 60–20°W; global ocean 60°S–60°N, cosine-weighted. Annual means of monthly anomalies. Computed by ingest/natl.py."},
blob_month:{k:"num",t:"The latest month",
 b:"The newest month of NOAA’s long reconstruction, for the box and for the global ocean, both against 1991–2020. A warm month in the box can still be behind: the ocean around it has warmed more.",
 p:"NOAA ERSSTv5, monthly, 2°. Published about two weeks after the month ends."},
blob_amoc:{k:"mech",t:"The blob and the AMOC",
 b:"The AMOC carries warm surface water north and returns it cold and deep. If it weakens, less heat reaches the subpolar North Atlantic and that sea should warm less than the rest, which is what the long record shows. Rahmstorf and colleagues (2026) found the region’s loss of heat content since the 1990s is in the top kilometre and comes from less heat arriving by ocean transport, not from more heat lost to the air. Fan and Li (2026) found in climate models that how strongly the blob tracks the AMOC changes as the AMOC weakens, and warn that a cooler sea does not by itself show the AMOC is collapsing. RAPID’s direct measurement at 26.5°N began only in 2004.",
 p:"Rahmstorf et al. (2026), Geophysical Research Letters, doi:10.1029/2025GL118383. Fan & Li (2026), Nature Communications, doi:10.1038/s41467-026-76149-4. Caesar et al. (2018), Nature 556, 191–196."},
blob_numbers:{k:"ins",t:"Where these numbers come from",
 b:"El Niño has an agency that declares it and a number it is measured by. The cold blob has neither: there is no alert, no official index and no agreed box. So nothing on this card is quoted. Each number is computed at build time from two NOAA products, this week’s from OISST and the long record from ERSSTv5, over a box Olympus chose and states. The method for each is on its own explainer and in the Deck log.",
 p:"ingest/natl.py, run with the living layer. Rebuilt daily on the public site."},
enso_heat:{k:"mech",t:"Why El Niño years are hot years",'''

# El Niño explainers: the field's base was mislabelled; the record list is current
CONT_P_OLD = ''' p:"NOAA OISST v2.1 daily anomaly, 0.25°, 7-day mean centred on CPC's latest weekly index, 1° block mean, 3×3 smoothing; 20°S–20°N, 120°E–70°W. Traditional anomaly, not relative."},'''
CONT_P_NEW = ''' p:"NOAA OISST v2.1 daily SST, 0.25°, minus NOAA PSL’s 1991–2020 daily climatology of the same product; 7-day mean centred on CPC’s latest weekly index, 1° block mean, 3×3 smoothing; 20°S–20°N, 120°E–70°W. Traditional anomaly, not relative. Until 27 Nov 2026 this used the files’ own anomaly field, which is against 1971–2000, and read up to 0.26 °C warm."},'''

TAB_BOOT_OLD = '''feeds(); layers(); stations(); events(); modeUI(); feature(); exIndex();'''
TAB_BOOT_NEW = '''feeds(); layers(); stations(); events(); modeUI(); feature(); featureNA(); exIndex();
for(const b of document.querySelectorAll("#ftabs button")) b.addEventListener("click",()=>featTab(b.dataset.ft));
featTab("enso");
try{ new ResizeObserver(()=>{ try{ featNAChart(); featWeekly(); }catch(e){} }).observe($("#featNA")); }catch(e){}'''

CHIP_OLD = '''  F.push(["RAPID 26.5°N","2004–2024","arch","rapid"]);'''
CHIP_NEW = '''  if(A.natl)   F.push(["N. Atlantic weekly", liveAge(A.natl.time), liveFresh(A.natl.time, A.natl.cadence_h||168), "natl_week"]);
  F.push(["RAPID 26.5°N","2004–2024","arch","rapid"]);'''

FEAT_STATE_OLD = '''const FEAT = {hold:true, fly:null};'''
FEAT_STATE_NEW = '''const FEAT = {hold:true, fly:null, tab:"enso"};'''

# ---------------------------------------------------------------- the Deck log
LOG_ROWS_OLD = '''function lgFrameHTML(){
  const t=lgNow(), rows=[].concat(lgIceRows("sh",t), lgIceRows("nh",t), lgRapidRows(t), lgEnsoRows(t));'''
LOG_ROWS_NEW = '''function lgNatlRows(t){
  const N=natlData(), out=[{grp:"Subpolar North Atlantic 40–65°N 60–20°W · Olympus, from NOAA OISST and ERSSTv5", ex:"cold_blob"}];
  if(!N){ out.push({q:"Box minus global ocean", v:"", u:"°C", s:"NOT CARRIED", src:"", note:""}); return out; }
  const H=N.hole, y=Math.floor(t/12), i=y-H.y0, have=i>=0 && i<H.rel.length;
  const ym=lgYM(t), lm=H.latest.month.replace("-","");
  out.push({q:"Box anomaly, year", sub:String(y)+", annual mean, vs 1991–2020", v:have?lgS(H.box[i],2):"", u:"°C", s:have?"DERIVED":"NO OBS", ex:"hole_chart",
    src:"NOAA ERSSTv5 · <code>sst.mnmean.nc</code>", note:have?"":"the series carried is "+H.y0+"–"+H.y1});
  out.push({q:"Global ocean anomaly, year", sub:"60°S–60°N", v:have?lgS(H.global[i],2):"", u:"°C", s:have?"DERIVED":"NO OBS", ex:"hole_chart",
    src:"NOAA ERSSTv5", note:""});
  out.push({q:"Box minus global ocean, year", sub:"", v:have?lgS(H.rel[i],2):"", u:"°C", s:have?"DERIVED":"NO OBS", ex:"hole_chart",
    src:"NOAA ERSSTv5", note:""});
  out.push({q:"Box minus global ocean, month", sub:lgMonYr(t), v:ym===lm?lgS(H.latest.rel,2):"", u:"°C", s:ym===lm?"DERIVED":"NOT CARRIED", ex:"blob_month",
    src:"NOAA ERSSTv5", note:ym===lm?"box "+lgS(H.latest.box,2)+", ocean "+lgS(H.latest.global,2):"the page carries the newest month only, "+H.latest.month});
  return out;
}

function lgFrameHTML(){
  const t=lgNow(), rows=[].concat(lgIceRows("sh",t), lgIceRows("nh",t), lgRapidRows(t), lgEnsoRows(t), lgNatlRows(t));'''

LOG_FIELD_OLD = '''  case "deep": {
    const a=amocAt(lgYM(t));'''
LOG_FIELD_NEW = '''  case "natl": {
    const N=natlData(); if(!N) return {s:"NOT CARRIED", w:""};
    const W=N.week, iso=s=>s.slice(0,4)+"-"+s.slice(4,6)+"-"+s.slice(6,8);
    return {s:"AS OF", w:"OISST minus 1991–2020, 7-day mean "+fmtDay(iso(W.days[0]))+" – "+fmtDay(iso(W.days[W.days.length-1]))+", contoured at "+W.levels.map(v=>lgS(v,1)).join(", ")+" °C; box mean "+lgS(W.box_mean,2)+" °C."+same(iso(W.days[W.days.length-1])+"T12:00:00Z")};
  }
  case "hole": {
    const N=natlData(); if(!N) return {s:"NOT CARRIED", w:""};
    return {s:"DERIVED", w:"ERSSTv5 linear trend "+N.hole.y0+"–"+N.hole.y1+" per 2° cell, contoured at 0 and −0.2 °C per century. The same line for every month."};
  }
  case "deep": {
    const a=amocAt(lgYM(t));'''

LOG_SERIES_OLD = '''  if(id==="kp"){
    const K=LIVE.kp; if(!K) return null;'''
LOG_SERIES_NEW = '''  if(id==="natl"){
    const N=natlData(); if(!N) return null; const H=N.hole;
    const cols=[{h:"Year",k:"year",kind:"txt"},{h:"Box",sub:"40–65°N 60–20°W, °C",k:"box_c",kind:"sgn",dp:2},
      {h:"Global ocean",sub:"60°S–60°N, °C",k:"global_c",kind:"sgn",dp:2},{h:"Box − ocean",sub:"°C",k:"box_minus_global_c",kind:"sgn",dp:2},{h:"Status",k:"status",kind:"tag"}];
    const rows=H.rel.map((v,i)=>({year:String(H.y0+i), box_c:H.box[i], global_c:H.global[i], box_minus_global_c:v, status:"DERIVED"}));
    return {nm:"North Atlantic box, yearly", file:"olympus_north_atlantic_box_yearly.csv", cols, rows, cur:null,
      head:[["What","Annual-mean SST anomaly, against 1991–2020, over the subpolar North Atlantic box and over the global ocean, and their difference, "+H.y0+"–"+H.y1+". The series the cold-blob chart draws."],
            ["Trend","Box "+lgS(H.trend_box,2)+", ocean "+lgS(H.trend_global,2)+", difference "+lgS(H.trend_rel,2)+" °C per century, least squares over the years listed."],
            ["Source","NOAA ERSSTv5 monthly, 2°, cosine-weighted area means, computed by <code>ingest/natl.py</code> with the living layer ("+lgEsc(String(LIVE.meta.built).slice(0,10))+")."]],
      comment:["Olympus, from NOAA ERSSTv5 (sst.mnmean.nc, NOAA PSL). Annual means of monthly SST anomalies vs 1991-2020.",
               "Box 40-65N 60-20W (Olympus's stated box, not a published index); global ocean 60S-60N; cosine-weighted.",
               "Trend "+H.y0+"-"+H.y1+": box "+H.trend_box+", global "+H.trend_global+", box minus global "+H.trend_rel+" C per century. Living layer built "+LIVE.meta.built+"."]};
  }
  if(id==="kp"){
    const K=LIVE.kp; if(!K) return null;'''

LOG_SERLIST_OLD = '''                ["roni","RONI · seasons"],["nino","Niño-3.4 · weekly"],["nsidc","NSIDC reference points"],["kp","Kp · 6 h"]];'''
LOG_SERLIST_NEW = '''                ["roni","RONI · seasons"],["nino","Niño-3.4 · weekly"],["natl","N. Atlantic box · yearly"],["nsidc","NSIDC reference points"],["kp","Kp · 6 h"]];'''

LOG_CARD_OLD = '''  const liveRows=[];
  if(A.aurora) liveRows.push(["Aurora",'''
LOG_CARD_NEW = '''  const NA=natlData();
  if(NA) cards.push({t:"North Atlantic cold blob: this week and since "+NA.hole.y0, tag:"DERIVED", lay:"featured event · cold-blob contours · warming hole", ex:"blob_numbers", rows:[
    ["This week", lgEsc(NA.week.source)+", days "+NA.week.days.map(d=>d.slice(6,8)).join(" ")+" "+MON[+NA.week.days[0].slice(4,6)-1]+", 1° block mean, 3 × 3 smoothing, contoured at "+NA.week.levels.map(v=>lgS(v,1)).join(" / ")+" °C, "+NA.week.window[2]+"° to "+NA.week.window[3]+"°N · "+lgA(NA.week.url,"OISST")+" · "+lgA(NA.week.clim_url,"PSL climatology")],
    ["Box", "40–65°N, 60–20°W, chosen by Olympus to cover the open subpolar gyre; not a published index. This week "+lgS(NA.week.box_mean,2)+" °C; "+Math.round(NA.week.cold_km2/1e3)+" thousand km² of "+(NA.week.box_km2/1e6).toFixed(2)+" million below −1 °C."],
    ["Long record", lgEsc(NA.hole.source)+" · "+lgA(NA.hole.url,"ERSSTv5")+". Annual means "+NA.hole.y0+"–"+NA.hole.y1+"; global ocean 60°S–60°N; newest month "+lgEsc(NA.hole.latest.month)+"."],
    ["Trend, step by step", "<ol><li>annual mean of each 2° cell, "+NA.hole.y0+"–"+NA.hole.y1+", cells with any missing year dropped</li><li>least-squares slope × 100 = °C per century</li><li>contoured at 0 and −0.2 over 25–72°N, 80°W–10°E</li><li>core: coldest slope at 45–60°N inside the box, "+lgS(NA.hole.core.trend,2)+" at "+NA.hole.core.lat+"°N "+Math.abs(NA.hole.core.lon)+"°W</li></ol>"],
    ["Uncertainty", "<b>Not carried.</b> ERSSTv5 publishes an ensemble for its uncertainty; the early decades rest on sparse ship observations."],
    ["Refresh", "Rebuilt with the living layer, "+lgEsc(String(LIVE.meta.built).replace("T"," ").slice(0,16))+" UTC."]]});
  const liveRows=[];
  if(A.aurora) liveRows.push(["Aurora",'''

DECK_EDITS = [
    ("feature state carries the tab", FEAT_STATE_OLD, FEAT_STATE_NEW, 1),
    ("the tabs and the blob's card", PANEL_OLD, PANEL_NEW, 1),
    ("their styles", '.dispatch{padding:13px 16px 15px;', CSS.strip() + '\n.dispatch{padding:13px 16px 15px;', 1),
    ("two layers, and the El Niño layer's base stated", LAYER_OLD, LAYER_NEW, 1),
    ("drawn on the globe", GLOBE_OLD, GLOBE_NEW, 1),
    ("drawn on the Arctic disc", DISC_OLD, DISC_NEW, 1),
    ("El Niño card: the weekly series", ENSO_CARD_OLD, ENSO_CARD_NEW, 1),
    ("El Niño card: drawn with the card", ENSO_CHART_OLD, ENSO_CHART_NEW, 1),
    ("the blob's code", 'const CAM_IDLE_MS=14000;', JS.strip() + '\nconst CAM_IDLE_MS=14000;', 1),
    ("the blob's explainers", EXPL_OLD, EXPL_NEW.strip(), 1),
    ("El Niño contours: the base, corrected", CONT_P_OLD, CONT_P_NEW, 1),
    ("built at boot", TAB_BOOT_OLD, TAB_BOOT_NEW, 1),
    ("a header chip", CHIP_OLD, CHIP_NEW, 1),
]
LOG_EDITS = [
    ("log: this month", LOG_ROWS_OLD, LOG_ROWS_NEW, 1),
    ("log: what each layer shows", LOG_FIELD_OLD, LOG_FIELD_NEW, 1),
    ("log: the series", LOG_SERIES_OLD, LOG_SERIES_NEW, 1),
    ("log: the series list", LOG_SERLIST_OLD, LOG_SERLIST_NEW, 1),
    ("log: the sources card", LOG_CARD_OLD, LOG_CARD_NEW, 1),
]

GUARD_ABSENT = ["NOAA OISST v2.1 daily anomaly, 0.25°"]
GUARD_PRESENT = ['function drawNatl(', 'id="featNA"', 'cold_blob:{k:"mech"', '{id:"natl"', '{id:"hole"', 'function lgNatlRows(']


def apply(text, edits, label):
    for name, old, new, want in edits:
        n = text.count(old)
        if n != want:
            raise SystemExit(f"ABORT — {label} '{name}': anchor matched {n} times, need {want}")
        text = text.replace(old, new, want)
        print(f"  ok  {label}: {name}")
    return text


def main():
    dry = "--dry" in sys.argv
    dpath = os.path.join(ROOT, "dist", "deck.html")
    lpath = os.path.join(ROOT, "build", "decklog", "decklog.js")
    src = open(dpath, encoding="utf-8", newline="").read()
    lsrc = open(lpath, encoding="utf-8", newline="").read()
    out = apply(src, DECK_EDITS + LOG_EDITS, "deck")
    lout = apply(lsrc, LOG_EDITS, "decklog.js")
    bad = [g for g in GUARD_ABSENT if g in out] + [g for g in GUARD_PRESENT if g not in out]
    if bad:
        raise SystemExit(f"ABORT — guard: {bad}")
    print(f"      {len(src)/1e6:.3f} MB -> {len(out)/1e6:.3f} MB")
    if dry:
        print("dry run — nothing written")
        return
    open(dpath, "w", encoding="utf-8", newline="").write(out)
    open(lpath, "w", encoding="utf-8", newline="").write(lout)
    print("written dist/deck.html, build/decklog/decklog.js")


if __name__ == "__main__":
    main()
