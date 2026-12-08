# Blant de beste avgjør flaksen

> **NB:** Dette er et uavhengig, åpent analyseprosjekt. Datagrunnlag, modellvalg og konklusjoner ligger åpent for innsyn, etterprøving og kritikk – innspill og feilmeldinger tas gjerne imot via Issues.

Undersøkelse av karakterstøy, standpunktpraksis og opptak til prestisjestudier (eksempel: medisin ved NTNU), bygget med [Quarto](https://quarto.org) og publisert på [asmbak-stk.github.io/karakteranalyse](https://asmbak-stk.github.io/karakteranalyse/):

1. **Kortversjon (TL;DR):** `index.qmd`
2. **Forklaringsvideo (2 min):** `video.qmd` (`media/blant_de_beste.mp4`)
3. **Arbeidsnotat:** `rapport.qmd`
4. **Interaktiv simulator og reproduserbar metode:** `simulator.qmd`, `metode.qmd`

## Kjør analysene selv

```bash
# 1. Reproduser alle Udir- og DBH-analyser direkte fra data/*.csv
uv run analyse/reproduser_analyser.py

# 2. Reproduser alle Monte Carlo-simuleringer (20 000 kjøringer)
node modell/reproduser_simulering.js

# 3. Bygg nettside (krever Quarto; academic-typst-utvidelsen ligger også klar under _extensions/academic/)
quarto render
```

Resultatene lagres i `analyse/resultater.json` og `modell/sim_resultater.json`, som leses direkte inn av `metode.qmd`.

## Struktur

- `data/` – fem åpne CSV-uttrekk fra Utdanningsdirektoratet og DBH
- `media/` – forklaringsvideo (`blant_de_beste.mp4`) og forsidebilde
- `analyse/reproduser_analyser.py` – komplett, reproduserbar Python-analyse (ingen enkeltskoler navngis)
- `modell/3_modell_sim.js` – simuleringsmodell i ren JavaScript
- `modell/2_dashbord.html` – selvstendig interaktivt dashbord (kan åpnes rett i nettleser)
- `modell/reproduser_simulering.js` – kommandolinjeverifisering av simuleringstallene

## Lisens

- **Kode:** MIT-lisens
- **Tekst og figurer:** CC BY 4.0
- **Rådata:** Offentlige uttrekk fra Utdanningsdirektoratet og DBH/HK-dir (NLOD)
