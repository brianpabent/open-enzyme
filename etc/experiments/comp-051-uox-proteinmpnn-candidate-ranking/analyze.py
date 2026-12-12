#!/usr/bin/env python3
"""COMP-051 — ProteinMPNN candidate generation and negative-log-likelihood ranking for A. flavus UOX.

Lifecycle rule:
  - Execute only after Gate 1 (`reviews/pre-run.md`) records `PRE_RUN_GATE: GO`
    bound to the exact `reviews/pre-run.manifest.json` SHA-256.
  - Interpret or propagate outputs only after Gate 2 (`reviews/post-run.md`)
    records `ACTION_REQUIRED: no`.
"""

from __future__ import annotations

import copy
import csv
import datetime
import gzip
import hashlib
import itertools
import json
import math
import platform
import random
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
INPUTS_DIR = HERE / "inputs"
OUTPUTS_DIR = HERE / "outputs"
RUNTIME_INPUTS_DIR = HERE / ".comp-runtime-env" / "inputs"

SOURCE_MANIFEST_PATH = INPUTS_DIR / "source-manifest.json"
DESIGN_RULES_PATH = INPUTS_DIR / "design-rules.json"
Q00511_FASTA_PATH = INPUTS_DIR / "Q00511.fasta"
Q00511_JSON_PATH = INPUTS_DIR / "Q00511.json"
UNIREF50_FASTA_PATH = INPUTS_DIR / "uniref50_uox_2026_04.fasta"

THREE_TO_ONE = {
    "ALA": "A", "CYS": "C", "ASP": "D", "GLU": "E", "PHE": "F",
    "GLY": "G", "HIS": "H", "ILE": "I", "LYS": "K", "LEU": "L",
    "MET": "M", "ASN": "N", "PRO": "P", "GLN": "Q", "ARG": "R",
    "SER": "S", "THR": "T", "VAL": "V", "TRP": "W", "TYR": "Y",
}
STANDARD_AAS = "".join(sorted(THREE_TO_ONE.values()))
MPNN_ALPHABET = "ACDEFGHIKLMNPQRSTVWYX"
MPNN_AA_TO_IDX = {aa: idx for idx, aa in enumerate(MPNN_ALPHABET)}

FORBIDDEN_INFERENCES = [
    "thermodynamic_folding_free_energy_deltaG_or_deltaDeltaG",
    "melting_temperature_Tm_or_physical_thermostability",
    "soluble_expression_or_homotetramer_assembly_yield",
    "catalytic_activity_kcat_Km_or_substrate_specificity",
    "physiological_luminal_urate_oxidation_rate_or_dose",
    "hydrogen_peroxide_safety_or_catalase_sufficiency",
    "gastrointestinal_or_fermentation_protease_resistance",
    "mutational_robustness_or_directed_evolution_superiority_without_wet_lab_measurement",
    "clinical_immunogenicity_safety_or_serum_urate_efficacy",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk_bytes: int = 1048576) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_bytes), b""):
            digest.update(chunk)
    return digest.hexdigest()


def derive_seed(base_seed: int, label: str) -> int:
    raw = f"{base_seed}:{label}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % (2**31 - 1)


def write_failure_outputs(stage: str, error_type: str, message: str, rules_sha: str, manifest_sha: str) -> int:
    """Write ONLY failure-branch outputs (`results.json` and `summary.md`) on method/preflight failure."""
    if OUTPUTS_DIR.exists():
        for child in OUTPUTS_DIR.iterdir():
            if child.is_file():
                child.unlink()
    else:
        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    payload = {
        "schema_version": 1,
        "experiment_id": "comp-051",
        "method_verdict": "METHOD_FAILURE",
        "panel_verdict": "NOT_EVALUATED",
        "failure_stage": stage,
        "failure_type": error_type,
        "failure_message": message,
        "biological_verdict": "NOT_EVALUATED",
        "design_rules_sha256": rules_sha,
        "source_manifest_sha256": manifest_sha,
        "nominated_shortlist_count": 0,
        "forbidden_inferences": FORBIDDEN_INFERENCES,
    }
    (OUTPUTS_DIR / "results.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    summary = (
        "# COMP-051 — Method Failure Receipt\n\n"
        f"- **Method verdict:** `METHOD_FAILURE` (`{stage}`)\n"
        f"- **Error:** `{error_type}: {message}`\n"
        "- **Biological verdict:** `NOT_EVALUATED`\n\n"
        "No candidate sequences or rankings were promoted. Resolve the failed preflight or control "
        "check and re-enter Gate 1 if any design file changes.\n"
    )
    (OUTPUTS_DIR / "summary.md").write_text(summary, encoding="utf-8")
    print(f"COMP-051 METHOD_FAILURE ({stage}): {error_type}: {message}", file=sys.stderr)
    return 2


def verify_runtime_and_sources(
    rules: dict[str, Any], manifest: dict[str, Any]
) -> dict[str, Any]:
    import biotite
    import numpy as np
    import pyfamsa
    import torch

    req_py = [int(x) for x in rules["runtime"]["required_python_major_minor"]]
    if list(sys.version_info[:2]) != req_py:
        raise RuntimeError(
            f"Python major.minor mismatch: expected {req_py[0]}.{req_py[1]}, "
            f"found {sys.version_info[0]}.{sys.version_info[1]}"
        )

    req = rules["runtime"]["required_packages"]
    actual_versions = {
        "torch": torch.__version__.split("+")[0],
        "numpy": np.__version__,
        "biotite": biotite.__version__,
        "pyfamsa": pyfamsa.__version__,
    }
    for pkg, expected_ver in req.items():
        if actual_versions.get(pkg) != expected_ver:
            raise RuntimeError(
                f"Package {pkg} version mismatch: expected {expected_ver}, found {actual_versions.get(pkg)}"
            )
    actual_versions["torch_raw_version"] = torch.__version__

    if int(rules.get("schema_version", 0)) != 1 or str(rules.get("experiment_id", "")) != "comp-051":
        raise RuntimeError("Invalid schema_version or experiment_id in design-rules.json")
    if int(manifest.get("schema_version", 0)) != 1 or not str(manifest.get("frozen_on", "")).strip():
        raise RuntimeError("Invalid schema_version or frozen_on in source-manifest.json")
    if int(rules["runtime"]["download_timeout_seconds"]) <= 0 or not str(
        rules["runtime"]["download_user_agent"]
    ).strip():
        raise RuntimeError("Invalid download_timeout_seconds or download_user_agent in design-rules.json")

    if str(rules["runtime"]["device"]) != "cpu":
        raise RuntimeError("COMP-051 requires deterministic CPU execution (`device == 'cpu'`)")
    torch.set_num_threads(int(rules["runtime"]["torch_num_threads"]))
    torch.use_deterministic_algorithms(bool(rules["runtime"]["deterministic_algorithms"]))

    chunk_bytes = int(rules["runtime"]["hash_chunk_bytes"])
    verified_inputs: dict[str, Any] = {"committed": {}, "external": {}}

    for item in manifest["committed_inputs"]:
        p = HERE / str(item["relative_path"])
        if not p.is_file():
            raise RuntimeError(f"Missing committed input: {item['relative_path']}")
        b = p.stat().st_size
        s = sha256_file(p, chunk_bytes)
        if b != int(item["bytes"]) or s != str(item["sha256"]):
            raise RuntimeError(
                f"Checksum/size mismatch for {item['relative_path']}: expected ({item['bytes']}, {item['sha256']}), "
                f"found ({b}, {s})"
            )
        verified_inputs["committed"][str(item["id"])] = {"bytes": b, "sha256": s}

    mpnn_root: Path | None = None
    mpnn_commit: str | None = None
    mpnn_verified_members: dict[str, dict[str, Any]] = {}
    for ext in manifest["external_sources"]:
        p = RUNTIME_INPUTS_DIR / str(ext["local_name"])
        if not p.is_file():
            raise RuntimeError(
                f"Missing external archive {p}. Run `fetch_inputs.py` before `analyze.py`."
            )
        b = p.stat().st_size
        s = sha256_file(p, chunk_bytes)
        if b != int(ext["bytes"]) or s != str(ext["sha256"]):
            raise RuntimeError(
                f"Checksum/size mismatch for {ext['local_name']}: expected ({ext['bytes']}, {ext['sha256']}), "
                f"found ({b}, {s})"
            )
        ext_rec: dict[str, Any] = {"bytes": b, "sha256": s}
        if "extracted_root" in ext:
            root_dir = RUNTIME_INPUTS_DIR / str(ext["extracted_root"])
            if not root_dir.is_dir():
                raise RuntimeError(f"Missing extracted ProteinMPNN root: {root_dir}")
            member_recs = {}
            for mem in ext.get("verified_members", []):
                mp = root_dir / str(mem["member_path"])
                if not mp.is_file():
                    raise RuntimeError(f"Missing extracted member: {mp}")
                mb = mp.stat().st_size
                ms = sha256_file(mp, chunk_bytes)
                if mb != int(mem["bytes"]) or ms != str(mem["sha256"]):
                    raise RuntimeError(f"Checksum mismatch on extracted member {mem['member_path']}")
                member_recs[str(mem["member_path"])] = {"bytes": mb, "sha256": ms}
            ext_rec["verified_members"] = member_recs
            mpnn_root = root_dir
            mpnn_commit = str(ext["commit"])
            mpnn_verified_members = member_recs
        verified_inputs["external"][str(ext["id"])] = ext_rec

    if mpnn_root is None or not mpnn_commit:
        raise RuntimeError("ProteinMPNN extracted root or commit was not configured in source-manifest.json")

    mcfg = rules["proteinmpnn_sampling_and_scoring"]
    ca_only = bool(mcfg["ca_only"])
    use_soluble_model = bool(mcfg["use_soluble_model"])
    if ca_only is not False or use_soluble_model is not False:
        raise RuntimeError(
            f"COMP-051 requires full-backbone vanilla ProteinMPNN (`ca_only == false`, `use_soluble_model == false`), "
            f"found ca_only={ca_only}, use_soluble_model={use_soluble_model}"
        )
    weight_subdir = (
        "ca_model_weights" if ca_only else ("soluble_model_weights" if use_soluble_model else "vanilla_model_weights")
    )
    weight_rel_member = f"{weight_subdir}/{mcfg['model_name']}.pt"
    if weight_rel_member not in mpnn_verified_members:
        raise RuntimeError(
            f"Resolved ProteinMPNN weight member {weight_rel_member} absent from source-manifest verified_members"
        )

    return {
        "package_versions": actual_versions,
        "python_version": sys.version.split()[0],
        "platform_system": platform.system(),
        "platform_release": platform.release(),
        "cpu_machine": platform.machine(),
        "verified_inputs": verified_inputs,
        "mpnn_root": mpnn_root,
        "mpnn_commit": mpnn_commit,
        "mpnn_verified_members": mpnn_verified_members,
        "mpnn_weight_member": weight_rel_member,
    }


def parse_single_fasta(path: Path) -> tuple[str, str]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines or not lines[0].startswith(">"):
        raise RuntimeError(f"Invalid FASTA file: {path}")
    header = lines[0][1:]
    seq = "".join(lines[1:])
    return header, seq


