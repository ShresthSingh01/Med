from __future__ import annotations

import re

# Curated local drug normalization dictionary for CADECv2 boards & common clinical aliases.
# ponytail: static dictionary ceiling (~30 CADECv2 + demo drug forms); upgrade path is RxNorm RXCONSO lookup.
LOCAL_DRUG_NORMALIZATION: dict[str, dict[str, str]] = {
    "cymbalta": {"canonical": "duloxetine", "class": "SNRI", "source": "local_curated_rx_map_v1"},
    "duloxetine": {"canonical": "duloxetine", "class": "SNRI", "source": "local_curated_rx_map_v1"},
    "cozaar": {"canonical": "losartan", "class": "ARB Antihypertensive", "source": "local_curated_rx_map_v1"},
    "losartan": {"canonical": "losartan", "class": "ARB Antihypertensive", "source": "local_curated_rx_map_v1"},
    "diovan": {"canonical": "valsartan", "class": "ARB Antihypertensive", "source": "local_curated_rx_map_v1"},
    "diovan hct": {"canonical": "valsartan / hydrochlorothiazide", "class": "ARB + Diuretic", "source": "local_curated_rx_map_v1"},
    "diovanhct": {"canonical": "valsartan / hydrochlorothiazide", "class": "ARB + Diuretic", "source": "local_curated_rx_map_v1"},
    "valsartan": {"canonical": "valsartan", "class": "ARB Antihypertensive", "source": "local_curated_rx_map_v1"},
    "norvasc": {"canonical": "amlodipine", "class": "Calcium Channel Blocker", "source": "local_curated_rx_map_v1"},
    "amlodipine": {"canonical": "amlodipine", "class": "Calcium Channel Blocker", "source": "local_curated_rx_map_v1"},
    "arthrotec": {"canonical": "diclofenac / misoprostol", "class": "NSAID + Prostaglandin", "source": "local_curated_rx_map_v1"},
    "diclofenac": {"canonical": "diclofenac", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "diclofenac sodium": {"canonical": "diclofenac sodium", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "diclofenac potassium": {"canonical": "diclofenac potassium", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "voltaren": {"canonical": "diclofenac", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "voltaren-xr": {"canonical": "diclofenac extended-release", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "cataflam": {"canonical": "diclofenac potassium", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "cambia": {"canonical": "diclofenac potassium", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "flector": {"canonical": "diclofenac epolamine", "class": "Topical NSAID", "source": "local_curated_rx_map_v1"},
    "pennsaid": {"canonical": "diclofenac sodium topical", "class": "Topical NSAID", "source": "local_curated_rx_map_v1"},
    "solaraze": {"canonical": "diclofenac sodium gel", "class": "Topical NSAID", "source": "local_curated_rx_map_v1"},
    "zipsor": {"canonical": "diclofenac potassium", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "nexium": {"canonical": "esomeprazole", "class": "Proton Pump Inhibitor", "source": "local_curated_rx_map_v1"},
    "esomeprazole": {"canonical": "esomeprazole", "class": "Proton Pump Inhibitor", "source": "local_curated_rx_map_v1"},
    "dexilant": {"canonical": "dexlansoprazole", "class": "Proton Pump Inhibitor", "source": "local_curated_rx_map_v1"},
    "dexlansoprazole": {"canonical": "dexlansoprazole", "class": "Proton Pump Inhibitor", "source": "local_curated_rx_map_v1"},
    "zantac": {"canonical": "ranitidine", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "zantac 150": {"canonical": "ranitidine 150mg", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "zantac 75": {"canonical": "ranitidine 75mg", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "pepcid": {"canonical": "famotidine", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "pepcid ac": {"canonical": "famotidine", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "axid": {"canonical": "nizatidine", "class": "H2 Receptor Antagonist", "source": "local_curated_rx_map_v1"},
    "ibuprofen": {"canonical": "ibuprofen", "class": "NSAID", "source": "local_curated_rx_map_v1"},
    "metformin": {"canonical": "metformin", "class": "Biguanide", "source": "local_curated_rx_map_v1"},
    "lexapro": {"canonical": "escitalopram", "class": "SSRI", "source": "local_curated_rx_map_v1"},
    "prozac": {"canonical": "fluoxetine", "class": "SSRI", "source": "local_curated_rx_map_v1"},
    "zoloft": {"canonical": "sertraline", "class": "SSRI", "source": "local_curated_rx_map_v1"},
    "effexor": {"canonical": "venlafaxine", "class": "SNRI", "source": "local_curated_rx_map_v1"},
    "prilosec": {"canonical": "omeprazole", "class": "Proton Pump Inhibitor", "source": "local_curated_rx_map_v1"},
}


def normalize_drug_mention(surface: str) -> dict[str, str | None]:
    """Normalize a drug surface form using exact dictionary match; never force unsafe fuzzy matches."""
    cleaned = re.sub(r"\s+", " ", surface.strip().lower())
    hit = LOCAL_DRUG_NORMALIZATION.get(cleaned)
    if hit:
        return {
            "surface_form": surface,
            "canonical_name": hit["canonical"],
            "drug_class": hit["class"],
            "mapping_status": "RESOLVED",
            "mapping_source": hit["source"],
        }
    return {
        "surface_form": surface,
        "canonical_name": None,
        "drug_class": None,
        "mapping_status": "UNRESOLVED",
        "mapping_source": "local_curated_rx_map_v1",
    }
