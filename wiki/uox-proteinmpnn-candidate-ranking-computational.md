---
title: "UOX ProteinMPNN Candidate Ranking (comp-051)"
date: 2026-11-22
tags: [computational, uricase, protein-engineering, proteinmpnn, inverse-folding, q00511]
related:
  - computational-experiments.md
  - protein-engineering-strategy.md
  - uricase-variant-selection.md
  - uricase.md
  - validation-experiments.md
  - etc/bio-ai-tools.md
sources:
  - "COMP-051 executable artifact (`wiki/etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking/`)"
  - "Legoux et al., J Biol Chem 1992;267(12):8565-8570 (PMID:1339455)"
  - "Retailleau et al., Acta Crystallogr D Biol Crystallogr 2004;60:453-462 (PMID:14993669; PDB 1R56)"
  - "Gabison et al., BMC Struct Biol 2008;8:32 (PMID:18638417; PDB 3BJP)"
  - "Dauparas et al., Science 2022;378(6615):49-56 (PMID:36108050; ProteinMPNN v_48_020)"
  - "Krasnow et al., Nature 2026 (DOI:10.1038/s41586-026-10820-0; PMID:42486980)"
---

# UOX ProteinMPNN Candidate Ranking (comp-051)

**Status:** **`CANDIDATE_RANKING_COMPLETED` · `CANDIDATE_PANEL_NOMINATED` · Biological verdict: `NOT_EVALUATED`.** All nominated sequences are **unvalidated computational hypotheses** generated for matched wet-lab comparison against wild-type *Aspergillus flavus* urate oxidase (`UniProt Q00511`).

**Artifact:** [`wiki/etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking/`](./etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking/) (`analyze.py`, frozen inputs, outputs, and exact-snapshot review receipts).

---

## Question and Decision Boundary

Among homotetramer-symmetric sequence variants sampled by pinned full-backbone `ProteinMPNN` (`dauparas/ProteinMPNN` commit `8907e6671bfbfc92303b5f79c4b5e6ce47cdef57`, `vanilla_model_weights/v_48_020.pt`) at predeclared designable positions of the normalized `1R56` *A. flavus* UOX (`Q00511`) biological homotetramer across three primary `18.0 Å` active-site constraint tiers (`T1..T3`) plus one non-nominating `14.0 Å` sensitivity arm (`T4`), which candidates achieve the lowest paired-order mean negative log-likelihood (`NLL`; lower is more probable under the model) over each tier's designed positions while satisfying protected-position, chain-symmetry, cysteine-exclusion, *cis*-proline, structural-cation (`Na+`), stripped-*N*-acetyl/`295|296`-splice, mutation-burden, and sequence-diversity constraints?

**What this analysis supports:** Nominating `9` cross-tier unique, sequence-diversified `301-aa` mature (`302-aa` precursor) **unvalidated computational hypotheses** (`3` per primary tier `T1..T3`, `35–53` mutations, `82.4%–88.4%` mature identity) for matched wet-lab comparison against wild-type `Q00511`.

