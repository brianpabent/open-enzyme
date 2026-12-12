# Open Enzyme

**Use red-teaming techniques to identify exploitable weaknesses in gout, and use creative engineering to exploit them.**

Open Enzyme is Phase 0 research and design. It maps gout as a system, creates falsifiable intervention tracks, and runs the cheapest experiments that can kill or redirect them. The intervention is not predetermined. See [Mission and operating principles](wiki/etc/open-enzyme-vision.md).

---

> **Researching a particular gout context?** Start with the [`gout-action-guide.md`](wiki/gout-action-guide.md) research decision guide, which maps contexts to mechanisms, evidence, and falsification gates. It is not a treatment protocol.
>
> **Looking for patient-facing information?** [**gout.care**](https://gout.care) is the patient-friendly companion site.

---

## Status

**Portfolio rule:** No chassis, payload, modality, or production model is the project. Koji is one active engineering track. If it fails, the result should narrow or kill that track and inform the next one. See [koji-track.md](wiki/koji-track.md) and [cross-validation.md](wiki/cross-validation.md).

**Shared versus local assumptions:** [H08 — Gut-Lumen Sink](wiki/hypotheses/H08-gut-lumen-sink-platform-thesis.md) affects oral luminal urate-degradation tracks. [H09 — Community Fermentation Reliability](wiki/hypotheses/H09-community-fermentation-reliability.md) affects one production option within the koji track. Neither is silently treated as a verdict on unrelated exploits.

**Active synthesis queue:** [`synthesis/queue/`](synthesis/queue/) contains unresolved reviewed findings. Closing an item means applying the action and deleting the queue file in the same commit; Git preserves the record. Architecture: [`synthesis/README.md`](synthesis/README.md).

**Wet-lab decision sequence and cheapest next experiments** (current synthesis; cost/ROI ordering applies within ungated work):

**Research-program front door:** [Gout Multihop Research Program](wiki/gout-multihop-research-program.md) connects the system model to computational experiments 044–046 and wet-lab protocols 1.33–1.43.

| # | Experiment | Cost | Weeks | Decides |
|---|---|---|---|---|
| **UOX-0 / MATERIALS** | **Matched UOX configuration build and characterization (§§1.1, 1.2, 1.5; exact external configurations where used)** | TBD | TBD | Supplies sequence-verified, localized, active configurations and matched controls before the physiological screen |
| **UOX-1 / PHYSIOLOGY** | **Configuration-level UOX × oxygen × peroxide (§1.33)** | TBD | TBD | Tests qualified configurations at the terminal-ileal clinical-cohort substrate prior; topology can be nominated only within a controlled host comparison |
| 1 | Quercetin + ursolic acid + carnosine combo on MSU-stimulated macrophages (§1.17) | $1,500 | 4 | Whether to engineer one NLRP3 inhibitor or three |
| **KOJI GATE 1** | **Ward 1995 staged Lf-only → advanced UOX-only → dual-cassette feasibility (§1.9)** | $5,265–8,065 full path | 8–12 | Conditional multi-cassette gate: Stage A can parallel the UOX build/screen; Stage B consumes an exact §1.5-built, §1.33-advanced configuration; Stage C starts only after both single-cassette arms pass |
| **UOX-2 / SAFETY** | **Luminal urate antioxidant-loss × UOX-H₂O₂ (§1.36)** | TBD | TBD | Whether a §1.33-surviving configuration avoids epithelial injury when urate is depleted, including the indomethacin context; no efficacy inference |
| 2 | Carnosine co-expression in *A. oryzae* (§1.24) — optional third cassette | $1,500–2,500 | 4–6 | Whether this track-local carnosine module reaches its titer gate |
| LBP-1 | Engineering-toolkit, commercial-landscape, and FDA-LBP scans — see [`engineered-lbp-chassis.md`](wiki/engineered-lbp-chassis.md) Open Technical Questions | $0 | 1–2 | Whether a candidate organism supports controllable local payload activity and a viable delivery path |
| LBP-2 | LBP track: establish an exact-strain genetic entry point for the organism advanced by LBP-1/current evidence | TBD | TBD | Stable transformation + reporter expression; then choose among unranked configuration tests |
| 1.23-T1 | Androgen × MSU × NLRP3 macrophage screen (§1.23 Tier 1, THP-1) — fills documented literature gap | $5–10K | 6–8 | Whether direct-androgen contribution to gout inflammation exists; gates Tiers 2–3 |
| THY-1 | Thymulin (+Zn²⁺) on MSU-primed **aged** macrophages — mature IL-1β + cleaved caspase-1, young-donor arm — see [`validation-experiments.md §1.44`](wiki/validation-experiments.md#144-thymulin--msu--nlrp3-in-aged-macrophages-thy-1--age-stratified-priming-to-flare-test) / [`thymulin.md`](wiki/thymulin.md) | $5–10K | 6–8 | Whether thymulin's NF-κB priming block translates to reduced crystal-driven IL-1β; graduates thymulin from CP1a extrapolation to gout-validated or kills it as priming-only |
| siRNA-1 | Kidney-tropic conjugate, clinical-landscape, and regulatory scans — see [`sirna-urat1-modality.md`](wiki/sirna-urat1-modality.md) Falsification Program | $0 | 1–2 | Whether any delivery class has credible selective proximal-tubule exposure |
| siRNA-2 | COMP-048 human proximal-tubule delivery-handle screen | $0 | TBD | Whether the frozen human surfaceome contains a selective proximal-tubule surface-expression/topology follow-up candidate; receptor identity, internalization, accessibility, ligand binding, and polarity validation remain downstream |
| TCM-1 | TCM track Phase 2: P2-1 lit scan (Si Miao San family + Smilax glabra + Bai Hu Jia Gui Zhi Tang) — **global multilingual sources by default** (ChiCTR, CNKI/WanFang, J-STAGE) — see [`tcm-modern-rigor-intersection.md`](wiki/tcm-modern-rigor-intersection.md) Open Follow-Ups | $0 | 1–2 | Whether classical TCM gout formulas have credible modern Chinese clinical signal vs. tradition-only |
| TCM-2 | COMP-049 fixed-set evidence qualification (Gate-1 design; not run) | $0 | 1 | Whether five TCM-derived/formula records can preserve source tier, exact tested material, polarity, attribution, exposure, and functional gaps without producing another rank |

See [wiki/validation-experiments.md](wiki/validation-experiments.md) for the full consolidated experiment list.

---

## Core Pathology & Targets

- **[Gout Pathophysiology](wiki/gout-pathophysiology.md)** — System map from purine metabolism through urate crystallization, NLRP3 activation, clinical interventions, and genomics.
- **[Uricase (Urate Oxidase)](wiki/uricase.md)** — Evolutionary loss, established systemic enzyme replacement, candidate luminal and local routes, and the reaction-site gates that separate them.
- **[NLRP3 Inflammasome](wiki/nlrp3-inflammasome.md)** — Seven chokepoints spanning complement priming, inflammasome assembly, cytokine signaling, resolution, and neutrophil recruitment.
- **[Digestive Enzymes & EPI](wiki/digestive-enzymes.md)** — Lipase, protease, and amylase deficits, replacement products, and wild-type koji as one candidate delivery format.
- **[SIBO](wiki/sibo.md)** — Brush-border damage, enzyme loss, NLRP3 involvement, and candidate barrier-repair mechanisms.
- **[Fructose Connection](wiki/fructose-connection.md)** — Fructokinase-driven ATP depletion, purine synthesis, GLUT9 transport, and KHK inhibition as a research target.
- **[Androgen-Urate Axis](wiki/androgen-urate-axis.md)** — Evidence and open questions linking sex hormones, URAT1, ABCG2, SHBG, and urate handling.
- **[PRPS / Purine Biosynthesis Chokepoint](wiki/prps-purine-biosynthesis-chokepoint.md)** — PRPS as a production-side chokepoint distinct from urate transport and xanthine-oxidase catabolism.
- **[Gout Genetic Variants — Unified Index](wiki/gout-genetic-variants.md)** — Cascade-stratified catalog of gout variants spanning transport, purine production, inflammation, pharmacogenetics, and comorbidity.
- **[Mechanical Flare Triggers — Open Questions](wiki/mechanical-flare-triggers.md)** — Competing mechanical and metabolic explanations for conversion of subclinical MSU crystal beds into inflammatory flares.
- **[Genotype-Informed Supplement Quantification Workflow](wiki/genotype-informed-supplement-workflow.md)** — Genotype-stratified research workflow with separate production, exposure, mechanism, and biomarker gates.

## Engineered Organisms & Platforms

- **[Saccharomyces cerevisiae](wiki/saccharomyces-cerevisiae.md)** — Candidate UOX chassis with direct active-expression evidence, matched build options, and unresolved reaction-site and safety gates.
- **[Aspergillus oryzae](wiki/aspergillus-oryzae.md)** — Koji biology, native products, transformation methods, and limits as a candidate expression chassis.
- **[Koji Multi-Payload Strain Hypothesis](wiki/koji-endgame-strain.md)** — Falsifiable multi-cassette koji configuration gated by single- and dual-cassette expression tests.
- **[Chaperone-Orthogonal Cassette Stacking](wiki/chaperone-orthogonal-stacking.md)** — Framework for testing whether payloads compete for or partition across fungal folding and secretion machinery.
- **[Engineered LBP Chassis](wiki/engineered-lbp-chassis.md)** — Independent local-delivery track using engineered colonic residents; direct Q141K rescue remains unvalidated.
- **[Duckweed Edible Biomanufacturing Chassis](wiki/duckweed-aquatic-chassis.md)** — Oral factory-and-delivery hypothesis for uricase and native urate-active flavonoids, gated by active enzyme yield, GI survival, exposure, and food-grade cultivation.
- **[siRNA / URAT1 Modality](wiki/sirna-urat1-modality.md)** — Sequence-specific URAT1 knockdown track gated by kidney-tropic delivery chemistry.
- **[TCM × Modern Rigor — Discovery-Engine Lens](wiki/tcm-modern-rigor-intersection.md)** — Multilingual discovery track that maps traditional formulas and species to modern gout chokepoints and falsification gates.
- **[Medicinal Mushroom Native-Compound Sources](wiki/medicinal-mushroom-complement-track.md)** — Fungal compounds and extracts evaluated by gout mechanism, preparation identity, exposure, immune direction, and falsification gate.
- **[Medicinal Mushroom Compound × Chokepoint Mapping (comp-014)](wiki/medicinal-mushroom-compound-mapping-computational.md)** — Invalidated prior; useful fungal-mechanism leads now live on independently sourced owner pages.
- **[Medicinal Mushroom Extract Characterization SOPs](wiki/medicinal-mushroom-extract-sops.md)** — Planned fractionation, quantification, functional-readout, and strain-authentication methods.
- **[Compounding Pharmacy Track](wiki/compounding-pharmacy-track.md)** — Formulation-and-delivery track for suitable off-patent small molecules, separate from biologic chassis work.
- **[Ward 1995 §1.9 Lab Access — Global Landscape](operations/ward-1995-lab-access.md)** — Candidate laboratories for the staged lactoferrin-only, UOX-only, and dual-cassette feasibility tests.
- **[Open Source Platform](wiki/etc/open-source-platform.md)** — GitHub strain library vision; software analogy; no patents; community validation; forkable strains

## Delivery & Barrier Biology

- **[Gut-Lumen Sink](wiki/gut-lumen-sink.md)** — Hypothesis that luminal UOX can consume transporter-delivered urate without the enzyme entering blood; human effect size, dose, topology, and safety remain open.
- **[ABCG2 Modulators](wiki/abcg2-modulators.md)** — Induction, inhibition, and Q141K-rescue hypotheses for the intestinal urate-export pathway.
- **[Blood Barrier](wiki/blood-barrier.md)** — Decision layer for matching a payload to luminal, local-tissue, or systemic exposure without presuming one route wins.

## Gene Therapy

- **[CRISPR Uricase](wiki/crispr-uricase.md)** — An ancestral UOX construct lowered intracellular urate in edited human hepatocyte cultures; in-vivo delivery, durability, reaction safety, and circulating-urate effects remain untested.

## Peptides & Compounds

- **[BPC-157](wiki/bpc-157.md)** — Adjacent repair and gut-barrier lead; no direct MSU, gout, NLRP3, or qualified-route evidence in the reviewed packet.
- **[KPV Tripeptide](wiki/kpv-peptide.md)** — α-MSH fragment with PepT1/NF-κB evidence and a direct, unresolved gout-priming conjecture.
- **[Thymulin](wiki/thymulin.md)** — Zinc-dependent thymic nonapeptide; CP1a NF-κB priming inhibition proven in aged macrophages + human PBMCs (Kanemaru 2026 *Nat Commun*), age-dependent; untested against MSU/crystal (priming only).
- **[Apelin-13](wiki/apelin-13.md)** — Exact-form-sensitive APLNR/APJ agonist with one hyperuricemic-rat/uric-acid adipocyte study and separate non-gout NLRP3 evidence; no MSU or gout experiment.
- **[BHB / Ketones](wiki/bhb-ketones.md)** — Urate-crystal-relevant potassium-efflux and ASC evidence, with the net urate-handling question unresolved.
- **[Oridonin](wiki/oridonin.md)** — Natural NLRP3 inhibitor; covalent NACHT domain Cys279 binding; traditional medicine origin
- **[Disulfiram](wiki/disulfiram.md)** — Gasdermin D blocker (Antabuse); repurposed drug; CP6b in v1.2 NLRP3 map
- **[Colchicine](wiki/colchicine.md)** — CP2/CP3 inflammasome effects, gout and cardiovascular evidence, and the narrow therapeutic and interaction window.
- **[EGCG](wiki/egcg.md)** — Green tea catechin; 20S proteasome 86 nM (ChEMBL); unifies CP1a (IκBα) + CP4 (caspase-1) + CP5 (IL-1β) via single mechanism
- **[Theaflavins](wiki/theaflavins.md)** — Black-tea polyphenols with animal evidence across inflammasome assembly and renal urate transport.
- **[Houttuynia cordata polysaccharides](wiki/houttuynia-cordata.md)** — Exact-material CP0 complement and CP1 macrophage hypotheses with likely intestinal delivery, structure-dependent directionality, and separate falsification gates.
- **[Lactoferrin](wiki/lactoferrin.md)** — Exact-material inflammatory and pyroptosis hypotheses, separate gut and joint exposure gates, and fungal production precedents that do not establish solid-state koji performance or gout activity
- **[Zileuton](wiki/zileuton.md)** — FDA-approved asthma 5-LOX inhibitor with direct CP6a target engagement, liver-monitoring constraints, and no gout efficacy trial.

## Strategy & Practice

- **[Gout Action Guide](wiki/gout-action-guide.md)** — Situation-first research decision guide mapping contexts to mechanisms, evidence, and falsification gates; not a treatment protocol.
- **[Gout Clinical Evidence and Pipeline Refresh](wiki/gout-clinical-pipeline.md)** — Selected exact clinical precedents plus the reproducible protocol for time-sensitive status claims.
- **[Supplements Stack](wiki/supplements-stack.md)** — Compound catalog covering mechanisms, exposures, contraindications, interactions, and stack-level antagonisms.
- **[Purine-Degrading Bacteria (PDB)](wiki/purine-degrading-bacteria.md)** — anaerobic microbial urate disposal with engineered-EcN animal precedent. Terminal products are organism-specific: full-pathway anaerobes have isotope-resolved acetate/butyrate evidence, but CBT2.0 carbon fate is unresolved. Any downstream SCFA/ABCG2/NLRP3 benefit is therefore conditional, not part of the demonstrated CBT2.0 result.
- **[Gout Kill Chain — Target-First Delivery](wiki/gout-kill-chain-delivery-routes.md)** — Compartment and exposure gates for each causal node; no route transfers between products by default.
- **[GSDMD Pore Self-Delivery Paradox](wiki/gsdmd-pore-delivery-paradox.md)** — Hypothesis that GSDMD pores could admit normally impermeant inhibitors, with timing and selectivity unresolved.
- **[Complement C5a in Gout](wiki/complement-c5a-gout.md)** — Evidence that MSU activates complement and that C5a can prime NLRP3, with direct and upstream intervention hypotheses.
- **[TNFSF14 / LIGHT in Gout](wiki/tnfsf14-gout-target.md)** — CP1a: Second-highest gout-flare biomarker; LIGHT amplifies NF-κB; EGCG and DHA as natural moderators; CERC-002 mAb precedent
- **[SPM Resolution Pathway](wiki/spm-resolution-pathway.md)** — Exact RvD1 and MaR1 MSU animal evidence, adjacent RvD2 evidence, and a separate precursor-conversion hypothesis.
- **[Self-Experiment Protocol](wiki/self-experiment-protocol.md)** — N-of-1 monitoring framework with biomarker, diary, attribution, and halt-criteria controls.
- **[Enzyme Quantification Protocol](wiki/enzyme-quantification-protocol.md)** — Tiered assays for amylase, protease, and lipase activity from kitchen-scale through outsourced testing.
- **[Butyrate Measurement Audit](wiki/tier-2-butyrate-assay-audit-computational.md)** — Matrix-specific culture-supernatant and stool measurement options, their evidence boundaries, and the paired reference-method gates required before use.
- **[Medicinal Mushroom Extract SOPs](wiki/medicinal-mushroom-extract-sops.md)** — Planned characterization methods for mushroom extracts, active compounds, functional readouts, and strain identity.
- **[Open Questions](wiki/open-questions.md)** — Cross-wiki index of unresolved scientific questions organized by chokepoint and mechanism.
- **[Modality × Target Matrix](wiki/modality-chokepoint-matrix.md)** — Crosses intervention modalities with anatomical and cellular targets to expose underexplored combinations.
- **[Delivery Route × Product Class Matrix](wiki/delivery-route-matrix.md)** — Exact-product exposure and safety gates across enteral, systemic, and local routes.
- **[Chassis-Pending Interventions](wiki/chassis-pending-interventions.md)** — Interventions that hit gout chokepoints but still have an open engineering, delivery, or production question. Chassis selection follows exploit selection; it does not define project scope.
- **[Carnosine](wiki/carnosine.md)** — Dual-phenotype (hyperuricemia + NLRP3) in rats; unique in the stack for addressing both UA and inflammation in a single compound
- **[ChEMBL Cross-Check](wiki/etc/chembl-cross-check.md)** — Standing cross-reference of candidate compounds against curated bioactivity records.
- **[Cannabinoids & Terpenes](wiki/cannabinoids-terpenes.md)** — Exact-material MSU and adjacent inflammasome leads, kept separate until a matched assay supports comparison.
- **[Validation Experiments](wiki/validation-experiments.md)** — Proposed in vitro, animal, observational, and human-method studies with explicit decision gates.
- **[Bio-AI Tools](wiki/etc/bio-ai-tools.md)** — Protein-design, docking, omics, and literature tools mapped to Open Enzyme research workflows.
- **[Paperclip (GXL)](wiki/etc/paperclip-deep-dive.md)** — Literature-search tool whose synthesis output requires primary-source verification before use.
- **[Manual Literature Mining Protocol](wiki/etc/manual-literature-mining.md)** — Primary-source verification discipline for literature search, extraction, translation, and citation.
- **[Linter Design (Falsification + Document Lint)](wiki/linter-design.md)** — Architecture for document-quality checks and hypothesis-specific falsification review.
- **[Autonomous AI Screening Methodology](wiki/etc/autonomous-screening-methodology.md)** — Search-space, calibrated multi-metric evaluation, provenance-bound property tables, verification, and human-handoff lessons from autonomous screening systems.
- **[Hypotheses Index](wiki/hypotheses/README.md)** — Falsification cards for committed claims, their evidence, kill criteria, and open tests.
- **[Computational Experiments](wiki/computational-experiments.md)** — Tracking index for current and invalidated COMPs, with verdicts and supersession state.
- **[Legacy Upstream-Complement Inventory (comp-020)](wiki/upstream-complement-verification-rerun-computational.md)** — **QUARANTINED:** literature provenance only; no computational verdict, qualified hit set, potency rank, ChEMBL coverage rate, or exhaustive-absence authority.
- **[Cordycepin cns1+cns2 Route (comp-023)](wiki/cordycepin-cassette-burden-computational.md)** — Invalidated FBA; Jeennor's direct *A. oryzae* production evidence and an unranked ER-orthogonality conjecture survive independently.
- **[Disulfiram Dose Modeling (comp-027)](wiki/disulfiram-dose-modeling-computational.md)** — **Hypothesis generator:** one boundary-dependent GREEN point does not establish a dose window.
- **[Dual-Chassis EcN PDB + Uricase (comp-031)](wiki/dual-chassis-ecn-pdb-uricase-computational.md)** — **INVALIDATED:** no efficacy, competition, additivity, genotype, or topology conclusion survives.
- **[Inhaled mRNA-IL-1RA Pulse Therapy (comp-033)](wiki/inhaled-mrna-il1ra-pulse-computational.md)** — **RED:** modeled single-dose exposure reaches 2% of the anakinra benchmark.
- **[Repeat-Dose Inhaled mRNA-IL-1RA PK/PD (comp-036)](wiki/repeat-dose-inhaled-mrna-il1ra-pkpd-computational.md)** — **YELLOW:** partial receptor occupancy remains gated by translation efficiency and binding affinity.
- **[Lactoferrin Inter-Lobe Linker Redesign (comp-034)](wiki/lactoferrin-linker-redesign-computational.md)** — Invalidated ranking; the connector remains an engineering conjecture only if WT experiments identify a reproducible linker-associated failure.
- **[Intra-Articular Uricase H₂O₂ Reaction-Diffusion (comp-035)](wiki/intra-articular-uricase-h2o2-reaction-diffusion-computational.md)** — **Phase-0 prior, not decision-grade:** modeled catalase control still requires Amplex Red and §§1.33/1.36 validation.
- **[Combined CP0 Scenario (comp-029)](wiki/combined-cp0-systems-model-computational.md)** — Independent single-arm evidence preserves a two-node complement conjecture; the retired arithmetic establishes nothing, and a matched singleton/combination assay is the gate.
- **[C1-INH EcN-Luminal Protease/Glycosylation Proxy (comp-037)](wiki/c1-inh-protease-stability-ecn-computational.md)** — The proxy supplies no protease or glycosylation verdict; folding, luminal stability, kinetic competition, and retained inhibition remain empirical gates.
- **[CFH-Dependence Hypotheses for Upstream-CP0 Candidates](wiki/cfh-mechanism-dissociation-cp0-candidates.md)** — Four candidate-specific literature-grounded conjectures; exact-material CFH depletion/restoration testing is required before claiming CFH independence or a genotype-response direction.
- **[KPV GSDMD Pore Influx (comp-042)](wiki/kpv-gsdmd-pore-influx-computational.md)** — **YELLOW-A2-unresolved:** modeled A1 states are intra-articular GREEN, subcutaneous YELLOW, and oral RED against an extracellular cell-assay proxy; favorable pore-only A2 heuristic cases do not establish total-cell selectivity, and the matched PepT1/healthy-cell baseline remains unmeasured.
- **[DAF+Lactoferrin EcN Folding Question (comp-043)](wiki/daf-lactoferrin-ecn-folding-feasibility-computational.md)** — Invalidated arbitrary-score model; exact-configuration folding and retained function determine whether an EcN route advances.
- **[Gut-Lumen Uricase Physiological-Regime Audit (comp-044)](wiki/gut-lumen-uricase-physiologic-regime-computational.md)** — COMP-019's unconditional flat-dose classification is not robust to COMP-044's tested substrate-occupancy and finite-window diagnostics. The audit supplies no replacement dose, ΔSUA, genotype order, regime, efficacy model, topology/chassis, production target, or safety conclusion.
- **[Luminal UOX Conditional Capacity and Measurement Identifiability (comp-050)](wiki/luminal-uox-break-even-identifiability-computational.md)** — Exact method map showing why urate concentration alone cannot identify UOX removal and which qualified product, capacity, source, and boundary-fate observations are required; the biological regime remains unevaluated.
- **[UOX ProteinMPNN Candidate Ranking (comp-051)](wiki/uox-proteinmpnn-candidate-ranking-computational.md)** — Homotetramer-tied `ProteinMPNN` (`v_48_020`) ranking on `1R56` `Q00511` nominating `9` unvalidated multi-mutation sequence hypotheses (`35–53` mutations) across `18.0 Å` active-site/`Na+`-locked tiers; biological verdict `NOT_EVALUATED`.
- **[Uricase Topology × Oxygen × Peroxide (comp-045)](wiki/uricase-topology-oxygen-peroxide-design-computational.md)** — **Design only:** schema-3 blocked candidate layout; no biological result, powered run count, or topology ranking.
- **[Staged Purine Sink Mass Balance (comp-046)](wiki/staged-purine-sink-mass-balance-computational.md)** — Two separate conditional models; neither grid is probabilistic or establishes joint efficacy.
- **[ABCG2 Q141K Chaperone Re-screen (comp-047)](wiki/abcg2-q141k-chaperone-rescreen-computational.md)** — **INCONCLUSIVE:** this static docking setup yields no defensible ranking; rosuvastatin is excluded and vorinostat is one marginal row, not a docking-backed wet-lab priority.
- **[Cassette Compatibility — Dual-Cassette Koji Configuration (comp-010)](wiki/cassette-compatibility-computational.md)** — **Invalidated model:** exact junction processing, trafficking, expression, and retained function require direct measurement.
- **[C. utilis Uricase Cassette Compatibility (comp-011)](wiki/c-utilis-uricase-cassette-compatibility-computational.md)** — **Invalidated model:** wild type and the patent-mutation proxy remain distinct empirical construct questions.
- **[Retired Uricase Cassette Ranking (comp-022)](wiki/uricase-cassette-ranking-computational.md)** — Invalidated composite ranking; the historical 43,200-row inventory preserves unranked construct factors for matched empirical testing.
- **[TCM Gout Compound Triage (comp-013)](wiki/tcm-gout-compound-triage-computational.md)** — Invalidated, non-runnable tombstone. The nine names survive only as an unranked historical search list; COMP-049 is a pre-run mixed-source evidence-qualification design and has not produced results.
- **[Medicinal Mushroom Compound Mapping (comp-014)](wiki/medicinal-mushroom-compound-mapping-computational.md)** — Hash-bound tombstone and research rebuild; the retired rows, ranks, and production conclusions have no current authority.
- **[DAF/CD55 SCR1-4 Truncated Protease Proxy (comp-012)](wiki/daf-cd55-scr14-truncated-computational.md)** — The LOW label is invalid because the model used pLDDT confidence as accessibility; stalk truncation remains a testable design and empirical protease risk is unresolved.
- **[DAF SCR1-4 Cassette Configuration (comp-030)](wiki/daf-cd55-scr14-cassette-ranking-computational.md)** — Invalidated ranking; direct secretion and GlaA-KEX2 remain unranked configurations for a matched expression, processing, native-fold, secretion, and function test.
- **[Uricase Protease-Site Proxy (comp-001)](wiki/uricase-protease-stability-computational.md)** — Adjacent-pair matches to three unverified legacy filters plus AlphaFold pLDDT supply a fixed-input inventory; they do not establish cleavage specificity, solvent exposure, protease survival, retained activity, or fermentation performance. The shio-koji assay remains the gate.
- **[Lactoferrin Protease Proxy (comp-005)](wiki/lactoferrin-protease-stability-computational.md)** — Invalid pLDDT-as-accessibility model; it supplies no cleavage-region priority, and untargeted fragment mapping plus retained function in §1.10 remain decisive.
- **[Retired DAF/CD55 Protease Proxy (comp-006)](wiki/daf-cd55-protease-stability-computational.md)** — The HIGH label is an invalid pLDDT-accessibility proxy and the score does not discriminate the tested sequence scopes; the Ser/Thr-rich stalk remains a testable engineering liability, not a demonstrated degradation site.
- **[Food-Associated HDAC-Directed Candidate Screen (comp-007)](wiki/food-grade-hdaci-screen-computational.md)** — **Invalidated ranking:** seven materials remain an unranked evidence inventory; direct Q141K trafficking, ABCG2-attributed urate flux, epithelial exposure, and safety decide advancement.
- **[Supplement–ABCG2 Assay-Evidence Audit (comp-004)](wiki/supplement-abcg2-antagonism-computational.md)** — Quantitative occupancy/risk verdict invalid; three cited interaction records route quercetin, curcumin, and EGCG to direct intestinal ABCG2-attributed urate-flux testing.

## Practitioner Toolkit

How a single researcher (institutional or independent) works rigorously at kitchen-table or personal scale. Three-tier structure under [`practitioner-toolkit.md`](wiki/etc/practitioner-toolkit.md) umbrella.

**Self-Experiments (n=1):**
- **[Self-Experiment Protocol](wiki/self-experiment-protocol.md)** — Brian's biomarker monitoring framework: blood panels, 16S stool, daily diary, red-flag halt criteria; specialty biomarkers (C3/C4/CH50/C5a CP0; urinary LTE4 CP6a)
- **[Personal Genome Protocol](wiki/personal-genome-protocol.md)** — Pharmacogenomic query design, privacy tradeoffs, and strain-QC uses for small-scale sequencing.
- **PERT-timing self-experiment (in progress)** — Documented inline in [`digestive-enzyme-optimization.md`](wiki/digestive-enzyme-optimization.md).

**DIY Capability Builds:**
- **[Koji Home Fermentation](wiki/koji-home-fermentation.md)** — wild-type small-batch protocol (koji-kin → koji rice → shio-koji / amazake); pre-engineering baseline + n=1 trial bed for EPI co-target
- **[Enzyme Quantification Protocol](wiki/enzyme-quantification-protocol.md)** — tiered methods (kitchen → smartphone colorimetry → community-college bench → outsourced contract assay)
- **Low-Cost Liquid-Handling Automation / Picolab Prior Art** — Small-scale infrastructure for repeatable serial dilution and colorimetric assay setup; see [`practitioner-toolkit.md`](wiki/etc/practitioner-toolkit.md) and [`quantification-ladder.md`](wiki/quantification-ladder.md).
- Sequencing capability (sub-bucket of Personal Genome Protocol) — MinION + Dorado + Flye / Clair3 pipeline

**Rigor Disciplines (cross-cutting; pages live in topical homes, listed in Strategy & Practice above):**
- [`manual-literature-mining.md`](wiki/etc/manual-literature-mining.md) — five-rule LLM literature discipline
- [`chembl-cross-check.md`](wiki/etc/chembl-cross-check.md) — quarterly bioactivity cross-reference
- [`linter-design.md`](wiki/linter-design.md) — falsification + document lint architecture
- [`autonomous-screening-methodology.md`](wiki/etc/autonomous-screening-methodology.md) — ClockBase Agent prior-art methodology for comp-NNN
- [`tcm-modern-rigor-intersection.md`](wiki/tcm-modern-rigor-intersection.md) — six-rule traditional-medicine evidence-leveling
- [`quantification-ladder.md`](wiki/quantification-ladder.md) — Four-tier framework from kitchen measurement through outsourced assays.
- [`cross-validation.md`](wiki/cross-validation.md) — thesis stress-test discipline

## Team

- **[Team](wiki/etc/team.md)** — Current team, open collaborator roles, and linked laboratory-access paths.

---

## Primary Research (long-form)

Long-form research documents supporting the concept pages above.

- **[Open Enzyme Vision](wiki/etc/open-enzyme-vision.md)** — North Star: problem statement, insight, platform vision
- **[Enzyme Deficit Deep Dive](wiki/enzyme-deficit-deep-dive.md)** — Epidemiology and clinical burden of enzyme deficiencies
- **[Gout Causal System and Exploit Surface](wiki/gout-deep-dive.md)** — Compact map from urate production through crystals, inflammation, resolution, delivery, and falsification gates.
- **[Engineered Yeast UOX Research Plan](wiki/engineered-yeast-uricase-proposal.md)** — Matched yeast builds, reaction-site measurements, safety gates, and stop rules.
- **[Engineered Koji UOX Plan](wiki/engineered-koji-protocol.md)** — Matched *A. oryzae* builds, process measurements, and falsification gates; no chassis or product precommitment.
- **[NLRP3 Exploit Map](wiki/nlrp3-exploit-map.md)** — NLRP3 inhibition strategies (oridonin, disulfiram, peptides)
- **[Systemic UOX Delivery Attack Surface](wiki/blood-barrier-exploits.md)** — Route-specific hypotheses and gates for recovering active UOX in blood or a defined tissue compartment; evidence does not transfer from the luminal route.
- **[AI Bio Tools Playbook](wiki/etc/ai-bio-tools-playbook.md)** — Computational strain design, optimization, and tool access (includes Codex Life Sciences plugin setup and Hugging Science triage for open datasets/models)
- **[Ginkgo Cloud Lab Evaluation](wiki/ginkgo-cloud-lab-evaluation.md)** — Evaluation of cell-free and strain-engineering services against specific wet-lab gates.
- **[Peptide Gout Addendum](wiki/peptide-gout-addendum.md)** — BPC-157, KPV, immunomodulatory peptides

---

## Cross-Analysis & Synthesis

- **[Synthesis queue](synthesis/README.md)** — Unresolved reviewed connections, contradictions, and proposed experiments.

### Engineering & Design (deep dives)

Detailed technical analyses for the uricase, yeast, and koji engineering tracks.

**Uricase / *S. cerevisiae* track:**
- **[Uricase Variant Selection](wiki/uricase-variant-selection.md)** — Matched candidate screen in which sequence, topology, reaction site, and process are interacting variables; no universal parent-enzyme ranking.
- **[GI Survival Prediction](wiki/gi-survival-prediction.md)** — Empirical gate for activity retained across processing, gastric/intestinal transit, topology, and formulation; no validated survival fraction or oral dose.
- **[Protein Engineering Strategy](wiki/protein-engineering-strategy.md)** — Matched wild-type, single-change, and combination screen for retained active UOX; no predicted survival or dose.
- **[Yeast UOX Expression Cassette](wiki/codon-optimization-expression-cassette.md)** — Sequence-controlled build matrix; expression and topology remain measured gates.

**Koji / *A. oryzae* track:**
- **[Koji UOX Construct Screen](wiki/koji-construct-design.md)** — Matched intracellular, secreted, displayed, and cell-free configurations; no preselected winner.
- **[Digestive Enzyme Optimization](wiki/digestive-enzyme-optimization.md)** — Koji enzyme-production benchmarks, substrate choices, engineering targets, and an uncontrolled PERT-timing observation.
- **[Koji Home Fermentation](wiki/koji-home-fermentation.md)** — Separate wild-type small-batch process; engineered-strain work requires controlled containment and release criteria.

**Compound screening:**
- **[NLRP3 Inhibitor Screen](wiki/nlrp3-inhibitor-screen.md)** — Candidate comparison by gout-relevant mechanism, evidence, exposure, safety, and discriminating experiments; production routes are considered only when biologically relevant.

**Cross-platform:**
- **[Cross-Validation (Thesis Stress Test)](wiki/cross-validation.md)** — Portfolio-level stress tests and scope boundaries across independently falsifiable tracks; current evidence lives in the linked source pages.

---

## Cross-Domain Relationships

**Luminal UOX dependency:** candidate sequence and chassis → verified active construct → physiological topology × oxygen × peroxide test (§1.33) → urate-antioxidant-loss and epithelial-safety test (§1.36) → later compartmental and translational work. Expression, protein mass, or a favorable high-substrate assay cannot skip those gates.

**Other UOX routes:** local-tissue and systemic delivery have separate active-enzyme, peroxide, PK, immunogenicity, and tissue-safety gates. A result from the luminal route does not validate or invalidate those routes.

**Portfolio boundary:** urate production, renal and intestinal transport, inflammatory signaling, local delivery, and other disposal mechanisms remain independent exploit surfaces. A failed UOX sequence, topology, chassis, or route narrows only the claim it tested.

---

## Reference & Conventions

- **`wiki/`** — Living research documents written in markdown with standard links (`[text](./path.md)`).
- **`logs/`** — Compact automation state.
- **[Model and role settings](scripts/model-settings.md)** — Verified model IDs, prices, capabilities, role budgets and offline checks for automation and manual CLI callers.
- **`reference/`** — Read-only published papers, external reports, vendor data, and generated source material.
- **Evidence levels** on every claim: `Clinical Trial`, `Animal Model`, `In Vitro`, or `Mechanistic Extrapolation`.
- **Research Conjecture** is not an evidence level. It marks a grounded but untested connection, separates sourced premises from the novel leap, and names the observation that could advance or kill it.
- **Inline provenance** on factual claims: `(source: <filename>)`.
- **Git is the revision history** — no inline changelogs; use `git log -p <file>` to see what changed.
