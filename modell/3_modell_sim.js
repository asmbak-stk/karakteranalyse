// ---- Simuleringsmodell: tilfeldigheter i vitnemålet (studiespesialisering, realfag) ----
const SUBJ = [
  // off = landssnitt skriftlig eksamen minus standpunkt (Udir 2023–26); muntlig ≈ 0
  {id:'eng', n:'Engelsk', y:1, g:'spraak', f:['s','m'], off:-0.23},
  {id:'1t',  n:'Matematikk 1T', y:1, g:'real', f:['s','m'], off:-0.57},
  {id:'nat', n:'Naturfag', y:1, g:'real', f:['m'], off:0},
  {id:'sam', n:'Samfunnskunnskap', y:1, g:'samf', f:['m'], off:0},
  {id:'geo', n:'Geografi', y:1, g:'samf', f:['m'], off:0},
  {id:'spa', n:'Spansk II', y:2, g:'spraak', f:['s','m'], off:-0.55},
  {id:'r1',  n:'Matematikk R1', y:2, g:'real', f:['s','m'], off:-0.6},
  {id:'fy1', n:'Fysikk 1', y:2, g:'real', f:['m'], off:0},
  {id:'ke1', n:'Kjemi 1', y:2, g:'real', f:['m'], off:0},
  {id:'nhs', n:'Norsk hovedmål', y:3, g:'norsk', f:['s'], off:-0.44},
  {id:'nsm', n:'Norsk sidemål', y:3, g:'norsk', f:['s'], off:-0.39},
  {id:'nmu', n:'Norsk muntlig', y:3, g:'norsk', f:['m'], off:0},
  {id:'his', n:'Historie', y:3, g:'samf', f:['m'], off:0},
  {id:'rle', n:'Religion og etikk', y:3, g:'samf', f:['m'], off:0},
  {id:'kro', n:'Kroppsøving', y:3, g:'kro', f:[], off:0},
  {id:'r2',  n:'Matematikk R2', y:3, g:'real', f:['s','m'], off:-0.75},
  {id:'ke2', n:'Kjemi 2', y:3, g:'real', f:['s','m'], off:-0.72},
  {id:'fy2', n:'Fysikk 2', y:3, g:'real', f:['s','m'], off:-0.65},
];
const BY = Object.fromEntries(SUBJ.map(s => [s.id, s]));
// Fast, elevspesifikk variasjon mellom fag (samme i alle simuleringer), så ikke alle fag ligger på samme avrundingsgrense
const JIT = [0.18,-0.12,0.05,-0.2,0.1,-0.05,0.22,-0.15,0.0,0.12,-0.08,0.15,-0.22,0.07,0.03,-0.1,0.2,-0.17];
SUBJ.forEach((s, i) => s.j = JIT[i]);
const POOL = {
  vg1: ['eng','1t','nat','sam','geo'],
  vg2: ['spa','r1','fy1','ke1'],
  vg3w: ['nsm','r2','ke2','fy2'],
  vg3m: ['nmu','his','rle','r2','ke2','fy2'],
};
// Sensorstøy (SD på endelig karakter). Kalibrert mot Björnsson & Skar (2021): eksakt enighet norsk 42,7 %, engelsk 42,8 %,
// sosialkunnskap 39,6 %, R1 ~77 %, Kjemi 2 ~72 % → SD per sensor, delt på √2 etter fellessensur. Muntlig: anslag.
const SENSOR = {norsk:0.42, spraak:0.42, samf:0.46, real:0.17, m:0.55};
const PROFILES = {
  jevn:   {norsk:0, spraak:0, samf:0, real:0, kro:0},
  real:   {norsk:-0.3, spraak:-0.3, samf:0, real:0.25, kro:0},
  spraak: {norsk:0.25, spraak:0.25, samf:0.1, real:-0.3, kro:0},
};
const CUTOFFS = [ // NTNU medisin Trondheim, førstegangsvitnemål
  {y:2020, p:62.0},{y:2021, p:62.0},{y:2022, p:62.5},{y:2023, p:61.9},{y:2024, p:61.6},{y:2025, p:61.0}];
const FROZEN = {vg1:null, vg2:['r1','s'], vg3:[['nhs','s'],['r2','s'],['ke2','s'],['his','m']]};

function rngFrom(seed){ // mulberry32
  let a = seed >>> 0;
  const u = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const g = () => { let x = 0, y = 0; while (x === 0) x = u(); y = u();
    return Math.sqrt(-2 * Math.log(x)) * Math.cos(2 * Math.PI * y); };
  return {u, g};
}
const clampRound = x => Math.min(6, Math.max(1, Math.round(x)));