**What this analysis does not support:** `ProteinMPNN` negative log-likelihoods are fixed-backbone conditional sequence log-probabilities, **not** thermodynamic folding free energy (`ΔG` / `ΔΔG`), melting temperature (`Tm`), physical thermostability, soluble expression, homotetramer assembly yield, catalytic constants (`kcat`, `Km`), substrate specificity, luminal urate removal, oral dose, `H2O2` scavenging/safety, protease resistance, immunogenicity, or clinical efficacy. No nominated sequence is a "pre-stabilized backbone," and Krasnow et al. (*Nature* 2026, [PMID:42486980](https://pubmed.ncbi.nlm.nih.gov/42486980/), **In Vitro** on monomeric BoNT zinc metalloproteases) does not transfer to obligate homotetrameric cofactor-free UOX without wet-lab measurement.

---

## Frozen Inputs, Structural Normalization, and Controls

- **Target identity & dual numbering:** Verbatim `UniProt Q00511` (`SV=3`, `entryVersion=149`, `302 aa` precursor; `Met1` cleaved; mature chain `PDB_mature 1..301` = `UniProt 2..302`, `UniProt_pos = PDB_mature_pos + 1`; Legoux et al. 1992, [PMID:1339455](https://pubmed.ncbi.nlm.nih.gov/1339455/), **In Vitro**). Preflight guards verified `PDB_mature 137 == Gly` (`Gly137`, preventing the historical `Asn137` misnumbering) and `PDB_mature 254 == Asn` (`Asn254`). Unresolved C-terminal residues `296..301` (`SLKSKL`, containing peroxisomal PTS1 `SKL` at `299..301`) are held at wild type.
- **Apo target backbone (`1R56`):** Biological assembly 1 (`MODEL 1`, chains `A, B, C, D`; `2.30 Å`, deposited `2003-10-09`, Retailleau et al. 2004, [PMID:14993669](https://pubmed.ncbi.nlm.nih.gov/14993669/), **In Vitro**), normalized to the common resolved span `1..295` (`9,431` heavy atoms; `HETATM SAC 1` standard serine heavy atoms converted to `ATOM SER 1`, dropping acetyl cap `C1A/C2A/OAC`, `PEG`, `HOH`, and extra `C:296..299`).
- **Holo active-site & `Na+` reference (`3BJP`):** Biological assembly 1 (`MODEL 1..4`; `1.80 Å`, deposited `2007-12-04`, Gabison et al. 2008, [PMID:18638417](https://pubmed.ncbi.nlm.nih.gov/18638417/), **In Vitro**), containing `56` heavy atoms of native substrate uric acid (`URC`) + dioxygen/water-subsite non-competitive inhibitor cyanide (`CYN`) across the four inter-subunit active sites and `4` structural `HETATM NA 302` ions. Full-tetramer `1,180`-Cα Kabsch superposition onto normalized `1R56` achieved `RMSD = 0.4777 Å` (`< 1.0 Å` bound).
- **Mandatory protected core (`17` positions across `1..295`):** Mature `Ser1`; UniProt active/binding sites (`Lys10, Thr57, Asp58, Phe159, Arg176, Val227, Gln228, Asn254, His256`); all three native cysteines (`Cys35, Cys103, Cys290`, plus `--omit_AAs "CX"` forbidding new cysteines); both crystallographic `CISPEP` prolines (`Pro75`, `Pro284`); structural `Na+`-chelating sidechain `Glu136` (`2.4859 Å` to `NA 302`, `SITE AC1` `[88, 91, 92, 94, 136]`); and `Ser295` (`SITE AC3` `[1, 294, 295]`, `2.7473 Å` to stripped `SAC 1` acetyl cap and `295|296` truncation splice boundary). Primary nominating tiers `T1..T3` (`18.0 Å` pocket) lock `100%` of `SITE AC1` and `<= 4.5 Å` `Na+`-shell positions (`[88, 91, 92, 93, 94, 95, 136]`).
- **Evolutionary conservation (`UniRef50` + `pyfamsa==0.7.0`):** `134` / `178` single-domain `[270..340 aa]` clusters passed local Smith–Waterman paired-residue homology filtering (`score >= 120`, paired coverage `>= 0.80`, identity `>= 0.25`, `q_start <= 25`, `q_end >= 285`) and HSP span trimming (`8` low-score/identity and `36` partial-span clusters excluded), aligned into `617` columns (`100.0%` median non-gap occupancy across `1..295`; `270/295` positions `>= 80%` non-gap; `12/12` N- and C-terminal T-fold anchor register checks `PASSED`).
- **Controls and reproducibility:** `9/9` validator unit checks `PASSED`. Composition-matched shuffled-designable negative controls worsened `designed_nll_tied_mean` by `+2.0993` to `+2.3044` NLL units above WT across all 4 tiers (`>= +0.50` gate). Tied-vs-untied NLL Spearman rank correlation across unique draws was `ρ = 0.982–0.993`. Two independent single-threaded CPU runs (`CPython 3.13.7`, `Darwin arm64`, `torch==2.12.0`, `numpy==2.4.6`, `biotite==1.6.0`, `pyfamsa==0.7.0`) produced byte-for-byte identical SHA-256 hashes across all 6 output files.

---

## Per-Tier Sampling and Paired NLL Summary

Each tier drew `16` homotetramer-tied sequences at each `T ∈ {0.1, 0.2, 0.3}` (`48` draws/tier; `192` total unique sequences across all 4 tiers) and scored WT, shuffled control, and every unique candidate on the same `R = 10` shared tied decoding orders. Designed-position NLLs average over each tier's own designable mask and **are not compared across tiers**.

| Tier | Panel Role | Fixed / Designable (`1..295`) | Unique / `48` Draws | Sampled Mut (`min..max`) | WT Designed NLL (`mean ± SD`) | Shuffled Neg-Ctrl ΔNLL | Pass `1..60` Mut | Pass `ΔNLL < 0` | Primary Nominated Slots | Tied vs Untied `ρ` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `T1_18A_cons30_iface45` | `primary` | `222 / 73` | `48 / 48` | `31..43` | `1.5331 ± 0.0151` | `+2.3044` | `48` | `48` | `3` | `0.988` |
| `T2_18A_cons30_tied` | `primary` | `211 / 84` | `48 / 48` | `35..47` | `1.4990 ± 0.0175` | `+2.1443` | `48` | `48` | `3` | `0.991` |
| `T3_18A_cons60_tied` | `primary` | `192 / 103` | `48 / 48` | `44..59` | `1.4246 ± 0.0134` | `+2.1775` | `48` | `48` | `3` | `0.982` |
| `T4_14A_cons60_tied` | `sensitivity-only` | `153 / 142` | `48 / 48` | `62..85` | `1.4636 ± 0.0098` | `+2.0993` | `0` | `48` | `0` | `0.993` |

---

## Nominated Primary Panel (`9` Unvalidated Computational Hypotheses)

All `9` nominated primary candidates (`T1..T3`) are unique across tiers (pairwise Hamming distance `11..40` mutations), were sampled at `T = 0.1` (`5` candidates) or `T = 0.2` (`4` candidates), and improved designed-position NLL over wild-type `Q00511` in `10/10` paired tied decoding orders. Complete `301-aa` mature sequences, `302-aa` precursor sequences, and dual-numbered (`PDB_mature` and `UniProt Q00511`) mutation lists live in [`outputs/shortlist_panel.json`](./etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking/outputs/shortlist_panel.json) and [`outputs/shortlist_panel.fasta`](./etc/experiments/comp-051-uox-proteinmpnn-candidate-ranking/outputs/shortlist_panel.fasta).

| Candidate ID | Tier | Slot | Sampled `T` | Mutations (`301` aa) | Mature Identity | Designed NLL (`mean ± SD`) | Paired ΔNLL vs WT (`mean ± SD`) | Orders `< WT` | Global NLL (`mean ± SD`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `T1_18A_cons30_iface45__cand_01` | `T1` | `1` | `0.1` | `35` | `88.4%` | `1.0093 ± 0.0247` | `-0.5238 ± 0.0182` | `10/10` | `1.3739 ± 0.0115` |
| `T1_18A_cons30_iface45__cand_02` | `T1` | `2` | `0.1` | `37` | `87.7%` | `1.0173 ± 0.0167` | `-0.5159 ± 0.0127` | `10/10` | `1.3759 ± 0.0096` |
| `T1_18A_cons30_iface45__cand_03` | `T1` | `3` | `0.1` | `36` | `88.0%` | `1.0243 ± 0.0176` | `-0.5089 ± 0.0220` | `10/10` | `1.3776 ± 0.0084` |
| `T2_18A_cons30_tied__cand_01` | `T2` | `1` | `0.1` | `39` | `87.0%` | `0.9944 ± 0.0110` | `-0.5047 ± 0.0161` | `10/10` | `1.3550 ± 0.0122` |
| `T2_18A_cons30_tied__cand_02` | `T2` | `2` | `0.2` | `39` | `87.0%` | `0.9962 ± 0.0144` | `-0.5028 ± 0.0194` | `10/10` | `1.3555 ± 0.0130` |
| `T2_18A_cons30_tied__cand_03` | `T2` | `3` | `0.2` | `37` | `87.7%` | `1.0179 ± 0.0107` | `-0.4811 ± 0.0169` | `10/10` | `1.3617 ± 0.0098` |
| `T3_18A_cons60_tied__cand_01` | `T3` | `1` | `0.2` | `53` | `82.4%` | `0.9928 ± 0.0071` | `-0.4318 ± 0.0139` | `10/10` | `1.3532 ± 0.0071` |
| `T3_18A_cons60_tied__cand_02` | `T3` | `2` | `0.1` | `46` | `84.7%` | `1.0037 ± 0.0136` | `-0.4209 ± 0.0168` | `10/10` | `1.3570 ± 0.0083` |
| `T3_18A_cons60_tied__cand_03` | `T3` | `3` | `0.2` | `44` | `85.4%` | `1.0041 ± 0.0184` | `-0.4205 ± 0.0250` | `10/10` | `1.3572 ± 0.0111` |

---

## Sensitivity Diagnostics and Limitations

- **9-cell selection sensitivity (`max_mutations ∈ {30, 60, 295}` × `min_cluster_hamming ∈ {4, 6, 10}`):**
  - Tightening `max_mutations` to `30` rejects `100%` of sampled sequences (`0/48` across all 4 tiers; minimum sampled mutation count in `T1` is `31`).
  - Across `T1..T3`, the nominated trio `cand_01, cand_02, cand_03` is completely invariant across `max_mutations ∈ {60, 295}` and `min_cluster_hamming ∈ {4, 6, 10}` (`46–48` distinct clusters per tier).
  - Non-nominating sensitivity tier `T4` (`14.0 Å` pocket, `142` designable positions, unlocking `3BJP` `SITE AC1` positions `[88, 92]` and `<= 4.5 Å` `Na+`-shell positions `[88, 92, 95]`) sampled `62..85` mutations (`0/48` passing `<= 60` mutations; `48/48` eligible only when uncapped at `max_mutations = 295`), confirming that `14.0 Å` sampling exceeds the `60`-mutation burden bound in addition to exposing stripped-`Na+` shell residues.
- **Pre-`2021-08-02` `pdb_2021aug02` eligibility:** Preflight verification confirmed `1R56` (`2003-10-09`, `2.30 Å`) and `3BJP` (`2007-12-04`, `1.80 Å`) predate `ProteinMPNN` `v_48_020`'s `2021-08-02` training cutoff, and `89` `Q00511` PDB entries in `Q00511.json` have resolution `<= 3.5 Å` (`>50` deposited prior to `2021-08-02`). `1R56`/`Q00511` is therefore an in-distribution pre-cutoff crystal backbone rather than a held-out fold.
- **Single-model scope:** No orthogonal structure-prediction (`AlphaFold2`/`ESMFold`/`Boltz-2` self-consistency RMSD/pLDDT) or physics-based `ΔΔG` (`FoldX`/`PyRosetta`) filter was applied in `comp-051`.
- **Lexical `UniRef50` boundary:** Unannotated `DUF`/`T-fold` clusters lacking `"urate oxidase"` or `"uricase"` in their UniRef50 cluster name lie outside the REST snapshot.
- **Cross-ISA determinism boundary:** Same-OS/ISA reruns (`Darwin arm64`) are bit-for-bit identical; cross-ISA (`arm64` vs `x86_64`) float32 SIMD rounding (`~10^-7`) can shift NLLs at `~10^-7` and branch boundary `torch.multinomial` draws.

---

## Wet-Lab Falsification Gate

Advancement of any `comp-051` candidate requires matched side-by-side wet-lab comparison against wild-type `Q00511` in the same expression construct, host, and assay ([`protein-engineering-strategy.md`](./protein-engineering-strategy.md)):

1. **Baseline characterization:** Sequence-verified identity, soluble expression titer, oligomeric state (SEC-MALS or native-PAGE confirming intact `~135 kDa` homotetramer without monomer/aggregate shift), specific activity and kinetics (`kcat`, `Km` for urate, `O2` dependence), and stoichiometric `H2O2` generation.
2. **Sequential challenge & reaction-site gates:** Matched retention of active UOX across production/harvest, gastric/intestinal protease challenge, and the physiological topology × oxygen × peroxide and epithelial-safety gates in [validation §1.33](./validation-experiments.md#133-physiological-uox-topology--oxygen--peroxide-factorial) and [§1.36](./validation-experiments.md#136-luminal-urate-antioxidant-loss--uox-h2o2-safety-assay).
3. **Failure rule:** If `comp-051` candidates fail to match or exceed wild-type `Q00511` on soluble homotetramer yield, baseline catalysis, or retained activity after challenge, retire this fixed-backbone `ProteinMPNN` panel for that context; that failure does not retire rational `Q00511` variants (`SB-1`, `BAL-1`, `OPT-1`), alternative parent enzymes (`P78609`, *V. vulnificus*), or other urate-disposal tracks.
