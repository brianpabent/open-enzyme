# COMP-051 — Output Summary

- **Method verdict:** `CANDIDATE_RANKING_COMPLETED`
- **Panel verdict:** `CANDIDATE_PANEL_NOMINATED` (`9` primary tier-slot nominations across `T1..T3`; `9` cross-tier unique 301-aa primary sequences; pairwise Hamming range across unique nominated sequences: `11..40 mutations`; `T4` retained strictly as a non-nominating sensitivity arm)
- **Biological verdict:** `NOT_EVALUATED`
- **Epistemic status:** All sequences in `shortlist_panel.json` / `shortlist_panel.fasta` are **unvalidated computational hypotheses**.

## Structural, Conservation, Pre-Cutoff Eligibility, and Control Diagnostics

- **Target sequence:** UniProt `Q00511` (`302` aa precursor; `301` aa mature `PDB_mature 1..301`; `UniProt = PDB_mature + 1`). Verified `Gly137` (`PDB 137`), `Asn254` (`PDB 254`), crystallographic `CISPEP` prolines `[75, 284]`, `Glu136` coordination to crystallographic `Na+` (`2.4859 Å` across `4` `3BJP` `NA` ions; `SITE AC1` `[88, 91, 92, 94, 136]`), and `Ser295` stripped-*N*-acetyl/`295|296` splice lock (`SITE AC3` `[1, 294, 295]`; stripped `SAC 1` cap distance `2.7473 Å`).
- **Normalized apo backbone:** `1R56` biological assembly 1 (`MODEL 1`, chains `A, B, C, D`), common resolved span `1..295` (`9431` heavy atoms; SHA-256 `419717ca1cb7f183…`); unresolved C-terminus `296..301` (`SLKSKL`, containing PTS1 `SKL`) locked to wild type.
- **Active-site & `Na+` boundary:** `3BJP` (`Q00511` + `URC` + `CYN`, `56` ligand heavy atoms across 4 active sites) aligns to normalized `1R56` across all `1,180` Cα atoms with Kabsch RMSD `0.4777 Å`. Full `<= 4.5 Å` `Na+` shell in `3BJP` is `[88, 91, 92, 93, 94, 95, 136]`; per-tier `Na+`-shell status: `T1_18A_cons30_iface45` (primary): unlocked `<= 4.5 Å` `Na+`-shell = `[]`; `T2_18A_cons30_tied` (primary): unlocked `<= 4.5 Å` `Na+`-shell = `[]`; `T3_18A_cons60_tied` (primary): unlocked `<= 4.5 Å` `Na+`-shell = `[]`; `T4_14A_cons60_tied` (sensitivity-only): unlocked `<= 4.5 Å` `Na+`-shell = `[88, 92, 95]`.
- **UniRef50 + `pyfamsa==0.7.0` conservation MSA:** `134` / `178` full-two-T-fold homolog clusters retained after paired-residue coverage (`>= 0.80`), identity (`>= 0.25`), and N/C span filtering + HSP trimming (`617` MSA columns; resolved `1..295` non-gap occupancy median `100.0%`, min `13.4%`, `270/295` positions `>= 80%` non-gap; `12/12` N- and C-terminal T-fold anchor register checks `PASSED`).
- **Pre-`2021-08-02` `pdb_2021aug02` eligibility & single-model scope:** Preflight-verified `1R56` (`HEADER` `2003-10-09`, `2.30 Å`), `3BJP` (`HEADER` `2007-12-04`, `1.80 Å`), and `89` `Q00511` PDB entries (`<= 3.5 Å`); `1R56`/`Q00511` is a pre-cutoff in-distribution crystal backbone eligible for `pdb_2021aug02`, and COMP-051 applies no orthogonal structure-prediction (`AlphaFold2`/`ESMFold`) or `ΔΔG` self-consistency filter.
- **Controls & candidate uniqueness:** Validator unit checks (`PASSED`, `9/9` checks) and per-tier shuffled-designable negative controls (`PASSED` in all 4 tiers); `192` within-tier unique candidates (`192` cross-tier unique sequences).

## Per-Tier Sampling and Paired Negative-Log-Likelihood Summary

Designed-position NLLs are averaged over each tier's own designable mask (`R = 10` shared tied decoding orders; lower is more probable under `ProteinMPNN` `v_48_020`) and **cannot** be compared across tiers with different designable masks.

| Tier | Panel Role | Fixed / Designable (`1..295`) | Unique / `48` Draws | Sampled Mut (`min..max`) | WT Designed NLL (`mean ± SD`) | Shuffled Neg-Ctrl ΔNLL | Pass `1..60` Mut | Pass `ΔNLL < 0` | Tier-Cluster Eligible | Primary Nominated Slots | Tied vs Untied `ρ` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `T1_18A_cons30_iface45` | `primary` | `222 / 73` | `48 / 48` | `31..43` | `1.5331 ± 0.0151` | `+2.3044` | `48` | `48` | `48` | `3` | `0.988` |
| `T2_18A_cons30_tied` | `primary` | `211 / 84` | `48 / 48` | `35..47` | `1.4990 ± 0.0175` | `+2.1443` | `48` | `48` | `48` | `3` | `0.991` |
| `T3_18A_cons60_tied` | `primary` | `192 / 103` | `48 / 48` | `44..59` | `1.4246 ± 0.0134` | `+2.1775` | `48` | `48` | `48` | `3` | `0.982` |
| `T4_14A_cons60_tied` | `sensitivity-only` | `153 / 142` | `48 / 48` | `62..85` | `1.4636 ± 0.0098` | `+2.0993` | `0` | `48` | `0` | `0` | `0.993` |