def verify_target_sequence_and_features(
    rules: dict[str, Any], manifest: dict[str, Any]
) -> dict[str, Any]:
    tcfg = rules["target_identity"]
    header, precursor = parse_single_fasta(Q00511_FASTA_PATH)
    features_doc = json.loads(Q00511_JSON_PATH.read_text(encoding="utf-8"))

    if features_doc.get("primaryAccession") != tcfg["uniprot_accession"]:
        raise RuntimeError("UniProt accession mismatch in Q00511 JSON")
    if features_doc["sequence"]["value"] != precursor:
        raise RuntimeError("FASTA sequence does not match Q00511 JSON sequence")

    # Cross-check source-manifest versions, PMIDs, and crystallographic resolutions against Q00511.json / FASTA
    entry_audit = features_doc.get("entryAudit", {})
    actual_entry_ver = int(entry_audit.get("entryVersion", -1))
    actual_seq_ver = int(entry_audit.get("sequenceVersion", -1))
    actual_annot_date = str(entry_audit.get("lastAnnotationUpdateDate", ""))
    if f"SV={actual_seq_ver}" not in header:
        raise RuntimeError(f"FASTA header {header!r} missing expected SV={actual_seq_ver}")

    q_pmids: set[str] = set()
    for ref in features_doc.get("references", []):
        for xr in ref.get("citation", {}).get("citationCrossReferences", []):
            if xr.get("database") == "PubMed" and xr.get("id"):
                q_pmids.add(str(xr["id"]))
    q_pdb_res: dict[str, float] = {}
    for xr in features_doc.get("uniProtKBCrossReferences", []):
        if xr.get("database") == "PDB" and xr.get("id"):
            props = {p["key"]: p["value"] for p in xr.get("properties", []) if "key" in p and "value" in p}
            res_raw = str(props.get("Resolution", "")).replace("A", "").strip()
            if res_raw and res_raw != "-":
                q_pdb_res[str(xr["id"])] = float(res_raw)

    for c_item in manifest["committed_inputs"]:
        if "accession" in c_item and str(c_item["accession"]) != str(tcfg["uniprot_accession"]):
            raise RuntimeError(f"Committed input {c_item['id']} accession mismatch")
        if "entry_version" in c_item and int(c_item["entry_version"]) != actual_entry_ver:
            raise RuntimeError(
                f"Committed input {c_item['id']} entry_version {c_item['entry_version']} != {actual_entry_ver}"
            )
        if "sequence_version" in c_item and int(c_item["sequence_version"]) != actual_seq_ver:
            raise RuntimeError(
                f"Committed input {c_item['id']} sequence_version {c_item['sequence_version']} != {actual_seq_ver}"
            )
        if "release_date" in c_item and str(c_item["release_date"]) != actual_annot_date:
            raise RuntimeError(
                f"Committed input {c_item['id']} release_date {c_item['release_date']} != {actual_annot_date}"
            )
        if "pmid" in c_item and str(c_item["pmid"]) not in q_pmids:
            raise RuntimeError(
                f"Committed input {c_item['id']} PMID {c_item['pmid']} absent from Q00511.json references"
            )
    for e_item in manifest["external_sources"]:
        if "pdb_id" in e_item:
            pid = str(e_item["pdb_id"])
            if int(e_item.get("assembly_id", 0)) != 1:
                raise RuntimeError(f"PDB {pid} assembly_id {e_item.get('assembly_id')} != 1")
            exp_pmid = str(e_item["pmid"])
            exp_res = float(e_item["resolution_angstrom"])
            if exp_pmid not in q_pmids:
                raise RuntimeError(f"PDB {pid} PMID {exp_pmid} absent from Q00511.json references")
            if pid not in q_pdb_res or abs(q_pdb_res[pid] - exp_res) > 1e-6:
                raise RuntimeError(
                    f"PDB {pid} resolution mismatch vs Q00511.json: manifest={exp_res}, uniprot={q_pdb_res.get(pid)}"
                )
    if len(precursor) != int(tcfg["precursor_length"]):
        raise RuntimeError(f"Expected precursor length {tcfg['precursor_length']}, found {len(precursor)}")
    if int(tcfg["initiator_met_uniprot_pos"]) != 1 or precursor[0] != "M":
        raise RuntimeError("Expected initiator Met at UniProt position 1")

    offset = int(tcfg["uniprot_minus_pdb_offset"])
    if offset != 1:
        raise RuntimeError("Expected UniProt - PDB_mature offset of 1")

    mature = precursor[offset:]
    if len(mature) != int(tcfg["mature_length"]):
        raise RuntimeError(f"Expected mature length {tcfg['mature_length']}, found {len(mature)}")

    # Verify residue 137 == G (NOT Asn137) and residue 254 == N
    for guard_key in ("residue_137_guard", "residue_254_guard"):
        g = tcfg[guard_key]
        p_pos = int(g["pdb_pos"])
        u_pos = int(g["uniprot_pos"])
        exp_aa = str(g["expected_aa"])
        if u_pos - p_pos != offset:
            raise RuntimeError(f"Offset mismatch in {guard_key}")
        if mature[p_pos - 1] != exp_aa or precursor[u_pos - 1] != exp_aa:
            raise RuntimeError(
                f"Guard {guard_key} failed: PDB {p_pos} / UniProt {u_pos} expected {exp_aa}, "
                f"found {mature[p_pos - 1]}"
            )

    # Verify unresolved C-terminal tail and PTS1 motif
    u_start, u_end = int(tcfg["unresolved_cterm_pdb_span"][0]), int(tcfg["unresolved_cterm_pdb_span"][1])
    if mature[u_start - 1 : u_end] != str(tcfg["unresolved_cterm_wt_sequence"]):
        raise RuntimeError("Unresolved C-terminal wild-type sequence mismatch")
    pts_start, pts_end = int(tcfg["pts1_pdb_span"][0]), int(tcfg["pts1_pdb_span"][1])
    if mature[pts_start - 1 : pts_end] != str(tcfg["pts1_sequence"]):
        raise RuntimeError("PTS1 C-terminal sequence mismatch")

    # Cross-verify mandatory protected residues against verbatim UniProt feature table and sequence
    feats = features_doc.get("features", [])
    uniprot_active = {
        int(f["location"]["start"]["value"]) for f in feats if f.get("type") == "Active site"
    }
    uniprot_binding = {
        int(f["location"]["start"]["value"]) for f in feats if f.get("type") == "Binding site"
    }
    uniprot_mod = {
        int(f["location"]["start"]["value"]) for f in feats if f.get("type") == "Modified residue"
    }
    uniprot_motif = {
        (int(f["location"]["start"]["value"]), int(f["location"]["end"]["value"]))
        for f in feats
        if f.get("type") == "Motif"
    }

    if (pts_start + offset, pts_end + offset) not in uniprot_motif:
        raise RuntimeError("PTS1 motif span missing from Q00511 feature table")
    if 2 not in uniprot_mod:
        raise RuntimeError("Modified N-acetylserine at UniProt pos 2 missing from Q00511 feature table")

    mandatory_map: dict[int, dict[str, Any]] = {}
    for entry in rules["mandatory_protected_residues"]:
        p_pos = int(entry["pdb_pos"])
        u_pos = int(entry["uniprot_pos"])
        aa = str(entry["expected_aa"])
        role = str(entry["role"])
        if u_pos - p_pos != offset:
            raise RuntimeError(f"Offset mismatch on mandatory residue PDB {p_pos}")
        if mature[p_pos - 1] != aa:
            raise RuntimeError(f"Mandatory residue PDB {p_pos} expected {aa}, found {mature[p_pos - 1]}")
        mandatory_map[p_pos] = {"pdb_pos": p_pos, "uniprot_pos": u_pos, "aa": aa, "role": role}

    # Ensure every UniProt Active site and Binding site residue is inside mandatory_protected_residues
    for u_site in sorted(uniprot_active | uniprot_binding):
        if (u_site - offset) not in mandatory_map:
            raise RuntimeError(f"UniProt functional site {u_site} missing from mandatory_protected_residues")

    # Ensure all native cysteines in mature Q00511 are explicitly protected
    native_cys_pdb = {idx + 1 for idx, aa in enumerate(mature) if aa == "C"}
    protected_cys_pdb = {p for p, info in mandatory_map.items() if info["aa"] == "C"}
    if native_cys_pdb != protected_cys_pdb:
        raise RuntimeError(
            f"Native cysteine protection mismatch: native={sorted(native_cys_pdb)}, "
            f"protected={sorted(protected_cys_pdb)}"
        )

    max_train_res = float(rules["proteinmpnn_sampling_and_scoring"]["training_max_resolution_angstrom"])
    q00511_pdb_le_train_res = sum(1 for res_val in q_pdb_res.values() if res_val <= max_train_res)
    if q00511_pdb_le_train_res < 1:
        raise RuntimeError("Expected at least one Q00511 PDB structure within training resolution cutoff")

    return {
        "fasta_header": header,
        "precursor_seq": precursor,
        "mature_seq": mature,
        "mandatory_map": mandatory_map,
        "native_cys_pdb": sorted(native_cys_pdb),
        "q00511_pdb_le_training_res_count": q00511_pdb_le_train_res,
    }


