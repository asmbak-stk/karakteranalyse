#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "pandas>=2.0",
#   "numpy>=1.24",
# ]
# ///
"""
Reproduserbar analyse av åpne data fra Udir og DBH for prosjektet
«Blant de beste avgjør flaksen».

Leser direkte fra CSV-filene i ../data/ (ingen mellomliggende .pkl-filer),
skriver en oversiktlig rapport til terminalen og lagrer aggregerte nøkkeltall
til ./resultater.json (uten enkeltskolenavn).

Bruk:
    uv run analyse/reproduser_analyser.py
    # eller med Python der pandas/numpy er installert:
    python3 analyse/reproduser_analyser.py
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import numpy.linalg as la
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_JSON = Path(__file__).resolve().parent / "resultater.json"

# 9 ordinære eksamensår (utelater 2021-22 som hadde redusert korona-eksamen)
YR_MAP = {
    "2014-15": 2015,
    "2015-16": 2016,
    "2016-17": 2017,
    "2017-18": 2018,
    "2018-19": 2019,
    "2022-23": 2023,
    "2023-24": 2024,
    "2024-25": 2025,
    "2025-26": 2026,
}


def to_num(series: pd.Series) -> pd.Series:
    """Konverter tallstrenger med norsk komma/mellomrom/nbsp til float."""
    cleaned = (
        series.astype(str)
        .str.replace("\xa0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
        .str.replace("\u2212", "-", regex=False)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def weighted_residual(df: pd.DataFrame, col: str, weight_col: str) -> pd.Series:
    """Trekker fra vektet landssnitt per (fagkode, y)."""
    nat = df.groupby(["fagkode", "y"]).apply(
        lambda g: np.average(g[col], weights=g[weight_col]),
        include_groups=False,
    )
    idx = pd.MultiIndex.from_frame(df[["fagkode", "y"]])
    return df[col] - nat.reindex(idx).to_numpy()


def load_standpunkt_skriftlig() -> pd.DataFrame:
    path = DATA_DIR / "data_skole_fag_aar_standpunkt_skriftlig.csv"
    df = pd.read_csv(path, dtype={"orgnr": str, "fagkode": str, "aar": str})
    num_cols = [
        "ex_snitt", "ex_n", "sp_snitt", "sp_n",
        "ex_k1", "ex_k2", "ex_k3", "ex_k4", "ex_k5", "ex_k6",
        "sp_k1", "sp_k2", "sp_k3", "sp_k4", "sp_k5", "sp_k6",
    ]
    for c in num_cols:
        if c in df.columns:
            df[c] = to_num(df[c])
    df["y"] = df["aar"].map(YR_MAP)
    df = df.dropna(subset=["y"]).copy()
    df["y"] = df["y"].astype(int)
    return df


def load_muntlig() -> pd.DataFrame:
    path = DATA_DIR / "data_skole_fag_aar_muntlig.csv"
    df = pd.read_csv(
        path,
        dtype={"Organisasjonsnummer": str, "Vurderingsfagkode": str, "aar": str},
    )
    df = df.rename(
        columns={
            "Vurderingsfagkode": "fagkode",
            "Vurderingsfagnavn": "fag",
            "EnhetNavn": "skole",
            "Organisasjonsnummer": "orgnr",
        }
    )
    for c in ["mu_snitt", "mu_n", "sp_snitt", "sp_n", "ex_snitt", "ex_n"]:
        if c in df.columns:
            df[c] = to_num(df[c])
    df["y"] = df["aar"].map(YR_MAP)
    df = df.dropna(subset=["y"]).copy()
    df["y"] = df["y"].astype(int)
    return df


def analyze_standpunkt_vs_skriftlig(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    print("\n=== 1. STANDPUNKT VS. SKRIFTLIG EKSAMEN (SKOLE OG FAG) ===")
    d = raw_df.dropna(subset=["sp_snitt", "ex_snitt", "ex_n", "sp_n"]).copy()
    d = d[(d.ex_n >= 10) & (d.sp_n >= 15)].copy()
    d["gap"] = d.sp_snitt - d.ex_snitt
    d["r"] = weighted_residual(d, "gap", "ex_n")

    # Behold fag som finnes på minst 40 skoler (samlet over perioden)
    cnt = d.groupby("fagkode").orgnr.nunique()
    d = d[d.fagkode.isin(cnt[cnt >= 40].index)].copy()
    d["key"] = d.orgnr + "|" + d.fagkode

    res: dict = {}

    def decompose(sub: pd.DataFrame, label: str) -> dict:
        w = sub.pivot_table(index="key", columns="y", values="r")
        yrs = sorted(w.columns)
        covs_sf, cors_sf = [], []
        for a, b in itertools.combinations(yrs, 2):
            x = w[[a, b]].dropna()
            if len(x) > 50:
                covs_sf.append(np.cov(x[a], x[b])[0, 1])
                cors_sf.append(x[a].corr(x[b]))
        cov_sf = float(np.mean(covs_sf))
        sd_sf = float(np.sqrt(max(cov_sf, 0.0)))

        # Skolefelles komponent: ulike fag i ulike år på samme skole
        s = sub[["orgnr", "fagkode", "y", "r"]]
        m = s.merge(s, on="orgnr")
        m = m[(m.fagkode_x < m.fagkode_y) & (m.y_x != m.y_y)]
        cov_sch = float(np.cov(m.r_x, m.r_y)[0, 1])
        sd_sch = float(np.sqrt(max(cov_sch, 0.0)))
        cor_sch = float(m.r_x.corr(m.r_y))

        # Fagspesifikk komponent (utover felles skoleeffekt)
        sd_fagspes = float(np.sqrt(max(cov_sf - cov_sch, 0.0)))

        out = {
            "rader": int(len(sub)),
            "skoler": int(sub.orgnr.nunique()),
            "fag": int(sub.fagkode.nunique()),
            "aar": [int(y) for y in yrs],
            "sd_r_totalt": round(float(sub.r.std()), 3),
            "skole_x_fag_cov": round(cov_sf, 4),
            "skole_x_fag_sd_persistent": round(sd_sf, 3),
            "skole_x_fag_korr_snitt": round(float(np.mean(cors_sf)), 3),
            "skolefelles_cov": round(cov_sch, 4),
            "skolefelles_sd_persistent": round(sd_sch, 3),
            "skolefelles_korr": round(cor_sch, 3),
            "fagspesifikk_sd_persistent": round(sd_fagspes, 3),
        }
        print(
            f"[{label}] rader={out['rader']}, skoler={out['skoler']}, fag={out['fag']}\n"
            f"  Skole×fag varig SD = {out['skole_x_fag_sd_persistent']:.3f} "
            f"(korr={out['skole_x_fag_korr_snitt']:.2f})\n"
            f"  Skolefelles varig SD = {out['skolefelles_sd_persistent']:.3f} "
            f"(korr={out['skolefelles_korr']:.3f})\n"
            f"  Fagspesifikk varig SD = {out['fagspesifikk_sd_persistent']:.3f}"
        )
        return out

    # Ny læreplan (LK20): 2022-23 til 2025-26 (4 skoleår)
    d_ny = d[d.y >= 2023].copy()
    cnt_ny = d_ny.groupby("fagkode").orgnr.nunique()
    d_ny = d_ny[d_ny.fagkode.isin(cnt_ny[cnt_ny >= 40].index)].copy()
    res["ny_laereplan_2023_2026"] = decompose(d_ny, "2023-2026 (4 år)")
    res["alle_9_aar_2015_2026"] = decompose(d, "2015-2026 (9 år)")

    # Robusthet: kun realfagsskoler (tilbyr R2/Kjemi 2/Fysikk 2) × studieforberedende fag
    realfag_skoler = raw_df[(raw_df.y >= 2023) & (raw_df.fagkode.isin(["REA3058", "REA3046", "REA3039"]))].orgnr.unique()
    studspes_koder = [c for c in d_ny.fagkode.unique() if c.startswith(("NOR126", "ENG1007", "MAT1021", "REA", "FSP", "SAM", "POS", "SOC", "HIS", "REL"))]
    res["realfagsskoler_studieforberedende_2023_2026"] = decompose(
        d_ny[d_ny.orgnr.isin(realfag_skoler) & d_ny.fagkode.isin(studspes_koder)],
        "Realfagsskoler × studieforberedende (2023–26)",
    )
    res["store_grupper_ex_n30_2023_2026"] = decompose(
        d_ny[d_ny.ex_n >= 30],
        "Store eksamensgrupper ex_n>=30 (2023–26)",
    )

    # Skolenivå persistens etter tidsavstand (alle 9 år)
    d["rw"] = d.r * d.ex_n
    sch_yr = d.groupby(["orgnr", "y"]).agg(rw=("rw", "sum"), w=("ex_n", "sum"), k=("r", "size"))
    sch_yr = sch_yr[sch_yr.k >= 4].copy()
    sch_yr["m"] = sch_yr.rw / sch_yr.w
    wide = sch_yr.m.unstack()
    ys = sorted(wide.columns)
    lag_corrs: dict[int, list[float]] = {}
    for a, b in itertools.combinations(ys, 2):
        x = wide[[a, b]].dropna()
        if len(x) > 60:
            lag_corrs.setdefault(b - a, []).append(float(x[a].corr(x[b])))
    persistens = {
        str(lag): {"korr": round(float(np.mean(vals)), 2), "n_par_aar": len(vals)}
        for lag, vals in sorted(lag_corrs.items())
    }
    res["skole_persistens_per_avstand_aar"] = persistens
    print("Skolens samlede avvik – korrelasjon etter avstand i år:")
    for lag, info in persistens.items():
        print(f"  {int(lag):2d} år: korr {info['korr']:.2f} (n par-år {info['n_par_aar']})")

    return d, res


def analyze_seksere(d: pd.DataFrame) -> dict:
    print("\n=== 2. SEKSERE (ANDEL KARAKTER 6) ===")
    d6 = d.dropna(subset=["sp_k6", "ex_k6"]).copy()
    d6["g6"] = d6.sp_k6 - d6.ex_k6
    d6["r6"] = weighted_residual(d6, "g6", "ex_n")

    utvalgte = {}
    for f in ["NOR1267", "ENG1007", "REA3056", "REA3058", "REA3046", "MAT1021"]:
        x = d6[(d6.fagkode == f) & (d6.y >= 2023)]
        if len(x):
            utvalgte[f] = {
                "sp_k6_pst": round(float(np.average(x.sp_k6, weights=x.sp_n)), 1),
                "ex_k6_pst": round(float(np.average(x.ex_k6, weights=x.ex_n)), 1),
                "n_skole_aar": int(len(x)),
            }
            print(f"  {f}: std6={utvalgte[f]['sp_k6_pst']}%  eks6={utvalgte[f]['ex_k6_pst']}%  (n={utvalgte[f]['n_skole_aar']})")

    w = d6.pivot_table(index="key", columns="y", values="r6")
    cv, co = [], []
    for a, b in itertools.combinations(sorted(w.columns), 2):
        if b - a > 3:
            continue
        x = w[[a, b]].dropna()
        if len(x) > 100:
            cv.append(np.cov(x[a], x[b])[0, 1])
            co.append(x[a].corr(x[b]))

    # Spesifikt norsk hovedmål (NOR1267, 2023-26)
    norsk_corrs = []
    dn = d6[d6.fagkode == "NOR1267"]
    wn = dn.pivot_table(index="orgnr", columns="y", values="r6")
    for a, b in itertools.combinations(sorted(wn.columns), 2):
        x = wn[[a, b]].dropna()
        if len(x) > 20:
            norsk_corrs.append(float(x[a].corr(x[b])))

    # Spesifikt realfag (REA* + MAT*, lag <= 3)
    real_corrs, real_covs = [], []
    dr = d6[d6.fagkode.str.startswith(("REA", "MAT"))]
    wr = dr.pivot_table(index="key", columns="y", values="r6")
    for a, b in itertools.combinations(sorted(wr.columns), 2):
        if b - a > 3:
            continue
        x = wr[[a, b]].dropna()
        if len(x) >= 15:
            real_corrs.append(float(x[a].corr(x[b])))
            real_covs.append(float(np.cov(x[a], x[b])[0, 1]))

    out = {
        "rader_med_fordeling": int(len(d6)),
        "utvalgte_fag_2023_2026": utvalgte,
        "skole_x_fag_persistent_sd_pp": round(float(np.sqrt(max(np.mean(cv), 0.0))), 1),
        "skole_x_fag_korr": round(float(np.mean(co)), 2),
        "norsk_NOR1267_korr_snitt": round(float(np.mean(norsk_corrs)), 2) if norsk_corrs else None,
        "realfag_korr_snitt": round(float(np.mean(real_corrs)), 2) if real_corrs else None,
        "realfag_persistent_sd_pp": round(float(np.sqrt(max(np.mean(real_covs), 0.0))), 1) if real_covs else None,
    }
    print(
        f"  Skole×fag sekser-avvik: persistent SD={out['skole_x_fag_persistent_sd_pp']} pp, "
        f"korr={out['skole_x_fag_korr']}\n"
        f"  Norsk hovedmål (NOR1267) korr mellom år = {out['norsk_NOR1267_korr_snitt']}\n"
        f"  Realfag (REA/MAT) korr mellom år = {out['realfag_korr_snitt']} "
        f"(persistent SD={out['realfag_persistent_sd_pp']} pp)"
    )
    return out


def analyze_muntlig(raw_sp_ex: pd.DataFrame, raw_mu: pd.DataFrame) -> dict:
    print("\n=== 3. MUNTLIG EKSAMEN VS. STANDPUNKT OG SKRIFTLIG ===")
    # 3a. Muntlig minus standpunkt nasjonalt (2023-26)
    m = raw_mu.dropna(subset=["mu_snitt", "sp_snitt", "mu_n", "sp_n"]).copy()
    m = m[(m.mu_n >= 8) & (m.sp_n >= 15)].copy()
    m["gm"] = m.mu_snitt - m.sp_snitt
    m_ny = m[m.y >= 2023]
    samlet_diff = float(np.average(m_ny.gm, weights=m_ny.mu_n))

    m["rm"] = weighted_residual(m, "gm", "mu_n")
    cnt = m.groupby("fagkode").orgnr.nunique()
    m = m[m.fagkode.isin(cnt[cnt >= 40].index)].copy()
    m["key"] = m.orgnr + "|" + m.fagkode

    w = m.pivot_table(index="key", columns="y", values="rm")
    cv, co = [], []
    for a, b in itertools.combinations(sorted(w.columns), 2):
        if b - a > 3:
            continue
        x = w[[a, b]].dropna()
        if len(x) > 100:
            cv.append(np.cov(x[a], x[b])[0, 1])
            co.append(x[a].corr(x[b]))

    # 3b. Skole-år-nivå: standpunkt, skriftlig og muntlig (kombiner begge filer)
    mu_lvl = raw_mu.dropna(subset=["mu_snitt", "mu_n"]).copy()
    mu_lvl = mu_lvl[mu_lvl.mu_n >= 8].copy()
    mu_lvl["r"] = weighted_residual(mu_lvl, "mu_snitt", "mu_n")

    ex_lvl = raw_sp_ex.dropna(subset=["ex_snitt", "ex_n"]).copy()
    ex_lvl = ex_lvl[ex_lvl.ex_n >= 10].copy()
    ex_lvl["r"] = weighted_residual(ex_lvl, "ex_snitt", "ex_n")

    # Standpunktnivå på tvers av både skriftlige og muntlige fag (som i 4_analyseskript.py)
    sp_comb = pd.concat(
        [
            raw_sp_ex[["orgnr", "fagkode", "y", "sp_snitt", "sp_n"]],
            raw_mu[["orgnr", "fagkode", "y", "sp_snitt", "sp_n"]],
        ],
        ignore_index=True,
    ).drop_duplicates(subset=["orgnr", "fagkode", "y"])
    sp_comb = sp_comb.dropna(subset=["sp_snitt", "sp_n"]).copy()
    sp_comb = sp_comb[sp_comb.sp_n >= 15].copy()
    sp_comb["r"] = weighted_residual(sp_comb, "sp_snitt", "sp_n")

    # Standpunktnivå kun på skriftlige fag (ingen fagoverlapp med muntlig)
    sp_skrift = raw_sp_ex.dropna(subset=["sp_snitt", "sp_n"]).copy()
    sp_skrift = sp_skrift[sp_skrift.sp_n >= 15].copy()
    sp_skrift["r"] = weighted_residual(sp_skrift, "sp_snitt", "sp_n")

    def sch_mean(df: pd.DataFrame) -> pd.Series:
        return df.groupby(["orgnr", "y"]).r.mean()

    L = pd.concat(
        [
            sch_mean(sp_comb).rename("sp"),
            sch_mean(sp_skrift).rename("sp_skrift"),
            sch_mean(ex_lvl).rename("ex"),
            sch_mean(mu_lvl).rename("mu"),
        ],
        axis=1,
    ).dropna()

    X = np.c_[np.ones(len(L)), L.sp, L.ex]
    beta_same = la.lstsq(X, L.mu, rcond=None)[0]

    X_sk = np.c_[np.ones(len(L)), L.sp_skrift, L.ex]
    beta_same_sk = la.lstsq(X_sk, L.mu, rcond=None)[0]

    # Kryss-år: sp/ex år t -> mu år t+1..t+3
    Lr = L.reset_index()
    pr = []
    for lag in [1, 2, 3]:
        z = Lr.merge(Lr, on="orgnr")
        z = z[z.y_y - z.y_x == lag]
        if len(z) > 50:
            Xz = np.c_[np.ones(len(z)), z.sp_x, z.ex_x]
            pr.append(la.lstsq(Xz, z.mu_y, rcond=None)[0][1:])
    beta_cross = np.mean(pr, axis=0)

    # 2SLS / IV (korrigerer for målefeil i sp og ex, og uten fagoverlapp med muntlig)
    z1 = Lr.merge(Lr, on="orgnr")
    z1 = z1[z1.y_y - z1.y_x == 1]
    Z_iv = np.c_[np.ones(len(z1)), z1.sp_skrift_x, z1.ex_x]
    X_iv = np.c_[np.ones(len(z1)), z1.sp_skrift_y, z1.ex_y]
    beta_iv_sk = la.solve(Z_iv.T @ X_iv, Z_iv.T @ z1.mu_y)

    # Ren kryss-år-test: (sp_skrift - ex)_t -> (mu - ex)_{t+1}, disattenuert for 1-års reliabilitet
    gap_sp_x = z1.sp_skrift_x - z1.ex_x
    gap_sp_y = z1.sp_skrift_y - z1.ex_y
    gap_mu_y = z1.mu_y - z1.ex_y
    rel_gap = float(gap_sp_x.corr(gap_sp_y))
    slope_gap = float(np.cov(gap_sp_x, gap_mu_y)[0, 1] / np.var(gap_sp_x))
    disatt_slope = slope_gap / rel_gap if rel_gap > 0 else None

    out = {
        "samlet_mu_minus_sp_2023_2026": round(samlet_diff, 3),
        "mu_minus_sp_skole_x_fag_persistent_sd": round(float(np.sqrt(max(np.mean(cv), 0.0))), 2),
        "mu_minus_sp_skole_x_fag_korr": round(float(np.mean(co)), 2),
        "skole_aar_n": int(len(L)),
        "korr_sp_mu": round(float(L.sp.corr(L.mu)), 2),
        "korr_ex_mu": round(float(L.ex.corr(L.mu)), 2),
        "regresjon_samme_aar": {"beta_sp": round(float(beta_same[1]), 2), "beta_ex": round(float(beta_same[2]), 2)},
        "regresjon_kryss_aar": {"beta_sp": round(float(beta_cross[0]), 2), "beta_ex": round(float(beta_cross[1]), 2)},
        "regresjon_uten_fagoverlapp_ols": {"beta_sp": round(float(beta_same_sk[1]), 2), "beta_ex": round(float(beta_same_sk[2]), 2)},
        "regresjon_uten_fagoverlapp_2sls": {"beta_sp": round(float(beta_iv_sk[1]), 2), "beta_ex": round(float(beta_iv_sk[2]), 2)},
        "kryss_aar_gap_disattenuert_slope": round(float(disatt_slope), 2) if disatt_slope is not None else None,
    }
    print(
        f"  Samlet muntlig − standpunkt (2023–26): {out['samlet_mu_minus_sp_2023_2026']:+.3f}\n"
        f"  Skole-år (n={out['skole_aar_n']}): korr(sp,mu)={out['korr_sp_mu']}, korr(ex,mu)={out['korr_ex_mu']}\n"
        f"  Samme år (alle fag OLS): mu = {out['regresjon_samme_aar']['beta_sp']:.2f}*sp + {out['regresjon_samme_aar']['beta_ex']:.2f}*ex\n"
        f"  Kryss-år (alle fag OLS): mu = {out['regresjon_kryss_aar']['beta_sp']:.2f}*sp + {out['regresjon_kryss_aar']['beta_ex']:.2f}*ex\n"
        f"  Uten fagoverlapp + 2SLS (målefeilkorrigert): mu = {out['regresjon_uten_fagoverlapp_2sls']['beta_sp']:.2f}*sp + {out['regresjon_uten_fagoverlapp_2sls']['beta_ex']:.2f}*ex\n"
        f"  Ren kryss-år-test (sp-ex)_t -> (mu-ex)_{{t+1}} disattenuert stigningstall: {out['kryss_aar_gap_disattenuert_slope']:.2f}"
    )
    return out


def analyze_skolebidrag(d: pd.DataFrame) -> dict:
    print("\n=== 4. SKOLEBIDRAG OG ELEVGRUNNLAG (2016–2019) ===")
    path = DATA_DIR / "data_skolebidrag_2016_2019.csv"
    sb = pd.read_csv(path, dtype={"orgnr": str, "aar": str})
    sb = sb.rename(
        columns={
            "Skolebidrag - karakterpoeng": "sb",
            "Nedre grense": "lo",
            "Øvre grense": "hi",
            "Antall elever": "n",
            "Faktiske karakterpoeng": "fakt",
            "Forventede karakterpoeng": "forv",
        }
    )
    for c in ["sb", "lo", "hi", "n", "fakt", "forv"]:
        sb[c] = to_num(sb[c])
    sb["y"] = sb["aar"].str[:4].astype(int)

    d16 = d[d.y.between(2016, 2019)].copy()
    d16["exr"] = weighted_residual(d16, "ex_snitt", "ex_n")
    d16["spr"] = weighted_residual(d16, "sp_snitt", "sp_n")
    L = (
        d16.groupby(["orgnr", "y"])
        .agg(r=("r", "mean"), exr=("exr", "mean"), spr=("spr", "mean"), k=("r", "size"))
        .reset_index()
    )
    L = L[L.k >= 4]
    M = L.merge(sb, on=["orgnr", "y"]).dropna(subset=["sb", "forv"]).copy()

    X = np.c_[np.ones(len(M)), M.forv]
    b = la.lstsq(X, M.r, rcond=None)[0]
    M["r_adj"] = M.r - X @ b

    def pers(col: str) -> tuple[float, float, int]:
        a = M[M.y <= 2017].groupby("orgnr")[col].mean()
        c = M[M.y >= 2018].groupby("orgnr")[col].mean()
        j = pd.concat([a, c], axis=1).dropna()
        return (
            float(j.iloc[:, 0].corr(j.iloc[:, 1])),
            float(np.sqrt(max(np.cov(j.iloc[:, 0], j.iloc[:, 1])[0, 1], 0.0))),
            int(len(j)),
        )

    r_cor, r_sd, n_pers = pers("r")
    ra_cor, ra_sd, _ = pers("r_adj")
    var_andel_inntak = 1.0 - (ra_sd**2) / (r_sd**2) if r_sd > 0 else 0.0

    # Froskedam-effekt: snitt avvik i svakeste vs. sterkeste inntakskvartil, samt persistens i øvre halvdel
    M["forv_q"] = pd.qcut(M.forv, 4, labels=["q1", "q2", "q3", "q4"])
    q_means = M.groupby("forv_q", observed=True).r.mean()
    M_hi = M[M.forv >= M.forv.median()]
    a_hi = M_hi[M_hi.y <= 2017].groupby("orgnr").r.mean()
    c_hi = M_hi[M_hi.y >= 2018].groupby("orgnr").r.mean()
    j_hi = pd.concat([a_hi, c_hi], axis=1).dropna()
    hi_sd = float(np.sqrt(max(np.cov(j_hi.iloc[:, 0], j_hi.iloc[:, 1])[0, 1], 0.0)))

    out = {
        "skole_aar_koblet": int(len(M)),
        "skoler": int(M.orgnr.nunique()),
        "korr_r_sb": round(float(M.r.corr(M.sb)), 2),
        "korr_r_forv": round(float(M.r.corr(M.forv)), 2),
        "r2_forv_forklarer_r": round(float(M.r.corr(M.forv) ** 2), 3),
        "persistens_16_17_til_18_19_n": n_pers,
        "r_raw_korr": round(r_cor, 2),
        "r_raw_persistent_sd": round(r_sd, 3),
        "r_adj_korr": round(ra_cor, 2),
        "r_adj_persistent_sd": round(ra_sd, 3),
        "andel_varig_varians_forklart_av_inntak": round(float(var_andel_inntak), 2),
        "froskedam_q1_svakest_inntak_r": round(float(q_means["q1"]), 3),
        "froskedam_q4_sterkest_inntak_r": round(float(q_means["q4"]), 3),
        "ovre_halvdel_inntak_persistent_sd": round(hi_sd, 3),
    }
    print(
        f"  Koblet: {out['skole_aar_koblet']} skole-år ({out['skoler']} skoler)\n"
        f"  korr(avvik r, skolebidrag sb) = {out['korr_r_sb']}\n"
        f"  korr(avvik r, forventede poeng) = {out['korr_r_forv']}\n"
        f"  Varig SD før/etter kontroll for elevgrunnlag: {out['r_raw_persistent_sd']:.3f} → {out['r_adj_persistent_sd']:.3f} "
        f"(inntak forklarer ~{out['andel_varig_varians_forklart_av_inntak']*100:.0f}% av varig varians)\n"
        f"  Froskedam (svakeste vs. sterkeste inntakskvartil): {out['froskedam_q1_svakest_inntak_r']:+.3f} vs. {out['froskedam_q4_sterkest_inntak_r']:+.3f} "
        f"(varig SD i øvre halvdel: {out['ovre_halvdel_inntak_persistent_sd']:.3f})"
    )
    return out


def analyze_kjonn() -> dict:
    print("\n=== 5. KJØNNSFORSKJELLER (UDIR LANDSTALL 2023–26) ===")
    path = DATA_DIR / "data_kjonn_landstall.csv"
    df = pd.read_csv(path, dtype=str)
    df["verdi"] = to_num(df["verdi"])

    piv = df.pivot_table(
        index=["fagkode", "fag", "aar"],
        columns=["kjonn", "karaktertype", "maal"],
        values="verdi",
    )

    # Sjekk fag med >= 200 eksamenselever per kjønn (per år og over perioden)
    def col(k, kt, m):
        return piv[(k, kt, m)]

    sub = pd.DataFrame(
        {
            "g_ex_n": col("Gutt", "Skriftlig eksamen", "Antall elever"),
            "j_ex_n": col("Jente", "Skriftlig eksamen", "Antall elever"),
            "g_ex": col("Gutt", "Skriftlig eksamen", "Snittkarakter"),
            "j_ex": col("Jente", "Skriftlig eksamen", "Snittkarakter"),
            "g_sp": col("Gutt", "Standpunkt", "Snittkarakter"),
            "j_sp": col("Jente", "Standpunkt", "Snittkarakter"),
            "g_ex_k6": col("Gutt", "Skriftlig eksamen", "Karakteren 6"),
            "j_ex_k6": col("Jente", "Skriftlig eksamen", "Karakteren 6"),
            "g_sp_k6": col("Gutt", "Standpunkt", "Karakteren 6"),
            "j_sp_k6": col("Jente", "Standpunkt", "Karakteren 6"),
        }
    ).dropna(subset=["g_ex_n", "j_ex_n", "g_ex", "j_ex", "g_sp", "j_sp"])

    sub["j_gap"] = sub["j_sp"] - sub["j_ex"]
    sub["g_gap"] = sub["g_sp"] - sub["g_ex"]
    sub["diff_j_minus_g"] = sub["j_gap"] - sub["g_gap"]
    sub["tot_ex_n"] = sub["g_ex_n"] + sub["j_ex_n"]

    # Aggreger per fag over 2023-26 (vektet med antall eksamenselever)
    fag_agg = sub.reset_index().groupby(["fagkode", "fag"]).apply(
        lambda g: pd.Series(
            {
                "g_ex_n_min": g["g_ex_n"].min(),
                "j_ex_n_min": g["j_ex_n"].min(),
                "g_ex_n_sum": g["g_ex_n"].sum(),
                "j_ex_n_sum": g["j_ex_n"].sum(),
                "diff_j_minus_g": np.average(g["diff_j_minus_g"], weights=g["tot_ex_n"]),
                "ex_minus_sp_samlet": np.average(
                    ((g["g_ex"] - g["g_sp"]) * g["g_ex_n"] + (g["j_ex"] - g["j_sp"]) * g["j_ex_n"])
                    / g["tot_ex_n"],
                    weights=g["tot_ex_n"],
                ),
            }
        ),
        include_groups=False,
    )

    # Filter brukt i artikkelen: rader med >= 200 eksamenselever per kjønn per år, deretter snitt per fag
    sub_200 = sub[(sub.g_ex_n >= 200) & (sub.j_ex_n >= 200)].reset_index()
    f_rad200 = sub_200.groupby(["fagkode", "fag"]).agg(
        diff_uvektet=("diff_j_minus_g", "mean"),
        tot_ex_n=("tot_ex_n", "sum"),
    )
    f_yr200 = fag_agg[(fag_agg.g_ex_n_min >= 200) & (fag_agg.j_ex_n_min >= 200)]

    # Kjemi 2 (REA3046)
    kj2 = sub.reset_index()
    kj2 = kj2[kj2.fagkode == "REA3046"]
    kj2_out = None
    if len(kj2):
        kj2_out = {
            "g_ex_k6_snitt": round(float(np.average(kj2.g_ex_k6, weights=kj2.g_ex_n)), 1),
            "j_ex_k6_snitt": round(float(np.average(kj2.j_ex_k6, weights=kj2.j_ex_n)), 1),
            "g_sp_k6_snitt": round(float(np.average(kj2.g_sp_k6, weights=kj2.g_ex_n)), 1),
            "j_sp_k6_snitt": round(float(np.average(kj2.j_sp_k6, weights=kj2.j_ex_n)), 1),
            "g_ex_snitt": round(float(np.average(kj2.g_ex, weights=kj2.g_ex_n)), 2),
            "j_ex_snitt": round(float(np.average(kj2.j_ex, weights=kj2.j_ex_n)), 2),
            "g_sp_snitt": round(float(np.average(kj2.g_sp, weights=kj2.g_ex_n)), 2),
            "j_sp_snitt": round(float(np.average(kj2.j_sp, weights=kj2.j_ex_n)), 2),
        }

    # Fag-offsets for modellfagene (ex - sp)
    modellfag = ["NOR1267", "NOR1268", "ENG1007", "FSP6222", "MAT1021", "REA3056", "REA3058", "REA3046", "REA3039"]
    offsets = {}
    for fk in modellfag:
        hit = fag_agg.reset_index()
        hit = hit[hit.fagkode == fk]
        if len(hit):
            offsets[fk] = {
                "fag": str(hit.iloc[0]["fag"]),
                "ex_minus_sp": round(float(hit.iloc[0]["ex_minus_sp_samlet"]), 2),
            }

    out = {
        "filter_rad_min_200_per_kjonn_per_aar": {
            "antall_fag": int(len(f_rad200)),
            "jenter_storre_gap": int((f_rad200.diff_uvektet > 0).sum()),
            "snitt_diff_uvektet": round(float(f_rad200.diff_uvektet.mean()), 3),
        },
        "filter_min_200_alle_tre_aar": {
            "antall_fag": int(len(f_yr200)),
            "jenter_storre_gap": int((f_yr200.diff_j_minus_g > 0).sum()),
            "snitt_diff_uvektet": round(float(f_yr200.diff_j_minus_g.mean()), 3),
        },
        "kjemi2_REA3046": kj2_out,
        "modellfag_offsets_ex_minus_sp": offsets,
    }
    print(
        f"  >=200 per kjønn per år (radfilter, som i artikkelen): "
        f"{out['filter_rad_min_200_per_kjonn_per_aar']['jenter_storre_gap']} av "
        f"{out['filter_rad_min_200_per_kjonn_per_aar']['antall_fag']} fag "
        f"(snitt diff={out['filter_rad_min_200_per_kjonn_per_aar']['snitt_diff_uvektet']:+.3f})\n"
        f"  >=200 per kjønn alle tre år: {out['filter_min_200_alle_tre_aar']['jenter_storre_gap']} av "
        f"{out['filter_min_200_alle_tre_aar']['antall_fag']} fag "
        f"(snitt diff={out['filter_min_200_alle_tre_aar']['snitt_diff_uvektet']:+.3f})\n"
        f"  Kjemi 2 seksere: eks gutter={kj2_out['g_ex_k6_snitt']}% vs jenter={kj2_out['j_ex_k6_snitt']}%, "
        f"sp gutter={kj2_out['g_sp_k6_snitt']}% vs jenter={kj2_out['j_sp_k6_snitt']}%"
    )
    return out


def analyze_dbh() -> dict:
    print("\n=== 6. DBH: NTNU MEDISIN (CMED, PRIORITET 1) ===")
    path = DATA_DIR / "data_dbh_ntnu_medisin_snittpoeng.csv"
    df = pd.read_csv(path, sep=";", encoding="utf-8-sig")
    for c in ["Opptakspoeng totalt", "Karakterpoeng", "Søkere totalt", "Årstall", "Møtt til studiestart"]:
        df[c] = to_num(df[c])

    per_aar = {}
    for aar, g in df.groupby("Årstall"):
        tot_sokere = int(g["Søkere totalt"].sum())
        mott = g[g["Møtt til studiestart"] == 1]
        mott_n = int(mott["Søkere totalt"].sum())
        mott_snitt = float(mott["Karakterpoeng"].sum() / mott_n / 10.0) if mott_n else None
        per_aar[str(int(aar))] = {
            "forstevalgsokere": tot_sokere,
            "mott": mott_n,
            "mott_snittkarakter": round(mott_snitt, 2) if mott_snitt else None,
        }
        print(f"  {int(aar)}: {tot_sokere} førstevalgsøkere, {mott_n} møtt, snitt={per_aar[str(int(aar))]['mott_snittkarakter']}")
    return per_aar


def main() -> None:
    raw_sp_ex = load_standpunkt_skriftlig()
    raw_mu = load_muntlig()

    d, res_sp_ex = analyze_standpunkt_vs_skriftlig(raw_sp_ex)
    res_seksere = analyze_seksere(d)
    res_muntlig = analyze_muntlig(raw_sp_ex, raw_mu)
    res_skolebidrag = analyze_skolebidrag(d)
    res_kjonn = analyze_kjonn()
    res_dbh = analyze_dbh()

    all_results = {
        "standpunkt_vs_skriftlig": res_sp_ex,
        "seksere": res_seksere,
        "muntlig": res_muntlig,
        "skolebidrag": res_skolebidrag,
        "kjonn": res_kjonn,
        "dbh_ntnu_medisin": res_dbh,
    }
    OUT_JSON.write_text(json.dumps(all_results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nLagret alle nøkkeltall til {OUT_JSON}")


if __name__ == "__main__":
    main()
