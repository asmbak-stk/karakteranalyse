#!/usr/bin/env node
/**
 * Reproduserer alle simuleringstall i artikkelen «Blant de beste avgjør flaksen»
 * fra ./3_modell_sim.js og lagrer resultatene til ./sim_resultater.json.
 *
 * Bruk:
 *   node modell/reproduser_simulering.js
 */

const fs = require('fs');
const path = require('path');
const { runOne, simulate, quantile, pInn } = require('./3_modell_sim.js');

const N = 20000;
const SEED = 42;

function baseParams(overrides = {}) {
  return {
    level: 5.9,
    profile: 'jevn',
    tillegg: 4,
    fastGrense: 61.8,
    on: { trekk: true, sensor: true, oppgave: true, dag: true, laerer: true, skole: true, grense: true },
    sd: { laerer: 0.30, skole: 0.13, dag: 0.30, oppgave: 0.15, sensorScale: 1.0 },
    ...overrides,
  };
}

function spanP5P95(arr) {
  const s = Float64Array.from(arr).sort();
  return +(quantile(s, 0.95) - quantile(s, 0.05)).toFixed(2);
}

// 1. Uten tilfeldigheter (fast trekk), nivå 5,9
const noNoise = runOne(
  baseParams({ on: { trekk: false, sensor: false, oppgave: false, dag: false, laerer: false, skole: false, grense: true } }),
  SEED,
  'random',
  false
);

// 2. Opptakssjanse per nivå 5,5–6,2
const kurve = {};
for (const lvl of [5.5, 5.6, 5.7, 5.8, 5.9, 6.0, 6.1, 6.2]) {
  const P = baseParams({ level: lvl });
  const res = simulate(P, N, SEED);
  kurve[lvl.toFixed(1)] = +(pInn(res, P) * 100).toFixed(1);
}

// 3. 5,8 slår 6,0 (normal og halverte lærer-/skoleeffekter)
function probBeat(sdOverride = {}) {
  const pLow = simulate(baseParams({ level: 5.8, sd: { ...baseParams().sd, ...sdOverride } }), N, SEED);
  const pHigh = simulate(baseParams({ level: 6.0, sd: { ...baseParams().sd, ...sdOverride } }), N, SEED + 999999);
  let wins = 0;
  for (let i = 0; i < N; i++) if (pLow[i] > pHigh[i]) wins++;
  return +(wins / N * 100).toFixed(1);
}
const beatNormal = probBeat();
const beatHalf = probBeat({ laerer: 0.15, skole: 0.065 });

// 4. Streng vs snill skole (±1,28 * sd.skole) for nivå 5,9
const pStreng = baseParams({ fixedSkole: -1.28 * 0.13 });
const pSnill = baseParams({ fixedSkole: +1.28 * 0.13 });
const strengPst = +(pInn(simulate(pStreng, N, SEED), pStreng) * 100).toFixed(1);
const snillPst = +(pInn(simulate(pSnill, N, SEED), pSnill) * 100).toFixed(1);

// 4b. Følsomhet: inntaksjustert (sd.skole=0.114, -23% varians) og konservativ (sd.skole=0.08)
const pStrengAdj = baseParams({ fixedSkole: -1.28 * 0.114, sd: { ...baseParams().sd, skole: 0.114 } });
const pSnillAdj = baseParams({ fixedSkole: +1.28 * 0.114, sd: { ...baseParams().sd, skole: 0.114 } });
const strengAdjPst = +(pInn(simulate(pStrengAdj, N, SEED), pStrengAdj) * 100).toFixed(1);
const snillAdjPst = +(pInn(simulate(pSnillAdj, N, SEED), pSnillAdj) * 100).toFixed(1);

const pStrengKons = baseParams({ fixedSkole: -1.28 * 0.08, sd: { ...baseParams().sd, skole: 0.08 } });
const pSnillKons = baseParams({ fixedSkole: +1.28 * 0.08, sd: { ...baseParams().sd, skole: 0.08 } });
const strengKonsPst = +(pInn(simulate(pStrengKons, N, SEED), pStrengKons) * 100).toFixed(1);
const snillKonsPst = +(pInn(simulate(pSnillKons, N, SEED), pSnillKons) * 100).toFixed(1);