def normalize_1r56_and_superimpose_3bjp(
    rules: dict[str, Any], manifest: dict[str, Any], mature_seq: str
) -> dict[str, Any]:
    import numpy as np

    tcfg = rules["target_identity"]
    hcfg = rules["holo_superposition"]
    chains_expected = list(tcfg["pdb_chains"])
    target_model = int(tcfg["pdb_model"])
    span_start, span_end = int(tcfg["common_resolved_pdb_span"][0]), int(tcfg["common_resolved_pdb_span"][1])
    expected_positions = list(range(span_start, span_end + 1))
    allowed_altlocs = set(tcfg["allowed_altlocs"])
    sac1_atoms = set(tcfg["sac1_kept_atom_names"])
    req_bb = set(tcfg["required_backbone_atoms"])
    ext_by_id = {str(item["id"]): item for item in manifest["external_sources"]}

    with gzip.open(RUNTIME_INPUTS_DIR / "1R56.pdb1.gz", "rt", encoding="utf-8") as handle:
        r56_lines = handle.read().splitlines()

    mcfg = rules["proteinmpnn_sampling_and_scoring"]
    cutoff_date = datetime.date.fromisoformat(str(mcfg["training_cutoff_date"]))
    max_train_res = float(mcfg["training_max_resolution_angstrom"])
    r56_hdr = next((line for line in r56_lines if line.startswith("HEADER")), "")
    if len(r56_hdr) < 59:
        raise RuntimeError("Missing HEADER deposition date in 1R56.pdb1.gz")
    r56_dep_date = datetime.datetime.strptime(r56_hdr[50:59].strip(), "%d-%b-%y").date()
    if not (r56_dep_date <= cutoff_date and float(ext_by_id["rcsb_1r56_bio1"]["resolution_angstrom"]) <= max_train_res):
        raise RuntimeError("1R56 deposition date / resolution failed pre-cutoff pdb_2021aug02 eligibility check")

    # Cross-check 1R56 JRNL PMID against source-manifest.json
    r56_pmids = {
        line[19:].strip()
        for line in r56_lines
        if line.startswith("JRNL        PMID")
    }
    expected_1r56_pmid = str(ext_by_id["rcsb_1r56_bio1"]["pmid"])
    if r56_pmids != {expected_1r56_pmid}:
        raise RuntimeError(
            f"1R56 JRNL PMID {sorted(r56_pmids)} != manifest expected {[expected_1r56_pmid]}"
        )

    # Verify crystallographic CISPEP prolines across chains A-D against mandatory_protected_residues
    expected_cispep = sorted(int(p) for p in tcfg["expected_cispep_prolines_pdb"])
    mandatory_prolines = {
        int(item["pdb_pos"])
        for item in rules["mandatory_protected_residues"]
        if str(item["expected_aa"]) == "P"
    }
    if not set(expected_cispep).issubset(mandatory_prolines):
        raise RuntimeError(
            f"expected_cispep_prolines_pdb {expected_cispep} missing from mandatory_protected_residues"
        )
    cispep_by_chain: dict[str, set[int]] = {ch: set() for ch in chains_expected}
    for line in r56_lines:
        if line.startswith("CISPEP"):
            ch1 = line[15]
            ch2 = line[29]
            if ch1 in cispep_by_chain or ch2 in cispep_by_chain:
                if ch1 != ch2 or ch1 not in cispep_by_chain:
                    raise RuntimeError(f"Unexpected cross-chain CISPEP record in 1R56: {line}")
                res2_name = line[25:28].strip()
                res2_num = int(line[31:35])
                if span_start <= res2_num <= span_end:
                    if res2_name != "PRO":
                        raise RuntimeError(
                            f"Non-proline crystallographic CISPEP in 1R56 span at {ch2}:{res2_num} ({res2_name})"
                        )
                    cispep_by_chain[ch2].add(res2_num)
    for ch in chains_expected:
        if sorted(cispep_by_chain[ch]) != expected_cispep:
            raise RuntimeError(
                f"1R56 chain {ch} CISPEP prolines {sorted(cispep_by_chain[ch])} != expected {expected_cispep}"
            )

    cur_model = 1
    seen_atoms: set[tuple[str, int, str]] = set()
    seen_sac_cap_atoms: set[tuple[str, int, str]] = set()
    normalized_pdb_lines: list[str] = []
    r56_heavy: dict[tuple[str, int], list[list[float]]] = {}
    r56_ca: dict[tuple[str, int], list[float]] = {}
    r56_resname: dict[tuple[str, int], str] = {}
    r56_bb_atoms: dict[tuple[str, int], set[str]] = {}
    r56_stripped_sac_cap_xyz: list[list[float]] = []
    serial = 0

    for line in r56_lines:
        if line.startswith("MODEL"):
            cur_model = int(line.split()[1])
            continue
        if cur_model != target_model:
            continue
        if not line.startswith(("ATOM  ", "HETATM")):
            continue
        chain = line[21]
        if chain not in chains_expected:
            continue
        altloc = line[16]
        if altloc not in allowed_altlocs:
            continue
        icode = line[26].strip()
        if icode != "":
            raise RuntimeError(f"Unexpected insertion code in 1R56: {line}")
        resi = int(line[22:26])
        if resi < span_start or resi > span_end:
            continue
        resn = line[17:20].strip()
        atom_name = line[12:16].strip()
        element = line[76:78].strip()
        if element == "H":
            continue

        if line.startswith("HETATM"):
            if resi == 1 and resn == "SAC":
                if atom_name not in sac1_atoms:
                    cap_key = (chain, resi, atom_name)
                    if cap_key not in seen_sac_cap_atoms:
                        seen_sac_cap_atoms.add(cap_key)
                        r56_stripped_sac_cap_xyz.append(
                            [float(line[30:38]), float(line[38:46]), float(line[46:54])]
                        )
                    continue
                resn_norm = "SER"
            else:
                continue
        else:
            resn_norm = resn

        if resn_norm not in THREE_TO_ONE:
            raise RuntimeError(f"Non-standard residue {resn_norm} in normalized 1R56 span at {chain}:{resi}")

        atom_key = (chain, resi, atom_name)
        if atom_key in seen_atoms:
            continue
        seen_atoms.add(atom_key)

        x = float(line[30:38])
        y = float(line[38:46])
        z = float(line[46:54])
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            raise RuntimeError(f"Non-finite coordinate at {chain}:{resi}:{atom_name}")

        r56_heavy.setdefault((chain, resi), []).append([x, y, z])
        r56_bb_atoms.setdefault((chain, resi), set()).add(atom_name)
        if atom_name == "CA":
            r56_ca[(chain, resi)] = [x, y, z]
        prev_resn = r56_resname.get((chain, resi))
        if prev_resn is not None and prev_resn != resn_norm:
            raise RuntimeError(f"Conflicting residue names at {chain}:{resi}")
        r56_resname[(chain, resi)] = resn_norm

        serial += 1
        norm_line = (
            f"ATOM  {serial:5d} {line[12:16]} {resn_norm:>3s} {chain}{resi:4d}    "
            f"{x:8.3f}{y:8.3f}{z:8.3f}{line[54:78]}"
        )
        normalized_pdb_lines.append(norm_line)

    # Verify complete common span and sequence match on all 4 chains
    expected_resolved_seq = mature_seq[span_start - 1 : span_end]
    for chain in chains_expected:
        chain_positions = sorted(r for (ch, r) in r56_resname if ch == chain)
        if chain_positions != expected_positions:
            raise RuntimeError(f"Chain {chain} resolved positions do not match {span_start}..{span_end}")
        chain_seq = "".join(THREE_TO_ONE[r56_resname[(chain, r)]] for r in expected_positions)
        if chain_seq != expected_resolved_seq:
            raise RuntimeError(f"Chain {chain} sequence mismatch against Q00511 mature 1..295")
        for r in expected_positions:
            if not req_bb.issubset(r56_bb_atoms[(chain, r)]):
                raise RuntimeError(f"Missing backbone atom at 1R56 {chain}:{r}")

    normalized_pdb_text = "\n".join(normalized_pdb_lines) + "\nEND\n"
    normalized_pdb_sha256 = sha256_bytes(normalized_pdb_text.encode("utf-8"))

    # Parse 3BJP biological assembly 1 (MODEL 1..4 + URC/CYN active-site heavy atoms + structural NA ions)
    with gzip.open(RUNTIME_INPUTS_DIR / "3BJP.pdb1.gz", "rt", encoding="utf-8") as handle:
        bjp_lines = handle.read().splitlines()

    bjp_hdr = next((line for line in bjp_lines if line.startswith("HEADER")), "")
    if len(bjp_hdr) < 59:
        raise RuntimeError("Missing HEADER deposition date in 3BJP.pdb1.gz")
    bjp_dep_date = datetime.datetime.strptime(bjp_hdr[50:59].strip(), "%d-%b-%y").date()
    if not (bjp_dep_date <= cutoff_date and float(ext_by_id["rcsb_3bjp_bio1"]["resolution_angstrom"]) <= max_train_res):
        raise RuntimeError("3BJP deposition date / resolution failed pre-cutoff pdb_2021aug02 eligibility check")

    # Cross-check 3BJP JRNL PMID and CISPEP prolines
    bjp_pmids = {
        line[19:].strip()
        for line in bjp_lines
        if line.startswith("JRNL        PMID")
    }
    expected_3bjp_pmid = str(ext_by_id["rcsb_3bjp_bio1"]["pmid"])
    if bjp_pmids != {expected_3bjp_pmid}:
        raise RuntimeError(
            f"3BJP JRNL PMID {sorted(bjp_pmids)} != manifest expected {[expected_3bjp_pmid]}"
        )
    bjp_cispep: set[int] = set()
    for line in bjp_lines:
        if line.startswith("CISPEP"):
            res2_name = line[25:28].strip()
            res2_num = int(line[31:35])
            if span_start <= res2_num <= span_end:
                if res2_name != "PRO":
                    raise RuntimeError(f"Non-proline CISPEP in 3BJP: {line}")
                bjp_cispep.add(res2_num)
    if sorted(bjp_cispep) != expected_cispep:
        raise RuntimeError(
            f"3BJP CISPEP prolines {sorted(bjp_cispep)} != expected {expected_cispep}"
        )

    # Parse 3BJP SITE AC1 (structural Na+) and SITE AC3 (N-acetyl pocket) protein residues
    bjp_site_ac1: set[int] = set()
    bjp_site_ac3: set[int] = set()
    for line in bjp_lines:
        if line.startswith("SITE") and line[11:14].strip() in ("AC1", "AC3"):
            site_id = line[11:14].strip()
            for tok_start in (18, 29, 40, 51):
                tok = line[tok_start : tok_start + 10].strip()
                if not tok:
                    continue
                parts = tok.split()
                if len(parts) == 3 and parts[0] in THREE_TO_ONE:
                    if site_id == "AC1":
                        bjp_site_ac1.add(int(parts[2]))
                    else:
                        bjp_site_ac3.add(int(parts[2]))
    expected_site_ac1 = sorted(int(p) for p in hcfg["expected_3bjp_site_ac1_pdb_positions"])
    if sorted(bjp_site_ac1) != expected_site_ac1:
        raise RuntimeError(
            f"3BJP SITE AC1 protein positions {sorted(bjp_site_ac1)} != expected {expected_site_ac1}"
        )
    expected_site_ac3 = sorted(int(p) for p in hcfg["expected_3bjp_site_ac3_pdb_positions"])
    if sorted(bjp_site_ac3) != expected_site_ac3:
        raise RuntimeError(
            f"3BJP SITE AC3 protein positions {sorted(bjp_site_ac3)} != expected {expected_site_ac3}"
        )

    holo_models = [int(m) for m in hcfg["holo_pdb_models"]]
    lig_names = set(hcfg["active_site_ligand_resnames"])
    cation_resname = str(hcfg["structural_cation_resname"])
    cur_m = 0
    seen_bjp_atoms: set[tuple[int, str, int, str]] = set()
    bjp_heavy: dict[tuple[int, int], list[list[float]]] = {}
    bjp_ca: dict[tuple[int, int], list[float]] = {}
    bjp_resname: dict[tuple[int, int], str] = {}
    bjp_lig_xyz: list[list[float]] = []
    bjp_na_xyz: list[list[float]] = []

    for line in bjp_lines:
        if line.startswith("MODEL"):
            cur_m = int(line.split()[1])
            continue
        if cur_m not in holo_models:
            continue
        if not line.startswith(("ATOM  ", "HETATM")):
            continue
        altloc = line[16]
        if altloc not in allowed_altlocs:
            continue
        element = line[76:78].strip()
        if element == "H":
            continue
        resn = line[17:20].strip()
        resi = int(line[22:26])
        atom_name = line[12:16].strip()
        key = (cur_m, resn, resi, atom_name)
        if key in seen_bjp_atoms:
            continue
        seen_bjp_atoms.add(key)

        xyz = [float(line[30:38]), float(line[38:46]), float(line[46:54])]
        if line.startswith("ATOM  ") and span_start <= resi <= span_end:
            if resn not in THREE_TO_ONE:
                raise RuntimeError(f"Unexpected residue {resn} in 3BJP model {cur_m}:{resi}")
            bjp_heavy.setdefault((cur_m, resi), []).append(xyz)
            bjp_resname[(cur_m, resi)] = resn
            if atom_name == "CA":
                bjp_ca[(cur_m, resi)] = xyz
        elif line.startswith("HETATM") and resn in lig_names:
            bjp_lig_xyz.append(xyz)
        elif line.startswith("HETATM") and resn == cation_resname:
            bjp_na_xyz.append(xyz)

    for m in holo_models:
        m_seq = "".join(THREE_TO_ONE[bjp_resname[(m, r)]] for r in expected_positions)
        if m_seq != expected_resolved_seq:
            raise RuntimeError(f"3BJP model {m} sequence mismatch against Q00511 mature 1..295")
        for r in expected_positions:
            if (m, r) not in bjp_ca:
                raise RuntimeError(f"Missing CA atom in 3BJP model {m}:{r}")

    if len(bjp_lig_xyz) != int(hcfg["expected_total_ligand_heavy_atoms"]):
        raise RuntimeError(
            f"Expected {hcfg['expected_total_ligand_heavy_atoms']} URC+CYN heavy atoms in 3BJP, "
            f"found {len(bjp_lig_xyz)}"
        )
    if len(bjp_na_xyz) != int(hcfg["expected_3bjp_na_ion_count"]):
        raise RuntimeError(
            f"Expected {hcfg['expected_3bjp_na_ion_count']} structural {cation_resname} ions in 3BJP, "
            f"found {len(bjp_na_xyz)}"
        )

    # Full-tetramer Kabsch superposition across all 4 * 295 = 1,180 CA atoms
    P = np.vstack([np.asarray([r56_ca[(ch, r)] for r in expected_positions], dtype=np.float64) for ch in chains_expected])
    mu_P = P.mean(axis=0)
    Pc = P - mu_P

    best_perm: tuple[int, ...] | None = None
    best_rmsd = float("inf")
    best_R_P_to_Q: Any = None
    best_mu_Q: Any = None

    for perm in itertools.permutations(holo_models):
        Q = np.vstack([np.asarray([bjp_ca[(m, r)] for r in expected_positions], dtype=np.float64) for m in perm])
        mu_Q = Q.mean(axis=0)
        Qc = Q - mu_Q
        U, _S, Vt = np.linalg.svd(Pc.T @ Qc)
        sign_d = 1.0 if float(np.linalg.det(U @ Vt)) >= 0.0 else -1.0
        R_P_to_Q = U @ np.diag([1.0, 1.0, sign_d]) @ Vt
        rmsd = float(np.sqrt(np.mean(np.sum((Pc @ R_P_to_Q - Qc) ** 2, axis=1))))
        if rmsd < best_rmsd:
            best_rmsd = rmsd
            best_perm = perm
            best_R_P_to_Q = R_P_to_Q
            best_mu_Q = mu_Q

    assert best_perm is not None and best_R_P_to_Q is not None and best_mu_Q is not None
    Q_opt = np.vstack([np.asarray([bjp_ca[(m, r)] for r in expected_positions], dtype=np.float64) for m in best_perm])
    Q_mapped_to_P = (Q_opt - best_mu_Q) @ best_R_P_to_Q.T + mu_P
    inverse_check_rmsd = float(np.sqrt(np.mean(np.sum((Q_mapped_to_P - P) ** 2, axis=1))))
    if abs(inverse_check_rmsd - best_rmsd) > 1e-9:
        raise RuntimeError("Kabsch inverse transformation check failed")
    if best_rmsd > float(hcfg["max_allowed_tetramer_ca_rmsd_angstrom"]):
        raise RuntimeError(
            f"1R56 vs 3BJP full-tetramer CA RMSD {best_rmsd:.4f} A exceeds limit "
            f"{hcfg['max_allowed_tetramer_ca_rmsd_angstrom']} A"
        )

    lig_3bjp = np.asarray(bjp_lig_xyz, dtype=np.float64)
    na_3bjp = np.asarray(bjp_na_xyz, dtype=np.float64)
    lig_projected_to_1r56 = (lig_3bjp - best_mu_Q) @ best_R_P_to_Q.T + mu_P

    # Compute exact active-site heavy-atom distances, structural Na+ distances, and exact unpruned inter-subunit distances
    r56_heavy_np = {k: np.asarray(v, dtype=np.float64) for k, v in r56_heavy.items()}
    non_self_heavy_np = {
        ch1: np.vstack(
            [r56_heavy_np[(ch2, r2)] for ch2 in chains_expected if ch2 != ch1 for r2 in expected_positions]
        )
        for ch1 in chains_expected
    }
    bjp_heavy_np = {k: np.asarray(v, dtype=np.float64) for k, v in bjp_heavy.items()}

    dist_3bjp_native: dict[int, float] = {}
    dist_3bjp_na: dict[int, float] = {}
    dist_1r56_projected: dict[int, float] = {}
    dist_intersubunit_1r56: dict[int, float] = {}

    for r in expected_positions:
        d_holo = min(
            float(np.linalg.norm(bjp_heavy_np[(m, r)][:, None, :] - lig_3bjp[None, :, :], axis=2).min())
            for m in holo_models
        )
        d_na = min(
            float(np.linalg.norm(bjp_heavy_np[(m, r)][:, None, :] - na_3bjp[None, :, :], axis=2).min())
            for m in holo_models
        )
        d_proj = min(
            float(np.linalg.norm(r56_heavy_np[(ch, r)][:, None, :] - lig_projected_to_1r56[None, :, :], axis=2).min())
            for ch in chains_expected
        )
        d_inter = min(
            float(np.linalg.norm(r56_heavy_np[(ch1, r)][:, None, :] - non_self_heavy_np[ch1][None, :, :], axis=2).min())
            for ch1 in chains_expected
        )
        if not math.isfinite(d_inter):
            raise RuntimeError(f"Non-finite inter-subunit heavy-atom distance at position {r}")
        dist_3bjp_native[r] = d_holo
        dist_3bjp_na[r] = d_na
        dist_1r56_projected[r] = d_proj
        dist_intersubunit_1r56[r] = d_inter

    na_lig_pos = int(hcfg["required_na_sidechain_ligand_pdb_pos"])
    mandatory_pos_set = {int(item["pdb_pos"]) for item in rules["mandatory_protected_residues"]}
    if na_lig_pos not in mandatory_pos_set:
        raise RuntimeError(f"Required structural Na+ ligand PDB {na_lig_pos} absent from mandatory_protected_residues")
    if dist_3bjp_na[na_lig_pos] > float(hcfg["max_na_coordination_dist_angstrom"]):
        raise RuntimeError(
            f"Residue {na_lig_pos} distance to 3BJP NA ({dist_3bjp_na[na_lig_pos]:.4f} A) exceeds "
            f"{hcfg['max_na_coordination_dist_angstrom']} A"
        )

    sac_partner_pos = int(hcfg["required_sac1_partner_and_splice_pdb_pos"])
    if sac_partner_pos not in mandatory_pos_set:
        raise RuntimeError(
            f"Required SITE AC3 / splice boundary PDB {sac_partner_pos} absent from mandatory_protected_residues"
        )
    if not r56_stripped_sac_cap_xyz:
        raise RuntimeError("Expected stripped SAC 1 acetyl cap heavy atoms in 1R56")
    sac_cap_np = np.asarray(r56_stripped_sac_cap_xyz, dtype=np.float64)
    ser295_sac_dist = min(
        float(np.linalg.norm(r56_heavy_np[(ch, sac_partner_pos)][:, None, :] - sac_cap_np[None, :, :], axis=2).min())
        for ch in chains_expected
    )
    if ser295_sac_dist > float(hcfg["max_sac1_cap_contact_dist_angstrom"]):
        raise RuntimeError(
            f"Residue {sac_partner_pos} distance to stripped SAC 1 cap ({ser295_sac_dist:.4f} A) exceeds "
            f"{hcfg['max_sac1_cap_contact_dist_angstrom']} A"
        )

    na_shell_cut = float(hcfg["na_shell_audit_cutoff_angstrom"])
    na_45a_shell_pdb = sorted(
        r for r in expected_positions if dist_3bjp_na[r] <= na_shell_cut
    )

    return {
        "normalized_pdb_text": normalized_pdb_text,
        "normalized_pdb_sha256": normalized_pdb_sha256,
        "normalized_atom_count": serial,
        "apo_deposition_date": r56_dep_date.isoformat(),
        "holo_deposition_date": bjp_dep_date.isoformat(),
        "verified_cispep_prolines_pdb": expected_cispep,
        "verified_3bjp_site_ac1_pdb": expected_site_ac1,
        "verified_3bjp_site_ac3_pdb": expected_site_ac3,
        "na_shell_45a_pdb": na_45a_shell_pdb,
        "ser295_sac1_cap_min_dist_angstrom": round(ser295_sac_dist, 6),
        "holo_model_permutation_for_ABCD": list(best_perm),
        "tetramer_1180_ca_rmsd_angstrom": round(best_rmsd, 6),
        "ligand_heavy_atom_count": len(bjp_lig_xyz),
        "structural_na_ion_count": len(bjp_na_xyz),
        "glu136_na_min_dist_angstrom": round(dist_3bjp_na[na_lig_pos], 6),
        "dist_3bjp_native": dist_3bjp_native,
        "dist_3bjp_na": dist_3bjp_na,
        "dist_1r56_projected": dist_1r56_projected,
        "dist_intersubunit_1r56": dist_intersubunit_1r56,
    }