// P: {level, profile, tillegg, on:{trekk,sensor,oppgave,dag,laerer,skole,grense}, sd:{laerer,skole,dag,oppgave,sensorScale}}
// mode: 'random' | 'worst' | 'best'
function runOne(P, seed, mode, detail){
  const R = rngFrom(seed);
  const prof = PROFILES[P.profile];
  const z = mode === 'worst' ? () => -2 : mode === 'best' ? () => 2 : R.g;
  const on = P.on, sd = P.sd;
  const skole = (P.fixedSkole !== undefined) ? P.fixedSkole : (on.skole ? z() * sd.skole : 0);
  const grades = []; const stand = [];
  for (const s of SUBJ){
    const t = on.laerer ? z() * sd.laerer : 0;
    const raw = P.level + prof[s.g] + s.j + skole + t;
    const gr = clampRound(raw);
    grades.push(gr); stand.push({n:s.n, g:gr, fair:clampRound(P.level + prof[s.g] + s.j)});
  }
  const examGrade = (id, form) => {
    const s = BY[id];
    const off = form === 's' ? s.off : 0;
    const sens = on.sensor ? z() * SENSOR[form === 's' ? s.g : 'm'] * sd.sensorScale : 0;
    const opp = (on.oppgave && form === 's') ? z() * sd.oppgave : 0;
    const skoleMu = form === 'm' ? 0.6 * skole : 0; // muntlig eksamen følger skolens praksis (Udir-data)
    const dag = on.dag ? z() * sd.dag : 0;
    return clampRound(P.level + prof[s.g] + s.j + off + sens + opp + dag + skoleMu);
  };
  const expected = (id, form) => P.level + prof[BY[id].g] + BY[id].j + (form === 's' ? BY[id].off : 0);
  const pickForm = id => { const f = BY[id].f; return f.length === 1 ? f[0] : (R.u() < 0.5 ? 's' : 'm'); };
  const exams = [];
  const opts = ids => ids.flatMap(id => BY[id].f.map(f => [id, f]));
  const extreme = (list, worst) => list.reduce((a, b) => (worst ? expected(...b) < expected(...a) : expected(...b) > expected(...a)) ? b : a);

  if (!on.trekk || mode === 'random'){
    let vg1 = null, vg2, vg3;
    if (!on.trekk){ vg1 = FROZEN.vg1; vg2 = FROZEN.vg2; vg3 = FROZEN.vg3; }
    else {
      if (R.u() < 0.2){ const id = POOL.vg1[Math.floor(R.u()*POOL.vg1.length)]; vg1 = [id, pickForm(id)]; }
      const id2 = POOL.vg2[Math.floor(R.u()*POOL.vg2.length)]; vg2 = [id2, pickForm(id2)];
      vg3 = [['nhs','s']]; const used = new Set(['nhs']);
      for (let k = 0; k < 2; k++){ const wp = POOL.vg3w.filter(x => !used.has(x)); const w = wp[Math.floor(R.u()*wp.length)]; vg3.push([w,'s']); used.add(w); }
      const mp = POOL.vg3m.filter(x => !used.has(x)); const m = mp[Math.floor(R.u()*mp.length)]; vg3.push([m,'m']);
    }
    for (const e of [vg1, vg2, ...vg3]) if (e) exams.push({id:e[0], f:e[1], y:BY[e[0]].y, g:examGrade(e[0], e[1])});
  } else {
    const worst = mode === 'worst';
    const v2 = extreme(opts(POOL.vg2), worst);
    exams.push({id:v2[0], f:v2[1], y:2, g:examGrade(v2[0], v2[1])});
    exams.push({id:'nhs', f:'s', y:3, g:examGrade('nhs','s')});
    const used = new Set(['nhs']);
    for (let k = 0; k < 2; k++){ const w = extreme(POOL.vg3w.filter(x => !used.has(x)).map(x => [x,'s']), worst); used.add(w[0]); exams.push({id:w[0], f:'s', y:3, g:examGrade(w[0],'s')}); }
    const m = extreme(POOL.vg3m.filter(x => !used.has(x)).map(x => [x,'m']), worst); used.add(m[0]);
    exams.push({id:m[0], f:'m', y:3, g:examGrade(m[0],'m')});
    // Vg1: uflaks = trukket ut i verste; flaks = trukket ut bare hvis det løfter snittet
    const v1 = extreme(opts(POOL.vg1), worst); const g1 = examGrade(v1[0], v1[1]);
    const cur = [...grades, ...exams.map(e => e.g)]; const mean = cur.reduce((a,b)=>a+b,0)/cur.length;
    if (worst || g1 > mean) exams.unshift({id:v1[0], f:v1[1], y:1, g:g1});
  }
  const all = [...grades, ...exams.map(e => e.g)];
  const snitt = Math.round(all.reduce((a,b)=>a+b,0) / all.length * 100) / 100;
  const poeng = Math.round((snitt * 10 + P.tillegg) * 10) / 10;
  const out = {poeng, snitt, n:all.length, nEx:exams.length};
  if (detail){ out.exams = exams.map(e => ({...e, n:BY[e.id].n, fair:clampRound(expected(e.id, e.f))}));
    out.stand = stand; }
  return out;
}

function simulate(P, n, seed){
  const poeng = new Float64Array(n);
  for (let i = 0; i < n; i++) poeng[i] = runOne(P, seed + i * 7919, 'random', false).poeng;
  return poeng;
}
function quantile(sorted, q){ const i = (sorted.length - 1) * q, lo = Math.floor(i), hi = Math.ceil(i);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (i - lo); }
function pInn(poeng, P){
  if (!P.on.grense){ const c = P.fastGrense; let k = 0; for (const p of poeng) if (p >= c) k++; return k / poeng.length; }
  let tot = 0; for (const c of CUTOFFS){ let k = 0; for (const p of poeng) if (p >= c.p) k++; tot += k / poeng.length; }
  return tot / CUTOFFS.length;
}
if (typeof module !== 'undefined') module.exports = {runOne, simulate, quantile, pInn, CUTOFFS};
