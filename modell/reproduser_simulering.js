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