def compute_uniref50_conservation(
    rules: dict[str, Any], manifest: dict[str, Any], precursor_seq: str
) -> dict[str, Any]:
    import statistics
    import biotite.sequence as seq
    import biotite.sequence.align as align
    import pyfamsa

    ccfg = rules["conservation_alignment"]
    tcfg = rules["target_identity"]
    offset = int(tcfg["uniprot_minus_pdb_offset"])
    mature_len = int(tcfg["mature_length"])
    span_start, span_end = int(tcfg["common_resolved_pdb_span"][0]), int(tcfg["common_resolved_pdb_span"][1])

    raw_text = UNIREF50_FASTA_PATH.read_text(encoding="utf-8")
    raw_blocks = [b.strip() for b in raw_text.strip().split(">")[1:] if b.strip()]
    committed_by_id = {str(item["id"]): item for item in manifest["committed_inputs"]}
    expected_raw_clusters = int(committed_by_id["uniref50_uox_snapshot"]["raw_cluster_count"])
    if len(raw_blocks) != expected_raw_clusters:
        raise RuntimeError(
            f"UniRef50 raw cluster count {len(raw_blocks)} != manifest expected {expected_raw_clusters}"
        )

    q_seq = seq.ProteinSequence(precursor_seq)
    mat = align.SubstitutionMatrix.std_protein_matrix()
    pw_gap = (int(ccfg["pairwise_gap_penalty"][0]), int(ccfg["pairwise_gap_penalty"][1]))
    min_score = int(ccfg["min_local_alignment_score"])
    min_paired_cov = float(ccfg["min_paired_query_coverage"])
    min_paired_ident = float(ccfg["min_paired_sequence_identity"])
    max_q_start = int(ccfg["max_query_start_uniprot_pos"])
    min_q_end = int(ccfg["min_query_end_uniprot_pos"])
    trim_to_span = bool(ccfg["trim_homologs_to_aligned_span"])
    query_cid = str(ccfg["query_cluster_id"])

    retained: list[tuple[str, str, str]] = []
    excluded_nonstandard = 0
    excluded_low_score_or_identity = 0
    excluded_partial_tfold_span = 0
    found_query = False

    for block in raw_blocks:
        lines = block.splitlines()
        hdr = lines[0].strip()
        s = "".join(line.strip() for line in lines[1:])
        cid = hdr.split()[0]
        if cid == query_cid:
            if s != precursor_seq:
                raise RuntimeError(f"{query_cid} representative sequence does not match Q00511 precursor")
            found_query = True
            retained.append((cid, hdr, precursor_seq))
            continue
        if not all(ch in seq.ProteinSequence.alphabet for ch in s):
            excluded_nonstandard += 1
            continue
        aln = align.align_optimal(
            q_seq, seq.ProteinSequence(s), mat, gap_penalty=pw_gap, local=True, max_number=1
        )[0]
        tr = aln.trace
        paired_mask = (tr[:, 0] != -1) & (tr[:, 1] != -1)
        paired_count = int(paired_mask.sum())
        if paired_count == 0:
            excluded_low_score_or_identity += 1
            continue
        q_idx = tr[paired_mask, 0]
        s_idx = tr[paired_mask, 1]
        paired_cov = float(paired_count) / len(precursor_seq)
        paired_ident = sum(
            1 for qi, si in zip(q_idx, s_idx) if precursor_seq[int(qi)] == s[int(si)]
        ) / paired_count
        q_start = int(q_idx.min()) + 1
        q_end = int(q_idx.max()) + 1
        s_start = int(s_idx.min()) + 1
        s_end = int(s_idx.max()) + 1

        if int(aln.score) < min_score or paired_ident < min_paired_ident:
            excluded_low_score_or_identity += 1
            continue
        if paired_cov < min_paired_cov or q_start > max_q_start or q_end < min_q_end:
            excluded_partial_tfold_span += 1
            continue

        s_homologous = s[s_start - 1 : s_end] if trim_to_span else s
        retained.append((cid, hdr, s_homologous))

    if not found_query:
        raise RuntimeError(f"Query cluster {query_cid} absent from UniRef50 snapshot")
    if len(retained) < 10:
        raise RuntimeError(f"Insufficient retained UniRef50 homologs: {len(retained)}")

    retained.sort(key=lambda item: (0 if item[0] == query_cid else 1, item[0]))
    if str(ccfg["msa_engine"]) != "pyfamsa":
        raise RuntimeError(f"Unsupported msa_engine: {ccfg['msa_engine']}")
    aligner = pyfamsa.Aligner(
        threads=int(ccfg["famsa_threads"]),
        guide_tree=str(ccfg["famsa_guide_tree"]),
        refine=bool(ccfg["famsa_refine"]),
        n_refinements=int(ccfg["famsa_n_refinements"]),
        keep_duplicates=True,
    )
    famsa_input = [
        pyfamsa.Sequence(cid.encode("utf-8"), s_seq.encode("utf-8"))
        for cid, _hdr, s_seq in retained
    ]
    famsa_aln = list(aligner.align(famsa_input))
    msa_by_cid = {gs.id.decode("utf-8"): gs.sequence.decode("utf-8") for gs in famsa_aln}
    if len(msa_by_cid) != len(retained):
        raise RuntimeError("pyfamsa output sequence count does not match retained input count")
    gapped = [msa_by_cid[cid] for cid, _hdr, _s in retained]
    if gapped[0].replace("-", "") != precursor_seq:
        raise RuntimeError("MSA index 0 sequence does not reconstruct Q00511 precursor")

    per_mature_pos: dict[int, dict[str, Any]] = {}
    u_pos = 0
    for col_idx, q_char in enumerate(gapped[0]):
        if q_char == "-":
            continue
        u_pos += 1
        if u_pos < 1 + offset:
            continue
        m_pos = u_pos - offset
        if m_pos > mature_len:
            raise RuntimeError("MSA column count exceeded mature Q00511 length")
        counts: dict[str, int] = {}
        nongap = 0
        for g_seq in gapped:
            ch = g_seq[col_idx]
            if ch != "-":
                counts[ch] = counts.get(ch, 0) + 1
                nongap += 1
        if nongap < 1:
            raise RuntimeError(f"Zero non-gap occupancy at mature position {m_pos}")
        max_cnt = max(counts.values())
        # Deterministic tie-break: prefer WT if tied at max, else alphabetical
        plurality_candidates = sorted(
            [aa for aa, cnt in counts.items() if cnt == max_cnt],
            key=lambda aa: (0 if aa == q_char else 1, aa),
        )
        plurality_aa = plurality_candidates[0]
        wt_cnt = counts.get(q_char, 0)
        is_wt_plurality = wt_cnt == max_cnt
        per_mature_pos[m_pos] = {
            "wt_aa": q_char,
            "nongap_count": nongap,
            "nongap_fraction": nongap / len(retained),
            "wt_freq": wt_cnt / nongap,
            "max_freq": max_cnt / nongap,
            "plurality_aa": plurality_aa,
            "is_wt_plurality": is_wt_plurality,
        }

    if len(per_mature_pos) != mature_len:
        raise RuntimeError("Incomplete mature conservation table")

    # Preflight MSA occupancy and canonical T-fold anchor register checks across 1..295
    resolved_ng = [int(per_mature_pos[p]["nongap_count"]) for p in range(span_start, span_end + 1)]
    resolved_ng_frac = [float(per_mature_pos[p]["nongap_fraction"]) for p in range(span_start, span_end + 1)]
    median_ng_frac = float(statistics.median(resolved_ng_frac))
    min_median_req = float(ccfg["min_median_resolved_nongap_fraction"])
    if median_ng_frac < min_median_req:
        raise RuntimeError(
            f"MSA resolved median nongap fraction {median_ng_frac:.4f} < required {min_median_req:.4f}"
        )

    acfg = ccfg["anchor_register_checks"]
    min_anchor_ng = float(acfg["min_anchor_nongap_fraction"])
    min_anchor_wt = float(acfg["min_conserved_anchor_wt_freq"])
    anchor_diagnostics: list[dict[str, Any]] = []
    for item in acfg["anchors_pdb_mature"]:
        apos = int(item["pdb_pos"])
        exp_aa = str(item["expected_aa"])
        req_cons = bool(item["require_conserved_wt"])
        rec = per_mature_pos[apos]
        if str(rec["wt_aa"]) != exp_aa:
            raise RuntimeError(f"MSA anchor PDB {apos} expected {exp_aa}, found {rec['wt_aa']}")
        if float(rec["nongap_fraction"]) < min_anchor_ng:
            raise RuntimeError(
                f"MSA register tear at anchor PDB {apos} ({exp_aa}): nongap_fraction={rec['nongap_fraction']:.4f} "
                f"< required {min_anchor_ng:.4f}"
            )
        if req_cons and (not bool(rec["is_wt_plurality"]) or float(rec["wt_freq"]) < min_anchor_wt):
            raise RuntimeError(
                f"MSA conservation collapse at anchor PDB {apos} ({exp_aa}): wt_freq={rec['wt_freq']:.4f}, "
                f"plurality={rec['plurality_aa']} ({rec['max_freq']:.4f})"
            )
        anchor_diagnostics.append(
            {
                "pdb_pos": apos,
                "wt_aa": exp_aa,
                "nongap_count": int(rec["nongap_count"]),
                "nongap_fraction": round(float(rec["nongap_fraction"]), 6),
                "wt_freq": round(float(rec["wt_freq"]), 6),
                "plurality_aa": str(rec["plurality_aa"]),
            }
        )

    return {
        "raw_cluster_count": len(raw_blocks),
        "retained_cluster_count": len(retained),
        "excluded_nonstandard_aa_count": excluded_nonstandard,
        "excluded_low_score_or_identity_count": excluded_low_score_or_identity,
        "excluded_partial_tfold_span_count": excluded_partial_tfold_span,
        "msa_engine": f"pyfamsa=={pyfamsa.__version__}",
        "msa_column_count": len(gapped[0]),
        "resolved_nongap_min_count": min(resolved_ng),
        "resolved_nongap_min_fraction": round(min(resolved_ng_frac), 6),
        "resolved_nongap_median_count": float(statistics.median(resolved_ng)),
        "resolved_nongap_median_fraction": round(median_ng_frac, 6),
        "resolved_nongap_mean_fraction": round(float(statistics.mean(resolved_ng_frac)), 6),
        "resolved_positions_ge_80pct_nongap": sum(1 for f in resolved_ng_frac if f >= 0.80),
        "anchor_register_check_passed": True,
        "anchor_register_diagnostics": anchor_diagnostics,
        "per_mature_pos": per_mature_pos,
    }


def validate_candidate_tetramer(
    chain_seqs: dict[str, str],
    wt_mature_seq: str,
    fixed_positions: set[int],
    mandatory_positions: set[int],
    native_cys_positions: set[int],
    span_end: int,
    unresolved_tail: str,
    max_mutations: int | None = None,
) -> tuple[bool, list[str], str]:
    """Validate homotetramer symmetry, protected residues, Cys exclusion, unresolved tail, and burden."""
    reasons: list[str] = []
    chains = sorted(chain_seqs.keys())
    if chains != ["A", "B", "C", "D"]:
        return False, ["invalid_chain_set"], ""

    seq_a = chain_seqs["A"]
    if any(chain_seqs[ch] != seq_a for ch in ("B", "C", "D")):
        reasons.append("broken_homotetramer_symmetry")
    if len(seq_a) != span_end:
        reasons.append("invalid_resolved_length")
        return False, reasons, ""

    full_mature = seq_a + unresolved_tail
    if len(full_mature) != len(wt_mature_seq):
        reasons.append("invalid_full_mature_length")
        return False, reasons, full_mature

    if full_mature[span_end:] != wt_mature_seq[span_end:]:
        reasons.append("mutated_unresolved_cterm")

    if any(ch not in STANDARD_AAS for ch in full_mature):
        reasons.append("nonstandard_or_unknown_aa")

    for pos in sorted(mandatory_positions):
        if full_mature[pos - 1] != wt_mature_seq[pos - 1]:
            reasons.append(f"mutated_mandatory_protected_pos_{pos}")

    for pos in sorted(fixed_positions):
        if full_mature[pos - 1] != wt_mature_seq[pos - 1]:
            reasons.append(f"mutated_tier_fixed_pos_{pos}")

    cys_positions = {idx + 1 for idx, aa in enumerate(full_mature) if aa == "C"}
    if cys_positions - native_cys_positions:
        reasons.append("introduced_non_native_cysteine")
    if native_cys_positions - cys_positions:
        reasons.append("lost_native_cysteine")

    if max_mutations is not None:
        mut_count = sum(1 for a, b in zip(wt_mature_seq, full_mature) if a != b)
        if mut_count > max_mutations:
            reasons.append("exceeds_max_mutations")

    return len(reasons) == 0, reasons, full_mature