## Diversified Per-Tier Nominated Hypotheses (`shortlist_panel.json`)

| Candidate ID | Tier | Slot | Mutations (`301` aa) | Mature Identity | Designed NLL (`mean ± SD`) | Paired ΔNLL vs WT (`mean ± SD`) | Orders `< WT` | Global NLL (`mean ± SD`) | Nominated In Tiers |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `T1_18A_cons30_iface45__cand_01` | `T1_18A_cons30_iface45` | `1` | `35` | `88.4%` | `1.0093 ± 0.0247` | `-0.5238 ± 0.0182` | `10/10` | `1.3739 ± 0.0115` | `T1_18A_cons30_iface45`:#1 |
| `T1_18A_cons30_iface45__cand_02` | `T1_18A_cons30_iface45` | `2` | `37` | `87.7%` | `1.0173 ± 0.0167` | `-0.5159 ± 0.0127` | `10/10` | `1.3759 ± 0.0096` | `T1_18A_cons30_iface45`:#2 |
| `T1_18A_cons30_iface45__cand_03` | `T1_18A_cons30_iface45` | `3` | `36` | `88.0%` | `1.0243 ± 0.0176` | `-0.5089 ± 0.0220` | `10/10` | `1.3776 ± 0.0084` | `T1_18A_cons30_iface45`:#3 |
| `T2_18A_cons30_tied__cand_01` | `T2_18A_cons30_tied` | `1` | `39` | `87.0%` | `0.9944 ± 0.0110` | `-0.5047 ± 0.0161` | `10/10` | `1.3550 ± 0.0122` | `T2_18A_cons30_tied`:#1 |
| `T2_18A_cons30_tied__cand_02` | `T2_18A_cons30_tied` | `2` | `39` | `87.0%` | `0.9962 ± 0.0144` | `-0.5028 ± 0.0194` | `10/10` | `1.3555 ± 0.0130` | `T2_18A_cons30_tied`:#2 |
| `T2_18A_cons30_tied__cand_03` | `T2_18A_cons30_tied` | `3` | `37` | `87.7%` | `1.0179 ± 0.0107` | `-0.4811 ± 0.0169` | `10/10` | `1.3617 ± 0.0098` | `T2_18A_cons30_tied`:#3 |
| `T3_18A_cons60_tied__cand_01` | `T3_18A_cons60_tied` | `1` | `53` | `82.4%` | `0.9928 ± 0.0071` | `-0.4318 ± 0.0139` | `10/10` | `1.3532 ± 0.0071` | `T3_18A_cons60_tied`:#1 |
| `T3_18A_cons60_tied__cand_02` | `T3_18A_cons60_tied` | `2` | `46` | `84.7%` | `1.0037 ± 0.0136` | `-0.4209 ± 0.0168` | `10/10` | `1.3570 ± 0.0083` | `T3_18A_cons60_tied`:#2 |
| `T3_18A_cons60_tied__cand_03` | `T3_18A_cons60_tied` | `3` | `44` | `85.4%` | `1.0041 ± 0.0184` | `-0.4205 ± 0.0250` | `10/10` | `1.3572 ± 0.0111` | `T3_18A_cons60_tied`:#3 |

## 9-Cell Sensitivity Grid Summary (`max_mutations` × `min_cluster_hamming`)

| Tier | `max_mutations` | `min_cluster_hamming = 4` (elig / clust / selected) | `min_cluster_hamming = 6` (elig / clust / selected) | `min_cluster_hamming = 10` (elig / clust / selected) |
|---|---:|---|---|---|
| `T1_18A_cons30_iface45` | `30` | `0` / `0` / `none` | `0` / `0` / `none` | `0` / `0` / `none` |
| `T1_18A_cons30_iface45` | `60` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `46` / `cand_01, cand_02, cand_03` |
| `T1_18A_cons30_iface45` | `295` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `46` / `cand_01, cand_02, cand_03` |
| `T2_18A_cons30_tied` | `30` | `0` / `0` / `none` | `0` / `0` / `none` | `0` / `0` / `none` |
| `T2_18A_cons30_tied` | `60` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` |
| `T2_18A_cons30_tied` | `295` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` |
| `T3_18A_cons60_tied` | `30` | `0` / `0` / `none` | `0` / `0` / `none` | `0` / `0` / `none` |
| `T3_18A_cons60_tied` | `60` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` |
| `T3_18A_cons60_tied` | `295` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` |
| `T4_14A_cons60_tied` | `30` | `0` / `0` / `none` | `0` / `0` / `none` | `0` / `0` / `none` |
| `T4_14A_cons60_tied` | `60` | `0` / `0` / `none` | `0` / `0` / `none` | `0` / `0` / `none` |
| `T4_14A_cons60_tied` | `295` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` | `48` / `48` / `cand_01, cand_02, cand_03` |

## Interpretation Boundary

`ProteinMPNN` negative log-likelihoods are fixed-backbone conditional sequence log-probabilities, not `ΔΔG`, `Tm`, thermodynamic stability, folding, tetramer assembly, expression yield, `kcat`/`Km`, peroxide safety, or protease resistance. Advancement of any nominated candidate requires matched wet-lab comparison against wild-type `Q00511` under identical expression, oligomeric-state, kinetic, peroxide, and challenge assays.