// 5. Grupperte spenn (P5–P95) ved nivå 5,9
const onlyStand = simulate(
  baseParams({ on: { trekk: false, sensor: false, oppgave: false, dag: false, laerer: true, skole: true, grense: true } }),
  N,
  SEED
);
const onlyExam = simulate(
  baseParams({ on: { trekk: true, sensor: true, oppgave: true, dag: true, laerer: false, skole: false, grense: true } }),
  N,
  SEED
);
const onlyTrekk = simulate(
  baseParams({ on: { trekk: true, sensor: false, oppgave: false, dag: false, laerer: false, skole: false, grense: true } }),
  N,
  SEED
);

// 6. Generell likevekt: 634 søkere om 158 plasser (500 kull)
function runEquilibrium(sdLaerer, sdSkole, cohorts = 500) {
  const N_APP = 634, SEATS = 158;
  let a = 123456789 >>> 0;
  const u = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const g = () => { let x = 0, y = 0; while (x === 0) x = u(); y = u();
    return Math.sqrt(-2 * Math.log(x)) * Math.cos(2 * Math.PI * y); };

  let overlapSum = 0, strictAdm = 0, strictN = 0, lenAdm = 0, lenN = 0;
  for (let c = 0; c < cohorts; c++) {
    const apps = [];
    for (let i = 0; i < N_APP; i++) {
      const level = 5.55 + g() * 0.35;
      const skole = g() * sdSkole;
      const P = baseParams({ level, fixedSkole: skole, sd: { ...baseParams().sd, laerer: sdLaerer, skole: sdSkole } });
      const res = runOne(P, 100000 + c * 1009 + i * 7919, 'random', false);
      apps.push({ i, level, skole, poeng: res.poeng, tie: u() });
    }
    const byTrue = [...apps].sort((x, y) => y.level - x.level);
    const trueTop = new Set(byTrue.slice(0, SEATS).map(x => x.i));
    const trueCut = byTrue[SEATS - 1].level;
    const byObs = [...apps].sort((x, y) => (y.poeng - x.poeng) || (y.tie - x.tie));
    const obsTop = new Set(byObs.slice(0, SEATS).map(x => x.i));
    let ov = 0;
    for (const id of trueTop) if (obsTop.has(id)) ov++;
    overlapSum += ov / SEATS;
    for (const ap of apps) {
      if (Math.abs(ap.level - trueCut) <= 0.05) {
        if (ap.skole <= -sdSkole) { strictN++; if (obsTop.has(ap.i)) strictAdm++; }
        if (ap.skole >= +sdSkole) { lenN++; if (obsTop.has(ap.i)) lenAdm++; }
      }
    }
  }
  return {
    utskifting_sann_topp_158_pst: +((1 - overlapSum / cohorts) * 100).toFixed(1),
    grenseelev_streng_skole_pst: +(strictAdm / strictN * 100).toFixed(1),
    grenseelev_snill_skole_pst: +(lenAdm / lenN * 100).toFixed(1),
  };
}

const eqBasis = runEquilibrium(0.30, 0.13);
const eqInntaksjustert = runEquilibrium(0.23, 0.114);

const out = {
  n_simuleringer: N,
  seed: SEED,
  uten_tilfeldigheter_5_9: { snitt: noNoise.snitt, poeng: noNoise.poeng },
  kurve_medisin_pst: kurve,
  fem_8_slaar_seks_0_pst: beatNormal,
  fem_8_slaar_seks_0_halvert_laerer_skole_pst: beatHalf,
  streng_vs_snill_skole_5_9_pst: { streng: strengPst, snill: snillPst },
  streng_vs_snill_skole_5_9_inntaksjustert_pst: { streng: strengAdjPst, snill: snillAdjPst },
  streng_vs_snill_skole_5_9_konservativ_pst: { streng: strengKonsPst, snill: snillKonsPst },
  likevekt_634_sokere_158_plasser: {
    basis: eqBasis,
    inntaksjustert: eqInntaksjustert,
  },
  gruppert_spenn_p5_p95_poeng: {
    standpunkt_laerer_og_skole: spanP5P95(onlyStand),
    eksamen_samlet: spanP5P95(onlyExam),
    trekk_alene: spanP5P95(onlyTrekk),
  },
};

const outPath = path.join(__dirname, 'sim_resultater.json');
fs.writeFileSync(outPath, JSON.stringify(out, null, 2) + '\n', 'utf8');
console.log(JSON.stringify(out, null, 2));
console.log(`\nLagret til ${outPath}`);