def run_validator_unit_checks(
    wt_mature_seq: str,
    mandatory_positions: set[int],
    native_cys_positions: set[int],
    span_end: int,
    unresolved_tail: str,
) -> dict[str, Any]:
    wt_resolved = wt_mature_seq[:span_end]
    designable_probe = next(
        p for p in range(1, span_end + 1) if p not in mandatory_positions and wt_resolved[p - 1] != "A"
    )
    fixed_demo = set(mandatory_positions)

    # 1. Valid WT passes
    ok_wt, reasons_wt, _ = validate_candidate_tetramer(
        {c: wt_resolved for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if not ok_wt or reasons_wt:
        raise RuntimeError(f"WT failed validator unit check: {reasons_wt}")

    # 2. Active-site Asn254 -> Ala must fail
    mut_254 = wt_resolved[:253] + "A" + wt_resolved[254:]
    ok_254, reasons_254, _ = validate_candidate_tetramer(
        {c: mut_254 for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_254 or "mutated_mandatory_protected_pos_254" not in reasons_254:
        raise RuntimeError("Validator failed to reject Asn254 mutation")

    # 3. Crystallographic cis-proline Pro75 -> Ala must fail
    mut_75 = wt_resolved[:74] + "A" + wt_resolved[75:]
    ok_75, reasons_75, _ = validate_candidate_tetramer(
        {c: mut_75 for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_75 or "mutated_mandatory_protected_pos_75" not in reasons_75:
        raise RuntimeError("Validator failed to reject cis-Pro75 mutation")

    # 4. Crystallographic Na+-ligand Glu136 -> Ala must fail
    mut_136 = wt_resolved[:135] + "A" + wt_resolved[136:]
    ok_136, reasons_136, _ = validate_candidate_tetramer(
        {c: mut_136 for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_136 or "mutated_mandatory_protected_pos_136" not in reasons_136:
        raise RuntimeError("Validator failed to reject Na+-ligand Glu136 mutation")

    # 5. SITE AC3 stripped-acetyl partner / 295|296 splice Ser295 -> Ala must fail
    mut_295 = wt_resolved[:294] + "A" + wt_resolved[295:]
    ok_295, reasons_295, _ = validate_candidate_tetramer(
        {c: mut_295 for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_295 or "mutated_mandatory_protected_pos_295" not in reasons_295:
        raise RuntimeError("Validator failed to reject SITE AC3 / splice Ser295 mutation")

    # 6. Symmetry break on chain B must fail
    mut_probe = wt_resolved[: designable_probe - 1] + "A" + wt_resolved[designable_probe:]
    ok_sym, reasons_sym, _ = validate_candidate_tetramer(
        {"A": mut_probe, "B": wt_resolved, "C": mut_probe, "D": mut_probe},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_sym or "broken_homotetramer_symmetry" not in reasons_sym:
        raise RuntimeError("Validator failed to reject broken homotetramer symmetry")

    # 7. Newly introduced Cys at designable position must fail
    mut_cys = wt_resolved[: designable_probe - 1] + "C" + wt_resolved[designable_probe:]
    ok_cys, reasons_cys, _ = validate_candidate_tetramer(
        {c: mut_cys for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 60
    )
    if ok_cys or "introduced_non_native_cysteine" not in reasons_cys:
        raise RuntimeError("Validator failed to reject newly introduced cysteine")

    # 8. Unresolved C-terminal tail mutation must fail
    ok_tail, reasons_tail, _ = validate_candidate_tetramer(
        {c: wt_resolved for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, "SLKSKA", 60
    )
    if ok_tail or "mutated_unresolved_cterm" not in reasons_tail:
        raise RuntimeError("Validator failed to reject unresolved C-terminus mutation")

    # 9. Exceeding max_mutations cap must fail
    ok_cap, reasons_cap, _ = validate_candidate_tetramer(
        {c: mut_probe for c in "ABCD"},
        wt_mature_seq, fixed_demo, mandatory_positions, native_cys_positions, span_end, unresolved_tail, 0
    )
    if ok_cap or "exceeds_max_mutations" not in reasons_cap:
        raise RuntimeError("Validator failed to reject mutation-cap violation")

    return {
        "status": "PASSED",
        "tested_cases": [
            "wild_type_valid",
            "reject_mutated_Asn254",
            "reject_mutated_cis_Pro75",
            "reject_mutated_na_ligand_Glu136",
            "reject_mutated_site_ac3_Ser295",
            "reject_broken_chain_symmetry",
            "reject_introduced_cysteine",
            "reject_mutated_unresolved_cterm",
            "reject_exceeded_mutation_cap",
        ],
    }


def build_tied_decoding_order(
    chain_mask_combined: Any,
    randn: Any,
    tied_pos_groups: list[list[int]],
    device: Any,
) -> Any:
    """Construct exact homo-oligomer tied decoding order matching ProteinMPNN.tied_sample lines 1205-1215."""
    import torch

    raw_order = torch.argsort((chain_mask_combined + 0.0001) * torch.abs(randn))
    pos_to_group: dict[int, list[int]] = {}
    for grp in tied_pos_groups:
        for idx in grp:
            pos_to_group[idx] = grp
    visited: set[int] = set()
    ordered_flat: list[int] = []
    for t_dec in raw_order[0].cpu().tolist():
        if t_dec in visited:
            continue
        grp = pos_to_group.get(t_dec, [t_dec])
        for g_idx in grp:
            if g_idx not in visited:
                visited.add(g_idx)
                ordered_flat.append(g_idx)
    return torch.tensor(ordered_flat, dtype=torch.long, device=device).unsqueeze(0)


def make_shuffled_designable_sequence(
    wt_resolved: str, designable_positions: list[int], seed: int
) -> str:
    rng = random.Random(seed)
    chars = list(wt_resolved)
    orig_pool = [chars[p - 1] for p in designable_positions]
    if len(set(orig_pool)) < 2:
        raise RuntimeError("Designable positions lack amino-acid diversity for shuffled negative control")
    shuffled_pool = list(orig_pool)
    best_pool = list(orig_pool)
    best_diff = -1
    for _ in range(64):
        rng.shuffle(shuffled_pool)
        diff = sum(1 for a, b in zip(orig_pool, shuffled_pool) if a != b)
        if diff > best_diff:
            best_diff = diff
            best_pool = list(shuffled_pool)
        if diff >= max(10, int(0.75 * len(orig_pool))):
            break
    out = list(chars)
    for pos, aa in zip(designable_positions, best_pool):
        out[pos - 1] = aa
    return "".join(out)


def hamming_distance(seq1: str, seq2: str) -> int:
    return sum(1 for a, b in zip(seq1, seq2) if a != b)


def spearman_rank_corr(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None

    def ranks(vals: list[float]) -> list[float]:
        indexed = sorted(enumerate(vals), key=lambda t: t[1])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
                j += 1
            avg_rank = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                out[indexed[k][0]] = avg_rank
            i = j + 1
        return out

    rx = ranks(xs)
    ry = ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ry))
    if den_x == 0.0 or den_y == 0.0:
        return None
    return num / (den_x * den_y)


def select_diversified_shortlist(
    candidates: list[dict[str, Any]],
    min_mutations: int,
    max_mutations: int,
    min_cluster_hamming: int,
    shortlist_k: int,
    require_neg_delta: bool,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Assign greedy Hamming clusters across eligible candidates and return top-k cluster leaders."""
    eligible: list[dict[str, Any]] = []
    for cand in candidates:
        mut_c = int(cand["mutation_count"])
        if mut_c < min_mutations or mut_c > max_mutations:
            continue
        if require_neg_delta and not (float(cand["delta_designed_nll_vs_wt_mean"]) < 0.0):
            continue
        eligible.append(cand)

    eligible.sort(
        key=lambda c: (
            float(c["designed_nll_tied_mean"]),
            float(c["global_nll_tied_mean"]),
            str(c["mature_sequence"]),
        )
    )

    cluster_leaders: list[dict[str, Any]] = []
    cluster_assignment: dict[str, int] = {}
    for cand in eligible:
        seq_m = str(cand["mature_sequence"])
        assigned_cid: int | None = None
        for idx, leader in enumerate(cluster_leaders, start=1):
            if hamming_distance(seq_m, str(leader["mature_sequence"])) < min_cluster_hamming:
                assigned_cid = idx
                break
        if assigned_cid is None:
            cluster_leaders.append(cand)
            assigned_cid = len(cluster_leaders)
        cluster_assignment[str(cand["candidate_id"])] = assigned_cid

    return cluster_leaders[:shortlist_k], cluster_assignment


def run_proteinmpnn_tiers(
    rules: dict[str, Any],
    mpnn_root: Path,
    mpnn_commit: str,
    mpnn_verified_members: dict[str, dict[str, Any]],
    struct_info: dict[str, Any],
    cons_info: dict[str, Any],
    seq_info: dict[str, Any],
) -> dict[str, Any]:
    import numpy as np
    import torch

    sys.path.insert(0, str(mpnn_root))
    from protein_mpnn_utils import (  # type: ignore[import-not-found]
        ProteinMPNN,
        StructureDatasetPDB,
        _S_to_seq,
        _scores,
        parse_PDB,
        tied_featurize,
    )

    tcfg = rules["target_identity"]
    mcfg = rules["proteinmpnn_sampling_and_scoring"]
    scfg = rules["selection_and_sensitivity"]

    ca_only = bool(mcfg["ca_only"])
    use_soluble_model = bool(mcfg["use_soluble_model"])
    if ca_only is not False or use_soluble_model is not False:
        raise RuntimeError(
            f"COMP-051 requires full-backbone vanilla ProteinMPNN (`ca_only == false`, `use_soluble_model == false`), "
            f"found ca_only={ca_only}, use_soluble_model={use_soluble_model}"
        )

    device = torch.device("cpu")
    span_start, span_end = int(tcfg["common_resolved_pdb_span"][0]), int(tcfg["common_resolved_pdb_span"][1])
    unresolved_tail = str(tcfg["unresolved_cterm_wt_sequence"])
    offset = int(tcfg["uniprot_minus_pdb_offset"])
    wt_mature = str(seq_info["mature_seq"])
    wt_resolved = wt_mature[:span_end]
    mandatory_positions = set(seq_info["mandatory_map"].keys())
    native_cys_positions = set(seq_info["native_cys_pdb"])

    # Parse normalized 1R56 via ProteinMPNN's exact parse_PDB
    with tempfile.TemporaryDirectory() as tmpdir:
        norm_pdb_path = Path(tmpdir) / "1R56_bio1_ABCD_norm.pdb"
        norm_pdb_path.write_text(str(struct_info["normalized_pdb_text"]), encoding="utf-8")
        pdb_dict_list = parse_PDB(str(norm_pdb_path), ca_only=ca_only)

    dataset = StructureDatasetPDB(pdb_dict_list, truncate=None, max_length=200000)
    if len(dataset) != 1:
        raise RuntimeError(f"Expected 1 structure entry, found {len(dataset)}")
    protein_entry = dataset[0]
    pdb_name = str(protein_entry["name"])
    for ch in ("A", "B", "C", "D"):
        if str(protein_entry[f"seq_chain_{ch}"]) != wt_resolved:
            raise RuntimeError(f"parse_PDB sequence mismatch on chain {ch}")

    weight_subdir = (
        "ca_model_weights" if ca_only else ("soluble_model_weights" if use_soluble_model else "vanilla_model_weights")
    )
    weight_rel_member = f"{weight_subdir}/{mcfg['model_name']}.pt"
    if weight_rel_member not in mpnn_verified_members:
        raise RuntimeError(
            f"Resolved ProteinMPNN weight member {weight_rel_member} absent from source-manifest verified_members"
        )
    weights_path = mpnn_root / weight_rel_member
    checkpoint = torch.load(str(weights_path), map_location=device, weights_only=False)
    model = ProteinMPNN(
        ca_only=ca_only,
        num_letters=21,
        node_features=128,
        edge_features=128,
        hidden_dim=128,
        num_encoder_layers=3,
        num_decoder_layers=3,
        augment_eps=float(mcfg["backbone_noise"]),
        k_neighbors=int(checkpoint["num_edges"]),
    )
    model.to(device)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    chains_list = ["A", "B", "C", "D"]
    chain_id_dict = {pdb_name: (chains_list, [])}
    tied_positions_dict = {
        pdb_name: [{ch: [pos] for ch in chains_list} for pos in range(span_start, span_end + 1)]
    }

    omit_set = set(str(mcfg["omit_aas"]))
    omit_aas_np = np.array([aa in omit_set for aa in MPNN_ALPHABET], dtype=np.float32)
    bias_aas_np = np.zeros(len(MPNN_ALPHABET), dtype=np.float32)

    base_seed = int(mcfg["base_seed"])
    temperatures = [float(t) for t in mcfg["temperatures"]]
    samples_per_temp = int(mcfg["samples_per_temperature"])
    n_replicates = int(mcfg["scoring_order_replicates"])
    min_neg_ctrl_delta = float(scfg["shuffled_negative_control_min_delta_nll_above_wt"])

    def score_tetramer_seq(
        resolved_monomer_seq: str,
        X: Any,
        S_template: Any,
        mask: Any,
        chain_M_combined: Any,
        residue_idx: Any,
        chain_encoding_all: Any,
        tied_orders: list[Any],
        untied_randns: list[Any],
    ) -> dict[str, Any]:
        tetramer_seq = resolved_monomer_seq * 4
        S_eval = S_template.clone()
        S_eval[0, : len(tetramer_seq)] = torch.tensor(
            [MPNN_AA_TO_IDX[aa] for aa in tetramer_seq], dtype=torch.long, device=device
        )
        mask_for_loss = mask * chain_M_combined

        tied_design_scores: list[float] = []
        tied_global_scores: list[float] = []
        untied_design_scores: list[float] = []

        with torch.no_grad():
            dummy_randn = torch.zeros_like(chain_M_combined)
            for t_order in tied_orders:
                lp = model(
                    X, S_eval, mask, chain_M_combined, residue_idx, chain_encoding_all,
                    dummy_randn, use_input_decoding_order=True, decoding_order=t_order,
                )
                tied_design_scores.append(float(_scores(S_eval, lp, mask_for_loss)[0].item()))
                tied_global_scores.append(float(_scores(S_eval, lp, mask)[0].item()))

            for u_randn in untied_randns:
                lp_u = model(
                    X, S_eval, mask, chain_M_combined, residue_idx, chain_encoding_all, u_randn
                )
                untied_design_scores.append(float(_scores(S_eval, lp_u, mask_for_loss)[0].item()))

        return {
            "tied_design_nlls": tied_design_scores,
            "tied_global_nlls": tied_global_scores,
            "untied_design_nlls": untied_design_scores,
            "designed_nll_tied_mean": float(np.mean(tied_design_scores)),
            "designed_nll_tied_sd": float(np.std(tied_design_scores, ddof=0)),
            "global_nll_tied_mean": float(np.mean(tied_global_scores)),
            "global_nll_tied_sd": float(np.std(tied_global_scores, ddof=0)),
            "designed_nll_untied_mean": float(np.mean(untied_design_scores)),
            "designed_nll_untied_sd": float(np.std(untied_design_scores, ddof=0)),
        }

    tier_masks: dict[str, set[int]] = {}
    tier_summaries: list[dict[str, Any]] = []
    all_candidates: list[dict[str, Any]] = []
    shortlist_panel: list[dict[str, Any]] = []
    sensitivity_arm_panel: list[dict[str, Any]] = []

    for tier_cfg in rules["constraint_tiers"]:
        tier_id = str(tier_cfg["tier_id"])
        pocket_cut = float(tier_cfg["pocket_heavy_cutoff_angstrom"])
        cons_cut = float(tier_cfg["conservation_cutoff"])
        lock_iface = bool(tier_cfg["lock_intersubunit_interface"])
        iface_cut = float(tier_cfg["interface_heavy_cutoff_angstrom"])
        nominate_primary = bool(tier_cfg["nominate_to_primary_panel"])

        pocket_set = {
            r for r in range(span_start, span_end + 1)
            if min(struct_info["dist_3bjp_native"][r], struct_info["dist_1r56_projected"][r]) <= pocket_cut
        }
        cons_set = {
            r for r in range(span_start, span_end + 1)
            if cons_info["per_mature_pos"][r]["is_wt_plurality"]
            and cons_info["per_mature_pos"][r]["wt_freq"] >= cons_cut
        }
        iface_set = (
            {r for r in range(span_start, span_end + 1) if struct_info["dist_intersubunit_1r56"][r] <= iface_cut}
            if lock_iface
            else set()
        )

        fixed_set = sorted(mandatory_positions | pocket_set | cons_set | iface_set)
        designable_list = sorted(set(range(span_start, span_end + 1)) - set(fixed_set))
        if not designable_list:
            raise RuntimeError(f"Tier {tier_id} has zero designable positions")
        unlocked_site_ac1 = sorted(
            p for p in struct_info["verified_3bjp_site_ac1_pdb"] if p in set(designable_list)
        )
        unlocked_na_45a = sorted(
            p for p in struct_info["na_shell_45a_pdb"] if p in set(designable_list)
        )
        if nominate_primary and (unlocked_site_ac1 or unlocked_na_45a):
            raise RuntimeError(
                f"Primary nominating tier {tier_id} cannot unlock stripped 3BJP SITE AC1 / <=4.5A Na+ shell "
                f"positions: site_ac1={unlocked_site_ac1}, na_45a={unlocked_na_45a}"
            )
        tier_masks[tier_id] = set(fixed_set)

        fixed_positions_dict = {pdb_name: {ch: list(fixed_set) for ch in chains_list}}
        batch_clones = [copy.deepcopy(protein_entry)]
        (
            X, S, mask, _lengths, chain_M, chain_encoding_all, _letter_list_list,
            _visible_list_list, _masked_list_list, _masked_chain_length_list_list,
            chain_M_pos, omit_AA_mask, residue_idx, _dihedral_mask,
            tied_pos_list_of_lists_list, pssm_coef, pssm_bias, pssm_log_odds_all,
            bias_by_res_all, tied_beta,
        ) = tied_featurize(
            batch_clones, device, chain_id_dict, fixed_positions_dict,
            None, tied_positions_dict, None, None, ca_only=bool(mcfg["ca_only"]),
        )
        chain_M_combined = chain_M * chain_M_pos
        expected_design_nodes = 4 * len(designable_list)
        actual_design_nodes = int((mask * chain_M_combined).sum().item())
        if actual_design_nodes != expected_design_nodes:
            raise RuntimeError(
                f"Tier {tier_id} design mask node mismatch: expected {expected_design_nodes}, "
                f"found {actual_design_nodes}"
            )
        tied_groups = tied_pos_list_of_lists_list[0]
        if _letter_list_list[0] != chains_list:
            raise RuntimeError(f"Unexpected chain featurization order: {_letter_list_list[0]}")
        if len(tied_groups) != span_end or any(len(g) != 4 for g in tied_groups):
            raise RuntimeError(f"Tier {tier_id} tied position groups malformed")
        pssm_log_odds_mask = (pssm_log_odds_all > 0.0).float()

        # Pre-draw shared tied and untied decoding orders for paired evaluation
        order_gen = torch.Generator(device="cpu")
        order_gen.manual_seed(derive_seed(base_seed, f"orders:{tier_id}"))
        shared_tied_orders: list[Any] = []
        shared_untied_randns: list[Any] = []
        for _ in range(n_replicates):
            r_tied = torch.randn(chain_M_combined.shape, generator=order_gen, device=device)
            shared_tied_orders.append(
                build_tied_decoding_order(chain_M_combined, r_tied, tied_groups, device)
            )
            r_untied = torch.randn(chain_M_combined.shape, generator=order_gen, device=device)
            shared_untied_randns.append(r_untied)

        wt_scores = score_tetramer_seq(
            wt_resolved, X, S, mask, chain_M_combined, residue_idx, chain_encoding_all,
            shared_tied_orders, shared_untied_randns,
        )

        # Composition-matched shuffled-designable negative control
        shuffled_resolved = make_shuffled_designable_sequence(
            wt_resolved, designable_list, derive_seed(base_seed, f"shuffle:{tier_id}")
        )
        ok_shuf, shuf_reasons, _ = validate_candidate_tetramer(
            {ch: shuffled_resolved for ch in chains_list},
            wt_mature, set(fixed_set), mandatory_positions, native_cys_positions, span_end, unresolved_tail, None,
        )
        if not ok_shuf:
            raise RuntimeError(f"Shuffled negative control violated fixed constraints in {tier_id}: {shuf_reasons}")
        shuf_scores = score_tetramer_seq(
            shuffled_resolved, X, S, mask, chain_M_combined, residue_idx, chain_encoding_all,
            shared_tied_orders, shared_untied_randns,
        )
        shuf_delta = shuf_scores["designed_nll_tied_mean"] - wt_scores["designed_nll_tied_mean"]
        if shuf_delta < min_neg_ctrl_delta:
            raise RuntimeError(
                f"Negative control failed in {tier_id}: shuffled delta NLL vs WT = {shuf_delta:.4f} "
                f"< required +{min_neg_ctrl_delta:.4f}"
            )

        # Sample homotetramer candidates across temperatures
        dedup_records: dict[str, dict[str, Any]] = {}
        raw_draw_count = 0
        for temp in temperatures:
            temp_seed = derive_seed(base_seed, f"sample:{tier_id}:{temp:.3f}")
            torch.manual_seed(temp_seed)
            np.random.seed(temp_seed)
            random.seed(temp_seed)

            with torch.no_grad():
                for sample_idx in range(1, samples_per_temp + 1):
                    raw_draw_count += 1
                    randn_sample = torch.randn(chain_M.shape, device=device)
                    sample_dict = model.tied_sample(
                        X, randn_sample, S, chain_M, chain_encoding_all, residue_idx,
                        mask=mask, temperature=temp, omit_AAs_np=omit_aas_np,
                        bias_AAs_np=bias_aas_np, chain_M_pos=chain_M_pos,
                        omit_AA_mask=omit_AA_mask, pssm_coef=pssm_coef,
                        pssm_bias=pssm_bias, pssm_multi=0.0,
                        pssm_log_odds_flag=False, pssm_log_odds_mask=pssm_log_odds_mask,
                        pssm_bias_flag=False, tied_pos=tied_groups,
                        tied_beta=tied_beta, bias_by_res=bias_by_res_all,
                    )
                    S_sample = sample_dict["S"]
                    lp_sample = model(
                        X, S_sample, mask, chain_M_combined, residue_idx, chain_encoding_all,
                        randn_sample, use_input_decoding_order=True,
                        decoding_order=sample_dict["decoding_order"],
                    )
                    s_design_nll = float(_scores(S_sample, lp_sample, mask * chain_M_combined)[0].item())
                    s_global_nll = float(_scores(S_sample, lp_sample, mask)[0].item())

                    full_concat = _S_to_seq(S_sample[0], chain_M[0])
                    if len(full_concat) != 4 * span_end:
                        raise RuntimeError(f"Unexpected sampled concat length {len(full_concat)}")
                    chain_seqs = {
                        ch: full_concat[i * span_end : (i + 1) * span_end]
                        for i, ch in enumerate(chains_list)
                    }
                    valid, reject_reasons, full_mature = validate_candidate_tetramer(
                        chain_seqs, wt_mature, set(fixed_set), mandatory_positions,
                        native_cys_positions, span_end, unresolved_tail, max_mutations=None,
                    )
                    if not valid:
                        raise RuntimeError(
                            f"Sampled sequence violated hard structural/symmetry invariants in {tier_id}: "
                            f"{reject_reasons}"
                        )

                    rec = dedup_records.get(full_mature)
                    if rec is None:
                        dedup_records[full_mature] = {
                            "resolved_seq": chain_seqs["A"],
                            "mature_seq": full_mature,
                            "sample_multiplicity": 1,
                            "sampled_temperatures": [temp],
                            "first_seed": temp_seed,
                            "first_sample_index": sample_idx,
                            "best_sample_time_designed_nll": s_design_nll,
                            "best_sample_time_global_nll": s_global_nll,
                        }
                    else:
                        rec["sample_multiplicity"] = int(rec["sample_multiplicity"]) + 1
                        if temp not in rec["sampled_temperatures"]:
                            rec["sampled_temperatures"].append(temp)
                        if s_design_nll < float(rec["best_sample_time_designed_nll"]):
                            rec["best_sample_time_designed_nll"] = s_design_nll
                            rec["best_sample_time_global_nll"] = s_global_nll

        # Score all unique candidates in this tier under the exact shared decoding orders
        tier_candidates: list[dict[str, Any]] = []
        for unique_seq in sorted(dedup_records.keys()):
            drec = dedup_records[unique_seq]
            eval_scores = score_tetramer_seq(
                str(drec["resolved_seq"]), X, S, mask, chain_M_combined, residue_idx,
                chain_encoding_all, shared_tied_orders, shared_untied_randns,
            )
            paired_deltas = [
                c_val - w_val
                for c_val, w_val in zip(eval_scores["tied_design_nlls"], wt_scores["tied_design_nlls"])
            ]
            mutations_pdb: list[str] = []
            mutations_uniprot: list[str] = []
            for p_pos, (wt_aa, cand_aa) in enumerate(zip(wt_mature, unique_seq), start=1):
                if wt_aa != cand_aa:
                    mutations_pdb.append(f"{wt_aa}{p_pos}{cand_aa}")
                    mutations_uniprot.append(f"{wt_aa}{p_pos + offset}{cand_aa}")

            mut_count = len(mutations_pdb)
            design_recovered = len(designable_list) - mut_count
            tier_candidates.append(
                {
                    "tier_id": tier_id,
                    "tier_role": str(tier_cfg["role"]),
                    "mature_sequence": unique_seq,
                    "precursor_sequence": "M" + unique_seq,
                    "sample_multiplicity": int(drec["sample_multiplicity"]),
                    "sampled_temperatures": sorted(drec["sampled_temperatures"]),
                    "first_seed": int(drec["first_seed"]),
                    "first_sample_index": int(drec["first_sample_index"]),
                    "mutation_count": mut_count,
                    "mature_sequence_identity": (len(wt_mature) - mut_count) / len(wt_mature),
                    "resolved_sequence_identity": (span_end - mut_count) / span_end,
                    "designable_recovery_rate": design_recovered / len(designable_list),
                    "mutations_pdb_mature": mutations_pdb,
                    "mutations_uniprot_q00511": mutations_uniprot,
                    "designed_nll_tied_mean": eval_scores["designed_nll_tied_mean"],
                    "designed_nll_tied_sd": eval_scores["designed_nll_tied_sd"],
                    "wt_designed_nll_tied_mean": wt_scores["designed_nll_tied_mean"],
                    "wt_designed_nll_tied_sd": wt_scores["designed_nll_tied_sd"],
                    "delta_designed_nll_vs_wt_mean": float(np.mean(paired_deltas)),
                    "delta_designed_nll_vs_wt_sd": float(np.std(paired_deltas, ddof=0)),
                    "n_orders_better_than_wt": sum(1 for d in paired_deltas if d < 0.0),
                    "global_nll_tied_mean": eval_scores["global_nll_tied_mean"],
                    "global_nll_tied_sd": eval_scores["global_nll_tied_sd"],
                    "wt_global_nll_tied_mean": wt_scores["global_nll_tied_mean"],
                    "designed_nll_untied_mean": eval_scores["designed_nll_untied_mean"],
                    "designed_nll_untied_sd": eval_scores["designed_nll_untied_sd"],
                    "wt_designed_nll_untied_mean": wt_scores["designed_nll_untied_mean"],
                    "best_sample_time_designed_nll": float(drec["best_sample_time_designed_nll"]),
                    "best_sample_time_global_nll": float(drec["best_sample_time_global_nll"]),
                }
            )

        tier_candidates.sort(
            key=lambda c: (
                float(c["designed_nll_tied_mean"]),
                float(c["global_nll_tied_mean"]),
                str(c["mature_sequence"]),
            )
        )
        for rank_idx, cand in enumerate(tier_candidates, start=1):
            cand["within_tier_nll_rank"] = rank_idx
            cand["candidate_id"] = f"{tier_id}__cand_{rank_idx:02d}"

        # Primary shortlist + clustering
        prim_min_mut = int(scfg["primary_min_mutations"])
        prim_max_mut = int(scfg["primary_max_mutations"])
        prim_hamming = int(scfg["primary_min_cluster_hamming"])
        shortlist_k = int(scfg["shortlist_per_tier"])
        req_neg = bool(scfg["require_negative_delta_designed_nll_vs_wt"])

        leaders, cluster_map = select_diversified_shortlist(
            tier_candidates, prim_min_mut, prim_max_mut, prim_hamming, shortlist_k, req_neg
        )
        leader_ids = {str(c["candidate_id"]): idx + 1 for idx, c in enumerate(leaders)}

        for cand in tier_candidates:
            cid = str(cand["candidate_id"])
            mut_c = int(cand["mutation_count"])
            passes_burden = prim_min_mut <= mut_c <= prim_max_mut
            passes_wt = (not req_neg) or (float(cand["delta_designed_nll_vs_wt_mean"]) < 0.0)
            cand["nominate_to_primary_panel"] = nominate_primary
            cand["passes_primary_mutation_burden"] = passes_burden
            cand["passes_wt_improvement_gate"] = passes_wt
            cand["eligible_for_tier_clustering"] = passes_burden and passes_wt
            cand["eligible_for_primary_shortlist"] = nominate_primary and passes_burden and passes_wt
            cand["diversity_cluster_id"] = cluster_map.get(cid)
            cand["tier_shortlist_slot"] = leader_ids.get(cid) if nominate_primary else None
            cand["sensitivity_arm_slot"] = None if nominate_primary else leader_ids.get(cid)
            cand["epistemic_status"] = "unvalidated_computational_hypothesis"

        for slot_idx, leader in enumerate(leaders, start=1):
            entry = dict(leader)
            if nominate_primary:
                entry["tier_shortlist_slot"] = slot_idx
                shortlist_panel.append(entry)
            else:
                entry["sensitivity_arm_slot"] = slot_idx
                sensitivity_arm_panel.append(entry)

        # Sensitivity grid (mutation cap x cluster Hamming distance) + tied-vs-untied concordance
        sens_grid: list[dict[str, Any]] = []
        for max_m in scfg["sensitivity_max_mutations"]:
            for min_h in scfg["sensitivity_min_cluster_hamming"]:
                s_leaders, s_clusters = select_diversified_shortlist(
                    tier_candidates, prim_min_mut, int(max_m), int(min_h), shortlist_k, req_neg
                )
                sens_grid.append(
                    {
                        "max_mutations": int(max_m),
                        "min_cluster_hamming": int(min_h),
                        "eligible_candidate_count": len(s_clusters),
                        "cluster_count": len(set(s_clusters.values())),
                        "selected_candidate_ids": [str(x["candidate_id"]) for x in s_leaders],
                    }
                )

        spearman_tu = spearman_rank_corr(
            [float(c["designed_nll_tied_mean"]) for c in tier_candidates],
            [float(c["designed_nll_untied_mean"]) for c in tier_candidates],
        )

        mut_counts = [int(c["mutation_count"]) for c in tier_candidates]
        tier_summaries.append(
            {
                "tier_id": tier_id,
                "role": str(tier_cfg["role"]),
                "nominate_to_primary_panel": nominate_primary,
                "pocket_heavy_cutoff_angstrom": pocket_cut,
                "conservation_cutoff": cons_cut,
                "lock_intersubunit_interface": lock_iface,
                "interface_heavy_cutoff_angstrom": iface_cut,
                "fixed_resolved_count": len(fixed_set),
                "designable_resolved_count": len(designable_list),
                "unlocked_3bjp_site_ac1_pdb_positions": unlocked_site_ac1,
                "unlocked_na_45A_shell_pdb_positions": unlocked_na_45a,
                "raw_sampled_count": raw_draw_count,
                "unique_candidate_count": len(tier_candidates),
                "sampled_mutation_count_min": min(mut_counts),
                "sampled_mutation_count_max": max(mut_counts),
                "wt_designed_nll_tied_mean": round(wt_scores["designed_nll_tied_mean"], 6),
                "wt_designed_nll_tied_sd": round(wt_scores["designed_nll_tied_sd"], 6),
                "wt_global_nll_tied_mean": round(wt_scores["global_nll_tied_mean"], 6),
                "wt_designed_nll_untied_mean": round(wt_scores["designed_nll_untied_mean"], 6),
                "shuffled_negative_control_designed_nll_tied_mean": round(
                    shuf_scores["designed_nll_tied_mean"], 6
                ),
                "shuffled_negative_control_delta_vs_wt": round(shuf_delta, 6),
                "passes_mutation_burden_count": sum(
                    1 for c in tier_candidates if c["passes_primary_mutation_burden"]
                ),
                "passes_wt_improvement_count": sum(
                    1 for c in tier_candidates if c["passes_wt_improvement_gate"]
                ),
                "eligible_tier_clustering_count": sum(
                    1 for c in tier_candidates if c["eligible_for_tier_clustering"]
                ),
                "eligible_primary_count": sum(
                    1 for c in tier_candidates if c["eligible_for_primary_shortlist"]
                ),
                "nominated_shortlist_ids": (
                    [str(x["candidate_id"]) for x in leaders] if nominate_primary else []
                ),
                "sensitivity_arm_leader_ids": (
                    [] if nominate_primary else [str(x["candidate_id"]) for x in leaders]
                ),
                "tied_vs_untied_spearman_rho": round(spearman_tu, 6) if spearman_tu is not None else None,
                "sensitivity_grid": sens_grid,
            }
        )
        all_candidates.extend(tier_candidates)

    return {
        "commit": mpnn_commit,
        "weight_member_path": weight_rel_member,
        "pdb_name": pdb_name,
        "checkpoint_num_edges": int(checkpoint["num_edges"]),
        "checkpoint_noise_level": float(checkpoint["noise_level"]),
        "tier_masks": tier_masks,
        "tier_summaries": tier_summaries,
        "all_candidates": all_candidates,
        "shortlist_panel": shortlist_panel,
        "sensitivity_arm_panel": sensitivity_arm_panel,
    }


def write_success_outputs(
    rules: dict[str, Any],
    rules_sha: str,
    manifest_sha: str,
    runtime_info: dict[str, Any],
    seq_info: dict[str, Any],
    struct_info: dict[str, Any],
    cons_info: dict[str, Any],
    validator_checks: dict[str, Any],
    mpnn_results: dict[str, Any],
) -> None:
    if OUTPUTS_DIR.exists():
        shutil.rmtree(OUTPUTS_DIR)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    tcfg = rules["target_identity"]
    span_start, span_end = int(tcfg["common_resolved_pdb_span"][0]), int(tcfg["common_resolved_pdb_span"][1])
    offset = int(tcfg["uniprot_minus_pdb_offset"])
    mature_seq = str(seq_info["mature_seq"])
    mandatory_map = seq_info["mandatory_map"]
    tier_ids = [str(t["tier_id"]) for t in rules["constraint_tiers"]]

    # 1. outputs/position_protection_table.csv
    pos_csv_path = OUTPUTS_DIR / "position_protection_table.csv"
    with pos_csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "pdb_mature_pos",
                "uniprot_q00511_pos",
                "wt_aa",
                "resolved_in_1r56_common_span",
                "mandatory_role",
                "min_heavy_dist_3bjp_angstrom",
                "min_heavy_dist_1r56_proj_angstrom",
                "min_heavy_dist_3bjp_na_angstrom",
                "min_intersubunit_heavy_dist_1r56_angstrom",
                "uniref50_nongap_count",
                "uniref50_wt_freq",
                "uniref50_plurality_aa",
                "uniref50_max_freq",
                "uniref50_is_wt_plurality",
                *tier_ids,
            ]
        )
        for m_pos in range(1, len(mature_seq) + 1):
            resolved = span_start <= m_pos <= span_end
            c_rec = cons_info["per_mature_pos"][m_pos]
            m_role = mandatory_map[m_pos]["role"] if m_pos in mandatory_map else (
                "unresolved_cterm_wt_locked" if not resolved else ""
            )
            tier_statuses = [
                ("fixed_unresolved" if not resolved else (
                    "fixed" if m_pos in mpnn_results["tier_masks"][tid] else "designable"
                ))
                for tid in tier_ids
            ]
            writer.writerow(
                [
                    m_pos,
                    m_pos + offset,
                    mature_seq[m_pos - 1],
                    "yes" if resolved else "no",
                    m_role,
                    f"{struct_info['dist_3bjp_native'][m_pos]:.4f}" if resolved else "",
                    f"{struct_info['dist_1r56_projected'][m_pos]:.4f}" if resolved else "",
                    f"{struct_info['dist_3bjp_na'][m_pos]:.4f}" if resolved else "",
                    f"{struct_info['dist_intersubunit_1r56'][m_pos]:.4f}" if resolved else "",
                    c_rec["nongap_count"],
                    f"{c_rec['wt_freq']:.4f}",
                    c_rec["plurality_aa"],
                    f"{c_rec['max_freq']:.4f}",
                    "yes" if c_rec["is_wt_plurality"] else "no",
                    *tier_statuses,
                ]
            )

    # 2. outputs/candidates_all.csv
    cand_csv_path = OUTPUTS_DIR / "candidates_all.csv"
    with cand_csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "candidate_id",
                "tier_id",
                "within_tier_nll_rank",
                "first_seed",
                "first_sample_index",
                "sample_multiplicity",
                "sampled_temperatures",
                "mutation_count",
                "mature_sequence_identity",
                "resolved_sequence_identity",
                "designable_recovery_rate",
                "designed_nll_tied_mean",
                "designed_nll_tied_sd",
                "wt_designed_nll_tied_mean",
                "delta_designed_nll_vs_wt_mean",
                "delta_designed_nll_vs_wt_sd",
                "n_orders_better_than_wt",
                "global_nll_tied_mean",
                "global_nll_tied_sd",
                "designed_nll_untied_mean",
                "designed_nll_untied_sd",
                "best_sample_time_designed_nll",
                "nominate_to_primary_panel",
                "passes_primary_mutation_burden",
                "passes_wt_improvement_gate",
                "eligible_for_tier_clustering",
                "eligible_for_primary_shortlist",
                "diversity_cluster_id",
                "tier_shortlist_slot",
                "sensitivity_arm_slot",
                "mutations_pdb_mature",
                "mutations_uniprot_q00511",
            ]
        )
        for c in mpnn_results["all_candidates"]:
            writer.writerow(
                [
                    c["candidate_id"],
                    c["tier_id"],
                    c["within_tier_nll_rank"],
                    c["first_seed"],
                    c["first_sample_index"],
                    c["sample_multiplicity"],
                    ";".join(f"{t:.1f}" for t in c["sampled_temperatures"]),
                    c["mutation_count"],
                    f"{c['mature_sequence_identity']:.4f}",
                    f"{c['resolved_sequence_identity']:.4f}",
                    f"{c['designable_recovery_rate']:.4f}",
                    f"{c['designed_nll_tied_mean']:.6f}",
                    f"{c['designed_nll_tied_sd']:.6f}",
                    f"{c['wt_designed_nll_tied_mean']:.6f}",
                    f"{c['delta_designed_nll_vs_wt_mean']:.6f}",
                    f"{c['delta_designed_nll_vs_wt_sd']:.6f}",
                    c["n_orders_better_than_wt"],
                    f"{c['global_nll_tied_mean']:.6f}",
                    f"{c['global_nll_tied_sd']:.6f}",
                    f"{c['designed_nll_untied_mean']:.6f}",
                    f"{c['designed_nll_untied_sd']:.6f}",
                    f"{c['best_sample_time_designed_nll']:.6f}",
                    "yes" if c["nominate_to_primary_panel"] else "no",
                    "yes" if c["passes_primary_mutation_burden"] else "no",
                    "yes" if c["passes_wt_improvement_gate"] else "no",
                    "yes" if c["eligible_for_tier_clustering"] else "no",
                    "yes" if c["eligible_for_primary_shortlist"] else "no",
                    "" if c["diversity_cluster_id"] is None else c["diversity_cluster_id"],
                    "" if c["tier_shortlist_slot"] is None else c["tier_shortlist_slot"],
                    "" if c["sensitivity_arm_slot"] is None else c["sensitivity_arm_slot"],
                    ";".join(c["mutations_pdb_mature"]),
                    ";".join(c["mutations_uniprot_q00511"]),
                ]
            )

    # 3. outputs/shortlist_panel.json (with cross-tier duplicate mapping and tier-qualified NLLs)
    seq_to_nominations: dict[str, list[dict[str, Any]]] = {}
    for item in mpnn_results["shortlist_panel"]:
        seq_m = str(item["mature_sequence"])
        seq_to_nominations.setdefault(seq_m, []).append(
            {
                "tier_id": item["tier_id"],
                "tier_shortlist_slot": item["tier_shortlist_slot"],
                "candidate_id": item["candidate_id"],
                "designed_nll_tied_mean": round(float(item["designed_nll_tied_mean"]), 6),
                "global_nll_tied_mean": round(float(item["global_nll_tied_mean"]), 6),
            }
        )

    shortlist_clean = []
    unique_nominated_sequences: list[dict[str, Any]] = []
    seen_nominated_seqs: set[str] = set()
    for item in mpnn_results["shortlist_panel"]:
        seq_m = str(item["mature_sequence"])
        noms = seq_to_nominations[seq_m]
        rec_clean = {
            "candidate_id": item["candidate_id"],
            "tier_id": item["tier_id"],
            "tier_role": item["tier_role"],
            "tier_shortlist_slot": item["tier_shortlist_slot"],
            "nominated_in_tiers": noms,
            "is_cross_tier_duplicate": len(noms) > 1,
            "epistemic_status": item["epistemic_status"],
            "first_seed": item["first_seed"],
            "first_sample_index": item["first_sample_index"],
            "sample_multiplicity": item["sample_multiplicity"],
            "sampled_temperatures": item["sampled_temperatures"],
            "mutation_count": item["mutation_count"],
            "mature_sequence_identity": round(float(item["mature_sequence_identity"]), 6),
            "resolved_sequence_identity": round(float(item["resolved_sequence_identity"]), 6),
            "designable_recovery_rate": round(float(item["designable_recovery_rate"]), 6),
            "designed_nll_tied_mean": round(float(item["designed_nll_tied_mean"]), 6),
            "designed_nll_tied_sd": round(float(item["designed_nll_tied_sd"]), 6),
            "wt_designed_nll_tied_mean": round(float(item["wt_designed_nll_tied_mean"]), 6),
            "delta_designed_nll_vs_wt_mean": round(float(item["delta_designed_nll_vs_wt_mean"]), 6),
            "delta_designed_nll_vs_wt_sd": round(float(item["delta_designed_nll_vs_wt_sd"]), 6),
            "n_orders_better_than_wt": item["n_orders_better_than_wt"],
            "global_nll_tied_mean": round(float(item["global_nll_tied_mean"]), 6),
            "global_nll_tied_sd": round(float(item["global_nll_tied_sd"]), 6),
            "designed_nll_untied_mean": round(float(item["designed_nll_untied_mean"]), 6),
            "designed_nll_untied_sd": round(float(item["designed_nll_untied_sd"]), 6),
            "diversity_cluster_id": item["diversity_cluster_id"],
            "mutations_pdb_mature": item["mutations_pdb_mature"],
            "mutations_uniprot_q00511": item["mutations_uniprot_q00511"],
            "mature_sequence_301aa": seq_m,
            "precursor_sequence_302aa": item["precursor_sequence"],
        }
        shortlist_clean.append(rec_clean)
        if seq_m not in seen_nominated_seqs:
            seen_nominated_seqs.add(seq_m)
            unique_nominated_sequences.append(
                {
                    "primary_candidate_id": item["candidate_id"],
                    "primary_tier_id": item["tier_id"],
                    "nominated_in_tiers": noms,
                    "epistemic_status": item["epistemic_status"],
                    "mutation_count": item["mutation_count"],
                    "mature_sequence_identity": round(float(item["mature_sequence_identity"]), 6),
                    "primary_tier_designed_nll_tied_mean": round(float(item["designed_nll_tied_mean"]), 6),
                    "primary_tier_global_nll_tied_mean": round(float(item["global_nll_tied_mean"]), 6),
                    "mutations_pdb_mature": item["mutations_pdb_mature"],
                    "mutations_uniprot_q00511": item["mutations_uniprot_q00511"],
                    "mature_sequence_301aa": seq_m,
                    "precursor_sequence_302aa": item["precursor_sequence"],
                }
            )

    sensitivity_arm_clean = [
        {
            "candidate_id": item["candidate_id"],
            "tier_id": item["tier_id"],
            "tier_role": item["tier_role"],
            "nominate_to_primary_panel": False,
            "sensitivity_arm_slot": item["sensitivity_arm_slot"],
            "epistemic_status": item["epistemic_status"],
            "mutation_count": item["mutation_count"],
            "mature_sequence_identity": round(float(item["mature_sequence_identity"]), 6),
            "designed_nll_tied_mean": round(float(item["designed_nll_tied_mean"]), 6),
            "designed_nll_tied_sd": round(float(item["designed_nll_tied_sd"]), 6),
            "delta_designed_nll_vs_wt_mean": round(float(item["delta_designed_nll_vs_wt_mean"]), 6),
            "global_nll_tied_mean": round(float(item["global_nll_tied_mean"]), 6),
            "mutations_pdb_mature": item["mutations_pdb_mature"],
            "mutations_uniprot_q00511": item["mutations_uniprot_q00511"],
        }
        for item in mpnn_results["sensitivity_arm_panel"]
    ]

    panel_verdict = (
        "CANDIDATE_PANEL_NOMINATED" if len(unique_nominated_sequences) > 0 else "NO_ELIGIBLE_CANDIDATES"
    )
    cross_tier_hammings = [
        hamming_distance(
            str(unique_nominated_sequences[i]["mature_sequence_301aa"]),
            str(unique_nominated_sequences[j]["mature_sequence_301aa"]),
        )
        for i in range(len(unique_nominated_sequences))
        for j in range(i + 1, len(unique_nominated_sequences))
    ]
    min_cross_tier_pairwise_hamming = min(cross_tier_hammings) if cross_tier_hammings else None
    max_cross_tier_pairwise_hamming = max(cross_tier_hammings) if cross_tier_hammings else None

    (OUTPUTS_DIR / "shortlist_panel.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "experiment_id": "comp-051",
                "panel_verdict": panel_verdict,
                "epistemic_status": "unvalidated_computational_hypotheses",
                "primary_nominating_tier_ids": [
                    ts["tier_id"] for ts in mpnn_results["tier_summaries"] if ts["nominate_to_primary_panel"]
                ],
                "sensitivity_only_tier_ids": [
                    ts["tier_id"] for ts in mpnn_results["tier_summaries"] if not ts["nominate_to_primary_panel"]
                ],
                "nominated_tier_slot_count": len(shortlist_clean),
                "unique_nominated_sequence_count": len(unique_nominated_sequences),
                "min_cross_tier_pairwise_hamming": min_cross_tier_pairwise_hamming,
                "max_cross_tier_pairwise_hamming": max_cross_tier_pairwise_hamming,
                "wild_type_control": {
                    "uniprot_accession": "Q00511",
                    "mature_sequence_301aa": mature_seq,
                    "precursor_sequence_302aa": seq_info["precursor_seq"],
                },
                "nominated_candidates": shortlist_clean,
                "unique_nominated_sequences": unique_nominated_sequences,
                "sensitivity_arm_candidates": sensitivity_arm_clean,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    # 4. outputs/shortlist_panel.fasta (strictly unique 301-aa mature sequences)
    fasta_lines = [
        f">WT_Q00511_mature_301aa accession=Q00511 len={len(mature_seq)} status=wild_type_control",
        mature_seq,
    ]
    for u_item in unique_nominated_sequences:
        tier_tags = ";".join(
            f"{n['tier_id']}:slot{n['tier_shortlist_slot']}" for n in u_item["nominated_in_tiers"]
        )
        fasta_lines.append(
            f">{u_item['primary_candidate_id']} nominated_tiers={tier_tags} "
            f"mutations={u_item['mutation_count']} mature_identity={u_item['mature_sequence_identity']:.4f} "
            f"primary_tier={u_item['primary_tier_id']} "
            f"primary_tier_global_nll_tied={u_item['primary_tier_global_nll_tied_mean']:.4f} "
            f"status=unvalidated_computational_hypothesis"
        )
        fasta_lines.append(str(u_item["mature_sequence_301aa"]))
    (OUTPUTS_DIR / "shortlist_panel.fasta").write_text("\n".join(fasta_lines) + "\n", encoding="utf-8")

    # 5. outputs/results.json
    total_cross_tier_unique = len({str(c["mature_sequence"]) for c in mpnn_results["all_candidates"]})
    results_doc = {
        "schema_version": 1,
        "experiment_id": "comp-051",
        "method_verdict": "CANDIDATE_RANKING_COMPLETED",
        "panel_verdict": panel_verdict,
        "biological_verdict": "NOT_EVALUATED",
        "epistemic_status": "unvalidated_computational_hypotheses",
        "design_rules_sha256": rules_sha,
        "source_manifest_sha256": manifest_sha,
        "runtime": {
            "python_version": runtime_info["python_version"],
            "platform_system": runtime_info["platform_system"],
            "platform_release": runtime_info["platform_release"],
            "cpu_machine": runtime_info["cpu_machine"],
            "package_versions": runtime_info["package_versions"],
            "verified_inputs": runtime_info["verified_inputs"],
        },
        "structural_normalization": {
            "apo_pdb": "1R56",
            "apo_assembly": 1,
            "apo_deposition_date": struct_info["apo_deposition_date"],
            "chains": list(tcfg["pdb_chains"]),
            "common_resolved_pdb_span": [span_start, span_end],
            "unresolved_cterm_pdb_span": list(tcfg["unresolved_cterm_pdb_span"]),
            "unresolved_cterm_wt_sequence": str(tcfg["unresolved_cterm_wt_sequence"]),
            "normalized_1r56_pdb_sha256": struct_info["normalized_pdb_sha256"],
            "normalized_1r56_atom_count": struct_info["normalized_atom_count"],
            "verified_cispep_prolines_pdb": struct_info["verified_cispep_prolines_pdb"],
            "verified_3bjp_site_ac1_pdb": struct_info["verified_3bjp_site_ac1_pdb"],
            "verified_3bjp_site_ac3_pdb": struct_info["verified_3bjp_site_ac3_pdb"],
            "na_shell_45a_pdb": struct_info["na_shell_45a_pdb"],
            "ser295_sac1_cap_min_dist_angstrom": struct_info["ser295_sac1_cap_min_dist_angstrom"],
            "holo_reference_pdb": "3BJP",
            "holo_deposition_date": struct_info["holo_deposition_date"],
            "holo_model_permutation_for_ABCD": struct_info["holo_model_permutation_for_ABCD"],
            "tetramer_1180_ca_rmsd_angstrom": struct_info["tetramer_1180_ca_rmsd_angstrom"],
            "active_site_ligand_heavy_atoms": struct_info["ligand_heavy_atom_count"],
            "structural_na_ion_count": struct_info["structural_na_ion_count"],
            "glu136_na_min_dist_angstrom": struct_info["glu136_na_min_dist_angstrom"],
            "residue_137_verified_as": mature_seq[136],
            "residue_254_verified_as": mature_seq[253],
            "native_cysteines_pdb_mature": seq_info["native_cys_pdb"],
            "q00511_pdb_entries_le_training_res_count": seq_info["q00511_pdb_le_training_res_count"],
        },
        "conservation_summary": {
            "raw_uniref50_clusters": cons_info["raw_cluster_count"],
            "retained_homologous_clusters": cons_info["retained_cluster_count"],
            "excluded_nonstandard_aa_clusters": cons_info["excluded_nonstandard_aa_count"],
            "excluded_low_score_or_identity_clusters": cons_info["excluded_low_score_or_identity_count"],
            "excluded_partial_tfold_span_clusters": cons_info["excluded_partial_tfold_span_count"],
            "msa_engine": cons_info["msa_engine"],
            "msa_column_count": cons_info["msa_column_count"],
            "resolved_nongap_min_count": cons_info["resolved_nongap_min_count"],
            "resolved_nongap_min_fraction": cons_info["resolved_nongap_min_fraction"],
            "resolved_nongap_median_count": cons_info["resolved_nongap_median_count"],
            "resolved_nongap_median_fraction": cons_info["resolved_nongap_median_fraction"],
            "resolved_nongap_mean_fraction": cons_info["resolved_nongap_mean_fraction"],
            "resolved_positions_ge_80pct_nongap": cons_info["resolved_positions_ge_80pct_nongap"],
            "anchor_register_check_passed": cons_info["anchor_register_check_passed"],
            "anchor_register_diagnostics": cons_info["anchor_register_diagnostics"],
        },
        "controls": {
            "validator_unit_checks": validator_checks,
            "shuffled_negative_controls_all_passed": True,
        },
        "proteinmpnn_model": {
            "commit": mpnn_results["commit"],
            "model_name": rules["proteinmpnn_sampling_and_scoring"]["model_name"],
            "weight_member_path": mpnn_results["weight_member_path"],
            "ca_only": bool(rules["proteinmpnn_sampling_and_scoring"]["ca_only"]),
            "use_soluble_model": bool(rules["proteinmpnn_sampling_and_scoring"]["use_soluble_model"]),
            "backbone_noise_angstrom": float(rules["proteinmpnn_sampling_and_scoring"]["backbone_noise"]),
            "num_edges": mpnn_results["checkpoint_num_edges"],
            "training_noise_angstrom": mpnn_results["checkpoint_noise_level"],
            "training_set_cutoff": (
                f"pdb_2021aug02 ({rules['proteinmpnn_sampling_and_scoring']['training_cutoff_date']}, "
                f"X-ray/cryo-EM <= {rules['proteinmpnn_sampling_and_scoring']['training_max_resolution_angstrom']} A)"
            ),
            "target_pre_cutoff_pdb_2021aug02_eligible": True,
            "target_pre_cutoff_note": (
                f"Preflight-verified: 1R56 (HEADER deposition {struct_info['apo_deposition_date']}, 2.30 A), "
                f"3BJP (HEADER deposition {struct_info['holo_deposition_date']}, 1.80 A), and "
                f"{seq_info['q00511_pdb_le_training_res_count']} Q00511 PDB entries in Q00511.json have resolution "
                f"<= {rules['proteinmpnn_sampling_and_scoring']['training_max_resolution_angstrom']} A (>50 deposited "
                f"before {rules['proteinmpnn_sampling_and_scoring']['training_cutoff_date']}); 1R56/Q00511 is a "
                "pre-cutoff in-distribution crystal backbone eligible for pdb_2021aug02 rather than a post-cutoff fold."
            ),
            "orthogonal_structure_or_ddg_filter_applied": False,
            "omit_aas": rules["proteinmpnn_sampling_and_scoring"]["omit_aas"],
            "temperatures": rules["proteinmpnn_sampling_and_scoring"]["temperatures"],
            "samples_per_temperature_per_tier": rules["proteinmpnn_sampling_and_scoring"]["samples_per_temperature"],
            "scoring_order_replicates": rules["proteinmpnn_sampling_and_scoring"]["scoring_order_replicates"],
        },
        "tier_summaries": mpnn_results["tier_summaries"],
        "total_within_tier_unique_candidates": len(mpnn_results["all_candidates"]),
        "total_cross_tier_unique_sequences": total_cross_tier_unique,
        "nominated_shortlist_count": len(shortlist_clean),
        "unique_nominated_sequence_count": len(unique_nominated_sequences),
        "min_cross_tier_pairwise_hamming": min_cross_tier_pairwise_hamming,
        "max_cross_tier_pairwise_hamming": max_cross_tier_pairwise_hamming,
        "nominated_candidate_ids": [item["candidate_id"] for item in shortlist_clean],
        "unique_nominated_primary_ids": [u["primary_candidate_id"] for u in unique_nominated_sequences],
        "forbidden_inferences": FORBIDDEN_INFERENCES,
    }
    (OUTPUTS_DIR / "results.json").write_text(
        json.dumps(results_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # 6. outputs/summary.md
    min_ct_ham_str = "n/a (<2 sequences)" if min_cross_tier_pairwise_hamming is None else (
        f"{min_cross_tier_pairwise_hamming}..{max_cross_tier_pairwise_hamming} mutations"
    )
    na_tier_str = "; ".join(
        f"`{ts['tier_id']}` ({'primary' if ts['nominate_to_primary_panel'] else 'sensitivity-only'}): "
        f"unlocked `<= 4.5 Å` `Na+`-shell = `{ts['unlocked_na_45A_shell_pdb_positions']}`"
        for ts in mpnn_results["tier_summaries"]
    )
    lines = [
        "# COMP-051 — Output Summary",
        "",
        "- **Method verdict:** `CANDIDATE_RANKING_COMPLETED`",
        f"- **Panel verdict:** `{panel_verdict}` (`{len(shortlist_clean)}` primary tier-slot nominations across `T1..T3`; `{len(unique_nominated_sequences)}` cross-tier unique 301-aa primary sequences; pairwise Hamming range across unique nominated sequences: `{min_ct_ham_str}`; `T4` retained strictly as a non-nominating sensitivity arm)",
        "- **Biological verdict:** `NOT_EVALUATED`",
        "- **Epistemic status:** All sequences in `shortlist_panel.json` / `shortlist_panel.fasta` are **unvalidated computational hypotheses**.",
        "",
        "## Structural, Conservation, Pre-Cutoff Eligibility, and Control Diagnostics",
        "",
        f"- **Target sequence:** UniProt `Q00511` (`302` aa precursor; `301` aa mature `PDB_mature 1..301`; `UniProt = PDB_mature + 1`). Verified `Gly137` (`PDB 137`), `Asn254` (`PDB 254`), crystallographic `CISPEP` prolines `{struct_info['verified_cispep_prolines_pdb']}`, `Glu136` coordination to crystallographic `Na+` (`{struct_info['glu136_na_min_dist_angstrom']:.4f} Å` across `{struct_info['structural_na_ion_count']}` `3BJP` `NA` ions; `SITE AC1` `{struct_info['verified_3bjp_site_ac1_pdb']}`), and `Ser295` stripped-*N*-acetyl/`295|296` splice lock (`SITE AC3` `{struct_info['verified_3bjp_site_ac3_pdb']}`; stripped `SAC 1` cap distance `{struct_info['ser295_sac1_cap_min_dist_angstrom']:.4f} Å`).",
        f"- **Normalized apo backbone:** `1R56` biological assembly 1 (`MODEL 1`, chains `A, B, C, D`), common resolved span `1..295` (`{struct_info['normalized_atom_count']}` heavy atoms; SHA-256 `{struct_info['normalized_pdb_sha256'][:16]}…`); unresolved C-terminus `296..301` (`SLKSKL`, containing PTS1 `SKL`) locked to wild type.",
        f"- **Active-site & `Na+` boundary:** `3BJP` (`Q00511` + `URC` + `CYN`, `{struct_info['ligand_heavy_atom_count']}` ligand heavy atoms across 4 active sites) aligns to normalized `1R56` across all `1,180` Cα atoms with Kabsch RMSD `{struct_info['tetramer_1180_ca_rmsd_angstrom']:.4f} Å`. Full `<= 4.5 Å` `Na+` shell in `3BJP` is `{struct_info['na_shell_45a_pdb']}`; per-tier `Na+`-shell status: {na_tier_str}.",
        f"- **UniRef50 + `{cons_info['msa_engine']}` conservation MSA:** `{cons_info['retained_cluster_count']}` / `{cons_info['raw_cluster_count']}` full-two-T-fold homolog clusters retained after paired-residue coverage (`>= 0.80`), identity (`>= 0.25`), and N/C span filtering + HSP trimming (`{cons_info['msa_column_count']}` MSA columns; resolved `1..295` non-gap occupancy median `{cons_info['resolved_nongap_median_fraction']*100:.1f}%`, min `{cons_info['resolved_nongap_min_fraction']*100:.1f}%`, `{cons_info['resolved_positions_ge_80pct_nongap']}/295` positions `>= 80%` non-gap; `12/12` N- and C-terminal T-fold anchor register checks `PASSED`).",
        f"- **Pre-`{rules['proteinmpnn_sampling_and_scoring']['training_cutoff_date']}` `pdb_2021aug02` eligibility & single-model scope:** Preflight-verified `1R56` (`HEADER` `{struct_info['apo_deposition_date']}`, `2.30 Å`), `3BJP` (`HEADER` `{struct_info['holo_deposition_date']}`, `1.80 Å`), and `{seq_info['q00511_pdb_le_training_res_count']}` `Q00511` PDB entries (`<= {rules['proteinmpnn_sampling_and_scoring']['training_max_resolution_angstrom']} Å`); `1R56`/`Q00511` is a pre-cutoff in-distribution crystal backbone eligible for `pdb_2021aug02`, and COMP-051 applies no orthogonal structure-prediction (`AlphaFold2`/`ESMFold`) or `ΔΔG` self-consistency filter.",
        f"- **Controls & candidate uniqueness:** Validator unit checks (`PASSED`, `{len(validator_checks['tested_cases'])}/{len(validator_checks['tested_cases'])}` checks) and per-tier shuffled-designable negative controls (`PASSED` in all 4 tiers); `{len(mpnn_results['all_candidates'])}` within-tier unique candidates (`{total_cross_tier_unique}` cross-tier unique sequences).",
        "",
        "## Per-Tier Sampling and Paired Negative-Log-Likelihood Summary",
        "",
        "Designed-position NLLs are averaged over each tier's own designable mask (`R = 10` shared tied decoding orders; lower is more probable under `ProteinMPNN` `v_48_020`) and **cannot** be compared across tiers with different designable masks.",
        "",
        "| Tier | Panel Role | Fixed / Designable (`1..295`) | Unique / `48` Draws | Sampled Mut (`min..max`) | WT Designed NLL (`mean ± SD`) | Shuffled Neg-Ctrl ΔNLL | Pass `1..60` Mut | Pass `ΔNLL < 0` | Tier-Cluster Eligible | Primary Nominated Slots | Tied vs Untied `ρ` |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for ts in mpnn_results["tier_summaries"]:
        rho_str = "n/a" if ts["tied_vs_untied_spearman_rho"] is None else f"{ts['tied_vs_untied_spearman_rho']:.3f}"
        role_str = "primary" if ts["nominate_to_primary_panel"] else "sensitivity-only"
        lines.append(
            f"| `{ts['tier_id']}` | `{role_str}` | `{ts['fixed_resolved_count']} / {ts['designable_resolved_count']}` | "
            f"`{ts['unique_candidate_count']} / {ts['raw_sampled_count']}` | "
            f"`{ts['sampled_mutation_count_min']}..{ts['sampled_mutation_count_max']}` | "
            f"`{ts['wt_designed_nll_tied_mean']:.4f} ± {ts['wt_designed_nll_tied_sd']:.4f}` | "
            f"`+{ts['shuffled_negative_control_delta_vs_wt']:.4f}` | "
            f"`{ts['passes_mutation_burden_count']}` | `{ts['passes_wt_improvement_count']}` | "
            f"`{ts['eligible_tier_clustering_count']}` | `{len(ts['nominated_shortlist_ids'])}` | `{rho_str}` |"
        )

    lines.extend(
        [
            "",
            "## Diversified Per-Tier Nominated Hypotheses (`shortlist_panel.json`)",
            "",
            "| Candidate ID | Tier | Slot | Mutations (`301` aa) | Mature Identity | Designed NLL (`mean ± SD`) | Paired ΔNLL vs WT (`mean ± SD`) | Orders `< WT` | Global NLL (`mean ± SD`) | Nominated In Tiers |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    if shortlist_clean:
        for item in shortlist_clean:
            nom_str = ", ".join(
                f"`{n['tier_id']}`:#{n['tier_shortlist_slot']}" for n in item["nominated_in_tiers"]
            )
            lines.append(
                f"| `{item['candidate_id']}` | `{item['tier_id']}` | `{item['tier_shortlist_slot']}` | "
                f"`{item['mutation_count']}` | `{item['mature_sequence_identity']*100:.1f}%` | "
                f"`{item['designed_nll_tied_mean']:.4f} ± {item['designed_nll_tied_sd']:.4f}` | "
                f"`{item['delta_designed_nll_vs_wt_mean']:+.4f} ± {item['delta_designed_nll_vs_wt_sd']:.4f}` | "
                f"`{item['n_orders_better_than_wt']}/10` | "
                f"`{item['global_nll_tied_mean']:.4f} ± {item['global_nll_tied_sd']:.4f}` | {nom_str} |"
            )
    else:
        lines.append("| *(none)* | — | — | — | — | — | — | — | — | — |")

    lines.extend(
        [
            "",
            "## 9-Cell Sensitivity Grid Summary (`max_mutations` × `min_cluster_hamming`)",
            "",
            "| Tier | `max_mutations` | `min_cluster_hamming = 4` (elig / clust / selected) | `min_cluster_hamming = 6` (elig / clust / selected) | `min_cluster_hamming = 10` (elig / clust / selected) |",
            "|---|---:|---|---|---|",
        ]
    )
    for ts in mpnn_results["tier_summaries"]:
        by_cell = {
            (int(cell["max_mutations"]), int(cell["min_cluster_hamming"])): cell
            for cell in ts["sensitivity_grid"]
        }
        for max_m in rules["selection_and_sensitivity"]["sensitivity_max_mutations"]:
            row_cells = []
            for min_h in rules["selection_and_sensitivity"]["sensitivity_min_cluster_hamming"]:
                cell = by_cell[(int(max_m), int(min_h))]
                sel_str = ", ".join(
                    cid.split("__")[1] for cid in cell["selected_candidate_ids"]
                ) or "none"
                row_cells.append(
                    f"`{cell['eligible_candidate_count']}` / `{cell['cluster_count']}` / `{sel_str}`"
                )
            lines.append(f"| `{ts['tier_id']}` | `{int(max_m)}` | {row_cells[0]} | {row_cells[1]} | {row_cells[2]} |")

    lines.extend(
        [
            "",
            "## Interpretation Boundary",
            "",
            "`ProteinMPNN` negative log-likelihoods are fixed-backbone conditional sequence log-probabilities, not `ΔΔG`, `Tm`, thermodynamic stability, folding, tetramer assembly, expression yield, `kcat`/`Km`, peroxide safety, or protease resistance. Advancement of any nominated candidate requires matched wet-lab comparison against wild-type `Q00511` under identical expression, oligomeric-state, kinetic, peroxide, and challenge assays.",
        ]
    )
    (OUTPUTS_DIR / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    rules_bytes = DESIGN_RULES_PATH.read_bytes()
    manifest_bytes = SOURCE_MANIFEST_PATH.read_bytes()
    rules_sha = sha256_bytes(rules_bytes)
    manifest_sha = sha256_bytes(manifest_bytes)
    rules = json.loads(rules_bytes.decode("utf-8"))
    manifest = json.loads(manifest_bytes.decode("utf-8"))

    try:
        runtime_info = verify_runtime_and_sources(rules, manifest)
        seq_info = verify_target_sequence_and_features(rules, manifest)
        struct_info = normalize_1r56_and_superimpose_3bjp(rules, manifest, str(seq_info["mature_seq"]))
        cons_info = compute_uniref50_conservation(rules, manifest, str(seq_info["precursor_seq"]))
        validator_checks = run_validator_unit_checks(
            str(seq_info["mature_seq"]),
            set(seq_info["mandatory_map"].keys()),
            set(seq_info["native_cys_pdb"]),
            int(rules["target_identity"]["common_resolved_pdb_span"][1]),
            str(rules["target_identity"]["unresolved_cterm_wt_sequence"]),
        )
    except Exception as exc:
        return write_failure_outputs("PREFLIGHT_VERIFICATION", type(exc).__name__, str(exc), rules_sha, manifest_sha)

    try:
        mpnn_results = run_proteinmpnn_tiers(
            rules,
            Path(runtime_info["mpnn_root"]),
            str(runtime_info["mpnn_commit"]),
            dict(runtime_info["mpnn_verified_members"]),
            struct_info,
            cons_info,
            seq_info,
        )
        write_success_outputs(
            rules, rules_sha, manifest_sha, runtime_info, seq_info,
            struct_info, cons_info, validator_checks, mpnn_results,
        )
    except Exception as exc:
        return write_failure_outputs("EXECUTION_OR_CONTROL", type(exc).__name__, str(exc), rules_sha, manifest_sha)

    print(
        f"COMP-051 completed: {len(mpnn_results['shortlist_panel'])} "
        f"shortlisted candidates across {len(mpnn_results['tier_summaries'])} constraint tiers."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
