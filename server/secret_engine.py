#!/usr/bin/env python3
"""Private server-side decoder engine.

Keep this file only on your server. Do not ship it inside the customer EXE.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

# ----- Secret calculator/search logic: server only -----
VISIBLE_BONUS = 0.04
ATTACKER_WING_INC = 0.43
DEFENDER_WING_ABS = 0.47
DD_PER_ITEM = 0.04
DEFAULT_PVP_MULTIPLIER = 0.90
GREEN_MULTIPLIER = 1.20
SKILL_K_BLUE = 230
SKILL_K_GREEN = 230
PENDANT_PCT = 2
BK_DUAL_PERCENT = 55
WING_DEF = 72
SET_DEF_BONUS = 1.10

WEAPON_TABLE = {
    "Lightning Sword +11/+16": {"raw_min": 125, "raw_max": 133, "add": 16, "pct": 0, "min": 141, "max": 149},
    "Double Blade +11/+16": {"raw_min": 114, "raw_max": 122, "add": 16, "pct": 0, "min": 130, "max": 138},
    "Custom weapon": {"raw_min": 0, "raw_max": 0, "add": 0, "pct": 0, "min": 0, "max": 0},
    "None": {"raw_min": 0, "raw_max": 0, "add": 0, "pct": 0, "min": 0, "max": 0},
}

SET_DEF_TABLE = {
    "Plate +11/+16": 442,
    "Scale +11/+16": 387,
    "Brass +11/+16": 413,
    "None": 0,
    "Custom set": 0,
}

ITEM_OPTION_CHOICES = ["None", "+2% inc dmg", "+lvl/20 flat", "+2% inc dmg + lvl/20 flat"]
PENDANT_OPTION_CHOICES = ["None", "+2% inc dmg", "+lvl/20 flat", "+2% inc dmg + lvl/20 flat"]


def option_pct(option_name: str) -> int:
    return 2 if "+2%" in str(option_name) else 0


def option_flat(option_name: str, level: int) -> int:
    return int(level) // 20 if "lvl/20" in str(option_name) else 0


def floori_scalar(x: float) -> int:
    return int(math.floor(x))


def _is_equipped_weapon(w: dict) -> bool:
    return int(w.get("raw_max", 0)) > 0 or int(w.get("max", 0)) > 0


def _hand_value_scalar(base: int, w: dict, branch: str, pendant_pct: int = PENDANT_PCT) -> int:
    raw = int(w[f"raw_{branch}"])
    add = int(w.get("add", 0))
    weapon_flat = int(w.get("flat", 0))
    weapon_pct = int(w.get("pct", 0))
    value = base + raw + add + weapon_flat
    value = value * (100 + weapon_pct) // 100
    value = value * (100 + pendant_pct) // 100
    return int(value)


def shown_values_scalar(str_stat: int, w1: dict, w2: dict, pendant_pct: int = PENDANT_PCT, pendant_flat: int = 0):
    base_max = int(str_stat // 4)
    base_min = int(str_stat // 7)
    weapons = [w for w in (w1, w2) if _is_equipped_weapon(w)]

    if not weapons:
        shown_min = base_min * (100 + pendant_pct) // 100 + int(pendant_flat)
        shown_max = base_max * (100 + pendant_pct) // 100 + int(pendant_flat)
        return {"base_max": base_max, "base_min": base_min, "hand1_min": 0, "hand2_min": 0, "hand1_max": 0, "hand2_max": 0, "shown_max": int(shown_max), "shown_min": int(shown_min)}

    hand_mins = [_hand_value_scalar(base_min, w, "min", pendant_pct) for w in weapons]
    hand_maxs = [_hand_value_scalar(base_max, w, "max", pendant_pct) for w in weapons]

    if len(weapons) == 1:
        shown_min = hand_mins[0]
        shown_max = hand_maxs[0]
    else:
        shown_min = sum(h * BK_DUAL_PERCENT // 100 for h in hand_mins)
        shown_max = sum(h * BK_DUAL_PERCENT // 100 for h in hand_maxs)

    shown_min = int(shown_min) + int(pendant_flat)
    shown_max = int(shown_max) + int(pendant_flat)

    return {"base_max": base_max, "base_min": base_min, "hand1_min": int(hand_mins[0]) if hand_mins else 0, "hand2_min": int(hand_mins[1]) if len(hand_mins) > 1 else 0, "hand1_max": int(hand_maxs[0]) if hand_maxs else 0, "hand2_max": int(hand_maxs[1]) if len(hand_maxs) > 1 else 0, "shown_max": int(shown_max), "shown_min": int(shown_min)}


def _hand_array(base_arr: np.ndarray, w: dict, branch: str, pendant_pct: int = PENDANT_PCT):
    raw = int(w[f"raw_{branch}"])
    add = int(w.get("add", 0))
    weapon_flat = int(w.get("flat", 0))
    weapon_pct = int(w.get("pct", 0))
    value = base_arr.astype(np.int64) + raw + add + weapon_flat
    value = (value * (100 + weapon_pct)) // 100
    value = (value * (100 + pendant_pct)) // 100
    return value.astype(np.int64)


def shown_arrays(str_arr: np.ndarray, w1: dict, w2: dict, pendant_pct: int = PENDANT_PCT, pendant_flat: int = 0):
    str_arr = str_arr.astype(np.int64)
    base_max = str_arr // 4
    base_min = str_arr // 7
    weapons = [w for w in (w1, w2) if _is_equipped_weapon(w)]

    if not weapons:
        shown_min = (base_min * (100 + pendant_pct)) // 100 + int(pendant_flat)
        shown_max = (base_max * (100 + pendant_pct)) // 100 + int(pendant_flat)
        return shown_min.astype(np.int64), shown_max.astype(np.int64)

    hand_mins = [_hand_array(base_min, w, "min", pendant_pct) for w in weapons]
    hand_maxs = [_hand_array(base_max, w, "max", pendant_pct) for w in weapons]

    if len(weapons) == 1:
        shown_min = hand_mins[0]
        shown_max = hand_maxs[0]
    else:
        shown_min = sum((h * BK_DUAL_PERCENT) // 100 for h in hand_mins)
        shown_max = sum((h * BK_DUAL_PERCENT) // 100 for h in hand_maxs)

    shown_min = shown_min + int(pendant_flat)
    shown_max = shown_max + int(pendant_flat)
    return shown_min.astype(np.int64), shown_max.astype(np.int64)


def defense_scalar(agi: int, set_def: int, wing_flag: int) -> int:
    agi_part = floori_scalar(agi / 3.0)
    pre_def = floori_scalar(agi_part + set_def + (WING_DEF if wing_flag else 0))
    return floori_scalar(pre_def * SET_DEF_BONUS)


def defense_arrays(agi_arr: np.ndarray, set_def: int, wing_flag: int):
    agi_part = np.floor(agi_arr / 3.0)
    pre_def = np.floor(agi_part + set_def + (WING_DEF if wing_flag else 0))
    return np.floor(pre_def * SET_DEF_BONUS).astype(np.int64)


def blue_damage_with_skill(att_shown_max, skill_bucket_value, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier: float):
    half_def = np.floor(def_def / 2.0)
    skill = np.floor(skill_bucket_value)
    base = ((att_shown_max - half_def) * skill / 100.0)
    pvp = base * float(pvp_multiplier)
    wdmg = pvp * (1.0 + ATTACKER_WING_INC * att_wing_flag)
    wabs = wdmg * (1.0 - DEFENDER_WING_ABS * def_wing_flag)
    dd = np.rint(wabs * (1.0 - DD_PER_ITEM * dd_count))
    return np.floor(dd).astype(np.int64)


def green_damage_with_skill(att_shown_max, skill_bucket_value, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier: float):
    half_def = np.floor(def_def / 2.0)
    green_shown = np.floor(att_shown_max * GREEN_MULTIPLIER)
    skill = np.floor(skill_bucket_value)
    base = ((green_shown - half_def) * skill / 100.0)
    pvp = base * float(pvp_multiplier)
    wdmg = pvp * (1.0 + ATTACKER_WING_INC * att_wing_flag)
    wabs = wdmg * (1.0 - DEFENDER_WING_ABS * def_wing_flag)
    dd = np.rint(wabs * (1.0 - DD_PER_ITEM * dd_count))
    return np.floor(dd).astype(np.int64)


def blue_damage_arrays(att_shown_max, att_ene, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier: float):
    skill = SKILL_K_BLUE + np.floor(att_ene / 10.0)
    return blue_damage_with_skill(att_shown_max, skill, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier)


def green_damage_arrays(att_shown_max, att_ene, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier: float):
    skill = SKILL_K_GREEN + np.floor(att_ene / 10.0)
    return green_damage_with_skill(att_shown_max, skill, att_wing_flag, def_def, def_wing_flag, dd_count, pvp_multiplier)


def _roundness_distance(value: int, step: int = 10) -> int:
    value = int(value)
    rem = value % step
    return min(rem, step - rem)


def _candidate_nice_score(str_stat: int, agi: int, ene: int, vit: int = 0) -> tuple:
    return (_roundness_distance(str_stat, 10), _roundness_distance(agi, 10), 0 if int(ene) % 10 == 0 else 1, _roundness_distance(vit, 10), -int(str_stat), -int(agi))


@dataclass
class AgiCandidate:
    score: float
    agi: int
    defense: int
    pred_blue: int
    pred_green: int
    err_blue: int
    err_green: int


@dataclass
class StrBucketCandidate:
    score: float
    str_stat: int
    bucket: int
    shown_max: int
    pred_blue: int
    pred_green: int
    err_blue: int
    err_green: int


@dataclass
class MergedCandidate:
    score: float
    str_stat: int
    agi: int
    bucket: int
    ene_low: int
    ene_high: int
    shown_max: int
    defense: int
    y2o_blue: int
    y2o_green: int
    o2y_blue: int
    o2y_green: int
    e1: int
    e2: int
    e3: int
    e4: int


@dataclass
class FinalCandidate:
    score: float
    str_stat: int
    agi: int
    vit_stat: int
    ene_stat: int
    shown_max: int
    defense: int
    y2o_blue: int
    y2o_green: int
    o2y_blue: int
    o2y_green: int
    e1: int
    e2: int
    e3: int
    e4: int


def _to_int(value: Any, name: str, min_value: int | None = None) -> int:
    try:
        result = int(str(value).strip())
    except Exception as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if min_value is not None and result < min_value:
        raise ValueError(f"{name} must be >= {min_value}.")
    return result


def _to_float(value: Any, name: str, min_value: float | None = None) -> float:
    try:
        result = float(str(value).strip())
    except Exception as exc:
        raise ValueError(f"{name} must be a number.") from exc
    if min_value is not None and result < min_value:
        raise ValueError(f"{name} must be >= {min_value}.")
    return result


def normalize_pvp_multiplier(value: float) -> float:
    value = float(value)
    if value > 10:
        return value / 100.0
    return value


def _build_weapon_from_payload(char_payload: dict, slot: str, level_value: int, label: str) -> dict:
    preset = str(char_payload.get(f"{slot}_preset", "None"))
    if preset == "None":
        return {"name": "None", "raw_min": 0, "raw_max": 0, "add": 0, "pct": 0, "flat": 0, "min": 0, "max": 0, "option": "None"}

    raw_min = _to_int(char_payload.get(f"{slot}_raw_min", 0), f"{label} raw min", 0)
    raw_max = _to_int(char_payload.get(f"{slot}_raw_max", 0), f"{label} raw max", 0)
    add = _to_int(char_payload.get(f"{slot}_add", 0), f"{label} additional damage", 0)
    option = str(char_payload.get(f"{slot}_option", "None") or "None")
    flat = option_flat(option, level_value)
    pct = option_pct(option)
    return {"name": preset, "raw_min": raw_min, "raw_max": raw_max, "add": add, "pct": pct, "flat": flat, "min": raw_min + add + flat, "max": raw_max + add + flat, "option": option}


def parse_decode_payload(payload: dict) -> tuple[dict, dict, dict]:
    """Convert the client JSON into private engine structures.

    The client sends simple field values. The server derives all formula-side setup values here.
    """
    my = payload.get("my", {})
    op = payload.get("opponent", {})
    search = payload.get("search", {})

    my_total = _to_int(my.get("total"), "Your total stats", 1)
    my_str = _to_int(my.get("str"), "Your STR", 1)
    my_agi = _to_int(my.get("agi"), "Your AGI", 1)
    my_ene = _to_int(my.get("ene"), "Your ENE", 0)
    my_level = _to_int(my.get("level"), "Your level", 1)
    my_wings = _to_int(my.get("wings"), "Your wings flag", 0)
    my_dd = _to_int(my.get("dd"), "Your DD items", 0)
    my_set_def = _to_int(my.get("set_def"), "Your set DEF value", 0)
    my_vit = my_total - my_str - my_agi - my_ene
    if my_vit < 0:
        raise ValueError("Your VIT becomes negative from the total-stat constraint.")

    op_total = _to_int(op.get("total"), "Opponent total stats", 1)
    op_level = _to_int(op.get("level"), "Opponent level", 1)
    op_wings = _to_int(op.get("wings"), "Opponent wings flag", 0)
    op_dd = _to_int(op.get("dd"), "Opponent DD items", 0)
    op_set_def = _to_int(op.get("set_def"), "Opponent set DEF value", 0)

    my_w1 = _build_weapon_from_payload(my, "weapon1", my_level, "Your weapon 1")
    my_w2 = _build_weapon_from_payload(my, "weapon2", my_level, "Your weapon 2")
    op_w1 = _build_weapon_from_payload(op, "weapon1", op_level, "Opponent weapon 1")
    op_w2 = _build_weapon_from_payload(op, "weapon2", op_level, "Opponent weapon 2")

    my_pendant_option = str(my.get("pendant_option", "None") or "None")
    op_pendant_option = str(op.get("pendant_option", "None") or "None")
    my_pendant_pct = option_pct(my_pendant_option)
    op_pendant_pct = option_pct(op_pendant_option)
    my_pendant_flat = option_flat(my_pendant_option, my_level)
    op_pendant_flat = option_flat(op_pendant_option, op_level)

    pvp_multiplier_input = _to_float(search.get("pvp_multiplier", 90), "PvP multiplier", 0.0)
    pvp_multiplier = normalize_pvp_multiplier(pvp_multiplier_input)

    my_setup = {
        "total": my_total, "str": my_str, "agi": my_agi, "ene": my_ene, "level": my_level, "vit": my_vit,
        "wings": my_wings, "dd": my_dd, "weapon1": my_w1, "weapon2": my_w2,
        "weapon1_name": my.get("weapon1_preset", ""), "weapon2_name": my.get("weapon2_preset", ""),
        "pendant_option": my_pendant_option, "pendant_pct": my_pendant_pct, "pendant_flat": my_pendant_flat,
        "set_name": my.get("set_name", ""), "set_def": my_set_def,
        "obs_y2o_b": _to_int(payload.get("observed", {}).get("you_to_op_blue"), "Observed you->opp blue", 0),
        "obs_y2o_g": _to_int(payload.get("observed", {}).get("you_to_op_green"), "Observed you->opp green", 0),
        "obs_o2y_b": _to_int(payload.get("observed", {}).get("op_to_you_blue"), "Observed opp->you blue", 0),
        "obs_o2y_g": _to_int(payload.get("observed", {}).get("op_to_you_green"), "Observed opp->you green", 0),
    }
    op_setup = {
        "total": op_total, "level": op_level, "wings": op_wings, "dd": op_dd,
        "weapon1": op_w1, "weapon2": op_w2,
        "weapon1_name": op.get("weapon1_preset", ""), "weapon2_name": op.get("weapon2_preset", ""),
        "pendant_option": op_pendant_option, "pendant_pct": op_pendant_pct, "pendant_flat": op_pendant_flat,
        "set_name": op.get("set_name", ""), "set_def": op_set_def,
    }
    search_cfg = {
        "coarse_step": _to_int(search.get("coarse_step", 5), "Coarse step", 1),
        "top_agi": _to_int(search.get("top_agi", 100), "Top AGI candidates", 1),
        "top_str_bucket": _to_int(search.get("top_str_bucket", 100), "Top STR+bucket candidates", 1),
        "top_merged": _to_int(search.get("top_merged", 20), "Top merged candidates", 1),
        "refine_radius_str": _to_int(search.get("refine_radius_str", 5), "Refine STR radius", 0),
        "refine_radius_agi": _to_int(search.get("refine_radius_agi", 5), "Refine AGI radius", 0),
        "refine_bucket_radius": _to_int(search.get("refine_bucket_radius", 1), "Refine ENE bucket radius", 0),
        "max_results": _to_int(search.get("max_results", 50), "Show top results", 1),
        "pvp_multiplier": pvp_multiplier,
        "pvp_multiplier_input": pvp_multiplier_input,
    }
    return my_setup, op_setup, search_cfg


class DecoderEngine:
    def __init__(self, progress_callback: Callable[[str], None] | None = None):
        self.progress_callback = progress_callback
        self.pvp_multiplier = DEFAULT_PVP_MULTIPLIER

    def progress(self, message: str) -> None:
        if self.progress_callback:
            self.progress_callback(message)

    def _stage1_decode_agi(self, my_setup, op_setup, my_shown_max):
        self.progress("Stage 1/4: exact AGI decoder...")
        agi_arr = np.arange(1, op_setup["total"] + 1, dtype=np.int32)
        op_def = defense_arrays(agi_arr, op_setup["set_def"], op_setup["wings"])

        pred_blue = blue_damage_arrays(np.full_like(op_def, my_shown_max), np.full_like(op_def, my_setup["ene"]), np.full_like(op_def, my_setup["wings"]), op_def, np.full_like(op_def, op_setup["wings"]), np.full_like(op_def, op_setup["dd"]), self.pvp_multiplier)
        pred_green = green_damage_arrays(np.full_like(op_def, my_shown_max), np.full_like(op_def, my_setup["ene"]), np.full_like(op_def, my_setup["wings"]), op_def, np.full_like(op_def, op_setup["wings"]), np.full_like(op_def, op_setup["dd"]), self.pvp_multiplier)

        e1 = pred_blue - my_setup["obs_y2o_b"]
        e2 = pred_green - my_setup["obs_y2o_g"]
        score = np.sqrt((e1.astype(float) ** 2 + e2.astype(float) ** 2) / 2.0)
        return agi_arr, op_def, pred_blue, pred_green, e1, e2, score

    def _stage2_decode_str_bucket(self, my_setup, op_setup, my_def, coarse_step, top_keep):
        self.progress("Stage 2/4: exact STR + ENE-bucket decoder...")
        buckets = np.arange(0, op_setup["total"] // 10 + 1, dtype=np.int32)
        skills = (SKILL_K_BLUE + buckets).astype(np.float64)
        top_list = []
        checked = 0
        chunk_size = 256
        str_values = np.arange(1, op_setup["total"] + 1, dtype=np.int32)
        op_w1 = op_setup["weapon1"]
        op_w2 = op_setup["weapon2"]

        for start in range(0, str_values.size, chunk_size):
            str_chunk = str_values[start:start + chunk_size]
            _, shown_max_chunk = shown_arrays(str_chunk, op_w1, op_w2, op_setup["pendant_pct"], op_setup["pendant_flat"])
            shown_mat = shown_max_chunk.astype(np.float64)[:, None]
            skill_mat = skills[None, :]

            pred_blue = blue_damage_with_skill(shown_mat, skill_mat, op_setup["wings"], my_def, my_setup["wings"], my_setup["dd"], self.pvp_multiplier)
            pred_green = green_damage_with_skill(shown_mat, skill_mat, op_setup["wings"], my_def, my_setup["wings"], my_setup["dd"], self.pvp_multiplier)

            e3 = pred_blue - my_setup["obs_o2y_b"]
            e4 = pred_green - my_setup["obs_o2y_g"]
            score = np.sqrt((e3.astype(float) ** 2 + e4.astype(float) ** 2) / 2.0)
            bucket_max_per_str = np.maximum(0, (op_setup["total"] - str_chunk - 1) // 10)
            valid_mask = buckets[None, :] <= bucket_max_per_str[:, None]
            score = np.where(valid_mask, score, np.inf)

            flat = score.ravel()
            keep = min(top_keep, flat.size)
            if keep > 0:
                idx = np.argpartition(flat, keep - 1)[:keep]
                idx = idx[np.argsort(flat[idx])]
                rows, cols = np.unravel_index(idx, score.shape)
                for r, c in zip(rows, cols):
                    if not np.isfinite(score[r, c]):
                        continue
                    top_list.append(StrBucketCandidate(float(score[r, c]), int(str_chunk[r]), int(buckets[c]), int(shown_max_chunk[r]), int(pred_blue[r, c]), int(pred_green[r, c]), int(e3[r, c]), int(e4[r, c])))
            checked += int(str_chunk.size * buckets.size)
            if start % (chunk_size * 8) == 0:
                self.progress(f"Stage 2/4: checked about {checked:,} STR+bucket combinations...")

        top_list.sort(key=lambda c: (c.score, abs(c.err_blue) + abs(c.err_green), _roundness_distance(c.str_stat, 10), -c.str_stat))
        return top_list[:top_keep], checked

    def _stage3_merge(self, agi_candidates, str_bucket_candidates, op_total, top_merged):
        self.progress("Stage 3/4: merging AGI and STR+ENE-bucket candidates...")
        merged = []
        for a in agi_candidates:
            for sb in str_bucket_candidates:
                max_ene = op_total - sb.str_stat - a.agi
                if max_ene < 0:
                    continue
                ene_exact = sb.bucket * 10
                if ene_exact > max_ene:
                    continue
                e1 = a.err_blue
                e2 = a.err_green
                e3 = sb.err_blue
                e4 = sb.err_green
                total_score = math.sqrt((e1 * e1 + e2 * e2 + e3 * e3 + e4 * e4) / 4.0)
                merged.append(MergedCandidate(total_score, sb.str_stat, a.agi, sb.bucket, ene_exact, ene_exact, sb.shown_max, a.defense, a.pred_blue, a.pred_green, sb.pred_blue, sb.pred_green, e1, e2, e3, e4))
        merged.sort(key=lambda c: (c.score, abs(c.e1) + abs(c.e2) + abs(c.e3) + abs(c.e4), _roundness_distance(c.str_stat, 10), _roundness_distance(c.agi, 10), 0 if c.ene_low % 10 == 0 else 1, -c.str_stat, -c.agi))
        return merged[:top_merged]

    @staticmethod
    def _format_ranges(values):
        values = sorted(set(int(v) for v in values))
        if not values:
            return "-"
        ranges = []
        start = prev = values[0]
        for v in values[1:]:
            if v == prev + 1:
                prev = v
            else:
                ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
                start = prev = v
        ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
        return ",".join(ranges)

    @staticmethod
    def _format_step10_ranges(values):
        values = sorted(set(int(v) for v in values))
        if not values:
            return "-"
        ranges = []
        start = prev = values[0]
        for v in values[1:]:
            if v == prev + 10:
                prev = v
            else:
                ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
                start = prev = v
        ranges.append(f"{start}" if start == prev else f"{start}-{prev}")
        return ",".join(ranges)

    def _plateau_ranges_for_candidate(self, c, my_setup, op_setup, my_shown_max, my_def):
        op_w1 = op_setup["weapon1"]
        op_w2 = op_setup["weapon2"]
        op_set_def = op_setup["set_def"]

        str_values = []
        max_s = op_setup["total"] - c.agi - c.ene_stat
        if max_s >= 1:
            s_arr = np.arange(1, max_s + 1, dtype=np.int32)
            _, shown_max_arr = shown_arrays(s_arr, op_w1, op_w2, op_setup["pendant_pct"], op_setup["pendant_flat"])
            ene_arr = np.full_like(s_arr, c.ene_stat)
            b = blue_damage_arrays(shown_max_arr, ene_arr, np.full_like(s_arr, op_setup["wings"]), np.full_like(s_arr, my_def), np.full_like(s_arr, my_setup["wings"]), np.full_like(s_arr, my_setup["dd"]), self.pvp_multiplier)
            g = green_damage_arrays(shown_max_arr, ene_arr, np.full_like(s_arr, op_setup["wings"]), np.full_like(s_arr, my_def), np.full_like(s_arr, my_setup["wings"]), np.full_like(s_arr, my_setup["dd"]), self.pvp_multiplier)
            mask = (b == my_setup["obs_o2y_b"]) & (g == my_setup["obs_o2y_g"])
            str_values = s_arr[mask].astype(int).tolist()

        agi_values = []
        max_a = op_setup["total"] - c.str_stat - c.ene_stat
        if max_a >= 1:
            a_arr = np.arange(1, max_a + 1, dtype=np.int32)
            def_arr = defense_arrays(a_arr, op_set_def, op_setup["wings"])
            b = blue_damage_arrays(np.full_like(a_arr, my_shown_max), np.full_like(a_arr, my_setup["ene"]), np.full_like(a_arr, my_setup["wings"]), def_arr, np.full_like(a_arr, op_setup["wings"]), np.full_like(a_arr, op_setup["dd"]), self.pvp_multiplier)
            g = green_damage_arrays(np.full_like(a_arr, my_shown_max), np.full_like(a_arr, my_setup["ene"]), np.full_like(a_arr, my_setup["wings"]), def_arr, np.full_like(a_arr, op_setup["wings"]), np.full_like(a_arr, op_setup["dd"]), self.pvp_multiplier)
            mask = (b == my_setup["obs_y2o_b"]) & (g == my_setup["obs_y2o_g"])
            agi_values = a_arr[mask].astype(int).tolist()

        ene_values = []
        max_e = op_setup["total"] - c.str_stat - c.agi
        if max_e >= 0:
            e_arr = np.arange(0, max_e + 1, 10, dtype=np.int32)
            shown_max = shown_values_scalar(c.str_stat, op_w1, op_w2, op_setup["pendant_pct"], op_setup["pendant_flat"])["shown_max"]
            b = blue_damage_arrays(np.full_like(e_arr, shown_max), e_arr, np.full_like(e_arr, op_setup["wings"]), np.full_like(e_arr, my_def), np.full_like(e_arr, my_setup["wings"]), np.full_like(e_arr, my_setup["dd"]), self.pvp_multiplier)
            g = green_damage_arrays(np.full_like(e_arr, shown_max), e_arr, np.full_like(e_arr, op_setup["wings"]), np.full_like(e_arr, my_def), np.full_like(e_arr, my_setup["wings"]), np.full_like(e_arr, my_setup["dd"]), self.pvp_multiplier)
            mask = (b == my_setup["obs_o2y_b"]) & (g == my_setup["obs_o2y_g"])
            ene_values = e_arr[mask].astype(int).tolist()

        exact_combo_count = 0
        for s in str_values:
            for a in agi_values:
                for e in ene_values:
                    if op_setup["total"] - s - a - e >= 0:
                        exact_combo_count += 1

        return {"str_range": self._format_ranges(str_values), "agi_range": self._format_ranges(agi_values), "ene_range": self._format_step10_ranges(ene_values), "exact_plateau_combos": int(exact_combo_count)}

    def _stage4_exact_refine(self, merged_candidates, my_setup, op_setup, my_shown_max, my_def, search_cfg):
        self.progress("Stage 4/4: exact refinement around best merged candidates...")
        final = []
        seen = set()
        checked = 0
        op_w1 = op_setup["weapon1"]
        op_w2 = op_setup["weapon2"]
        op_set_def = op_setup["set_def"]

        for idx_mc, mc in enumerate(merged_candidates, start=1):
            s_min = max(1, mc.str_stat - search_cfg["refine_radius_str"])
            s_max = min(op_setup["total"], mc.str_stat + search_cfg["refine_radius_str"])
            a_min = max(1, mc.agi - search_cfg["refine_radius_agi"])
            a_max = min(op_setup["total"], mc.agi + search_cfg["refine_radius_agi"])
            bucket_min = max(0, mc.bucket - search_cfg["refine_bucket_radius"])
            bucket_max = mc.bucket + search_cfg["refine_bucket_radius"]
            ene_min_global = bucket_min * 10
            ene_max_global = bucket_max * 10 + 9

            for s in range(s_min, s_max + 1):
                shown_max = shown_values_scalar(s, op_w1, op_w2, op_setup["pendant_pct"], op_setup["pendant_flat"])["shown_max"]
                for a in range(a_min, a_max + 1):
                    op_def = defense_scalar(a, op_set_def, op_setup["wings"])
                    max_ene = op_setup["total"] - s - a
                    if max_ene < 0:
                        continue
                    ene_low = max(0, ene_min_global)
                    ene_high = min(max_ene, ene_max_global)
                    if ene_low > ene_high:
                        continue
                    ene_start = ((ene_low + 9) // 10) * 10
                    if ene_start > ene_high:
                        continue
                    ene_arr = np.arange(ene_start, ene_high + 1, 10, dtype=np.int32)
                    checked += int(ene_arr.size)

                    y2o_b = blue_damage_arrays(np.full_like(ene_arr, my_shown_max), np.full_like(ene_arr, my_setup["ene"]), np.full_like(ene_arr, my_setup["wings"]), np.full_like(ene_arr, op_def), np.full_like(ene_arr, op_setup["wings"]), np.full_like(ene_arr, op_setup["dd"]), self.pvp_multiplier)
                    y2o_g = green_damage_arrays(np.full_like(ene_arr, my_shown_max), np.full_like(ene_arr, my_setup["ene"]), np.full_like(ene_arr, my_setup["wings"]), np.full_like(ene_arr, op_def), np.full_like(ene_arr, op_setup["wings"]), np.full_like(ene_arr, op_setup["dd"]), self.pvp_multiplier)
                    o2y_b = blue_damage_arrays(np.full_like(ene_arr, shown_max), ene_arr, np.full_like(ene_arr, op_setup["wings"]), np.full_like(ene_arr, my_def), np.full_like(ene_arr, my_setup["wings"]), np.full_like(ene_arr, my_setup["dd"]), self.pvp_multiplier)
                    o2y_g = green_damage_arrays(np.full_like(ene_arr, shown_max), ene_arr, np.full_like(ene_arr, op_setup["wings"]), np.full_like(ene_arr, my_def), np.full_like(ene_arr, my_setup["wings"]), np.full_like(ene_arr, my_setup["dd"]), self.pvp_multiplier)

                    e1 = y2o_b - my_setup["obs_y2o_b"]
                    e2 = y2o_g - my_setup["obs_y2o_g"]
                    e3 = o2y_b - my_setup["obs_o2y_b"]
                    e4 = o2y_g - my_setup["obs_o2y_g"]
                    score = np.sqrt((e1.astype(float) ** 2 + e2.astype(float) ** 2 + e3.astype(float) ** 2 + e4.astype(float) ** 2) / 4.0)

                    keep = min(search_cfg["max_results"], score.size)
                    order = np.argpartition(score, keep - 1)[:keep]
                    order = order[np.argsort(score[order])]
                    for j in order:
                        vit = op_setup["total"] - s - a - int(ene_arr[j])
                        key = (s, a, vit, int(ene_arr[j]))
                        if key in seen:
                            continue
                        seen.add(key)
                        final.append(FinalCandidate(float(score[j]), s, a, vit, int(ene_arr[j]), shown_max, op_def, int(y2o_b[j]), int(y2o_g[j]), int(o2y_b[j]), int(o2y_g[j]), int(e1[j]), int(e2[j]), int(e3[j]), int(e4[j])))

            self.progress(f"Stage 4/4: refined {idx_mc}/{len(merged_candidates)} merged candidates...")

        final.sort(key=lambda c: (c.score, abs(c.e1) + abs(c.e2) + abs(c.e3) + abs(c.e4), _candidate_nice_score(c.str_stat, c.agi, c.ene_stat, c.vit_stat)))
        return final[:search_cfg["max_results"]], checked

    def decode(self, my_setup: dict, op_setup: dict, search_cfg: dict) -> dict:
        self.pvp_multiplier = float(search_cfg.get("pvp_multiplier", DEFAULT_PVP_MULTIPLIER))
        my_shown = shown_values_scalar(my_setup["str"], my_setup["weapon1"], my_setup["weapon2"], my_setup["pendant_pct"], my_setup["pendant_flat"])
        my_def = defense_scalar(my_setup["agi"], my_setup["set_def"], my_setup["wings"])

        agi_arr, op_def_arr, pred_b_arr, pred_g_arr, e1_arr, e2_arr, score_arr = self._stage1_decode_agi(my_setup, op_setup, my_shown["shown_max"])
        keep_agi = min(search_cfg["top_agi"], score_arr.size)
        agi_err_sum = np.abs(e1_arr.astype(np.int64)) + np.abs(e2_arr.astype(np.int64))
        agi_roundness = np.minimum(agi_arr % 10, 10 - (agi_arr % 10))
        order = np.lexsort((agi_roundness, agi_err_sum, score_arr))[:keep_agi]
        agi_candidates = [AgiCandidate(float(score_arr[i]), int(agi_arr[i]), int(op_def_arr[i]), int(pred_b_arr[i]), int(pred_g_arr[i]), int(e1_arr[i]), int(e2_arr[i])) for i in order]

        str_bucket_candidates, stage2_checked = self._stage2_decode_str_bucket(my_setup, op_setup, my_def, search_cfg["coarse_step"], search_cfg["top_str_bucket"])
        merged_candidates = self._stage3_merge(agi_candidates, str_bucket_candidates, op_setup["total"], search_cfg["top_merged"])
        if not merged_candidates:
            raise ValueError("No merged candidates survived the total-stat constraints.")

        final_candidates, stage4_checked = self._stage4_exact_refine(merged_candidates, my_setup, op_setup, my_shown["shown_max"], my_def, search_cfg)
        results = []
        for rank, c in enumerate(final_candidates, start=1):
            plateau = self._plateau_ranges_for_candidate(c, my_setup, op_setup, my_shown["shown_max"], my_def)
            results.append({
                "rank": rank, "score": round(c.score, 4), "str": c.str_stat, "agi": c.agi, "vit": c.vit_stat, "ene": c.ene_stat,
                "str_range": plateau["str_range"], "agi_range": plateau["agi_range"], "ene_range": plateau["ene_range"], "exact_plateau_combos": plateau["exact_plateau_combos"],
                "shown_max": c.shown_max, "def": c.defense, "you_to_him_blue": c.y2o_blue, "you_to_him_green": c.y2o_green, "him_to_you_blue": c.o2y_blue, "him_to_you_green": c.o2y_green,
                "err_you_to_him_blue": c.e1, "err_you_to_him_green": c.e2, "err_him_to_you_blue": c.e3, "err_him_to_you_green": c.e4,
            })

        return {
            "results": results,
            "my_shown": my_shown,
            "my_def": my_def,
            "search_cfg": search_cfg,
            "counts": {"stage1_agi_checked": int(agi_arr.size), "stage2_str_bucket_checked": int(stage2_checked), "stage3_merged_kept": int(len(merged_candidates)), "stage4_exact_checked": int(stage4_checked)},
            "my_setup_public": {"total": my_setup["total"], "str": my_setup["str"], "agi": my_setup["agi"], "ene": my_setup["ene"], "level": my_setup["level"], "vit": my_setup["vit"], "wings": my_setup["wings"], "dd": my_setup["dd"], "set_name": my_setup.get("set_name"), "set_def": my_setup.get("set_def"), "pendant_option": my_setup.get("pendant_option")},
            "op_setup_public": {"total": op_setup["total"], "level": op_setup["level"], "wings": op_setup["wings"], "dd": op_setup["dd"], "set_name": op_setup.get("set_name"), "set_def": op_setup.get("set_def"), "pendant_option": op_setup.get("pendant_option")},
        }
