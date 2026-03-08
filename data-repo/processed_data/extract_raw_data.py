#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR.parent / "raw_data"


TEAM_ALIASES = {
    "athleticopr": "atleticopr",
    "botafogorj": "botafogo",
    "sportrecife": "sport",
    "ecvitoria": "vitoria",
    "vascodagama": "vasco",
    "cearasc": "ceara",
}

CARD_COLOR_ALIASES = {
    "amarelo": "yellow",
    "vermelho": "red",
    "yellow": "yellow",
    "red": "red",
}

STAT_NAME_MAP = {
    "chutes": "shots",
    "chutesagol": "shots_on_target",
    "possedebola": "possession_pct",
    "passes": "passes",
    "precisaodepasse": "pass_accuracy_pct",
    "faltas": "fouls",
    "cartoesamarelos": "yellow_cards",
    "cartoesvermelhos": "red_cards",
    "impedimentos": "offsides",
    "escanteios": "corners",
}

METRIC_KEYS = [
    "shots",
    "shots_on_target",
    "possession_pct",
    "passes",
    "pass_accuracy_pct",
    "fouls",
    "yellow_cards",
    "red_cards",
    "offsides",
    "corners",
]

CLEANUP_OUTPUT_FILES = [
    "matches_csv_clean.csv",
    "match_team_stats_csv_clean.csv",
    "goal_events_csv_clean.csv",
    "card_events_csv_clean.csv",
    "json_matches_clean.csv",
    "json_match_stats_clean.csv",
    "json_goal_events_clean.csv",
    "json_card_events_clean.csv",
    "raw_file_inventory.csv",
    "source_documents.csv",
    "processing_summary.json",
]


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").strip()
    if text.lower() == "nan":
        return ""
    return text


def normalize_token(value: object) -> str:
    text = clean_text(value).lower()
    text = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "", text)


def normalize_team(value: object) -> str:
    token = normalize_token(value)
    return TEAM_ALIASES.get(token, token)


def normalize_person(value: object) -> str:
    return normalize_token(value)


def normalize_card_color(value: object) -> str:
    token = normalize_token(value)
    return CARD_COLOR_ALIASES.get(token, token)


def parse_int(value: object) -> int | None:
    text = clean_text(value).replace(",", ".")
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_percentage(value: object) -> float | None:
    text = clean_text(value).replace("%", "").replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_round_number(value: object) -> int | None:
    match = re.search(r"\d+", clean_text(value))
    return int(match.group(0)) if match else None


def parse_date(value: object, year_hint: int | None = None) -> str:
    text = clean_text(value)
    if not text:
        return ""
    for date_format in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            pass
    day_month_match = re.fullmatch(r"(\d{1,2})/(\d{1,2})", text)
    if day_month_match and year_hint is not None:
        day = int(day_month_match.group(1))
        month = int(day_month_match.group(2))
        try:
            return datetime(year_hint, month, day).date().isoformat()
        except ValueError:
            return ""
    return ""


def parse_time(value: object) -> str:
    text = clean_text(value)
    if not text:
        return ""
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        hours, minutes = text.split(":")
        return f"{int(hours):02d}:{minutes}"
    return ""


def parse_minute(value: object) -> tuple[int | None, int | None, int | None]:
    text = clean_text(value)
    if not text:
        return None, None, None
    match = re.search(r"(\d+)(?:\+(\d+))?", text.replace("'", ""))
    if not match:
        return None, None, None
    base_minute = int(match.group(1))
    extra_minute = int(match.group(2)) if match.group(2) else 0
    return base_minute, extra_minute or None, base_minute + extra_minute


def extract_goal_tags(minute_raw: object) -> tuple[int, int]:
    text = clean_text(minute_raw).upper()
    return (1 if "(P)" in text else 0, 1 if "(GC)" in text else 0)


def coalesce(*values: object) -> object:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and value == "":
            continue
        return value
    return ""


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, object]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8", newline="") as file_obj:
        writer = csv.DictWriter(file_obj, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def load_json_seasons() -> dict[int, dict[str, list[dict[str, object]]]]:
    seasons_data: dict[int, dict[str, list[dict[str, object]]]] = {}
    for source_path in sorted((RAW_DIR / "data").glob("brasileirao-*.json")):
        season_match = re.search(r"(\d{4})", source_path.name)
        if not season_match:
            continue
        season = int(season_match.group(1))
        with source_path.open("r", encoding="utf-8") as file_obj:
            seasons_data[season] = json.load(file_obj)
    return seasons_data


def build_season_by_csv_match_id(
    csv_match_ids: list[int], json_season_counts: list[tuple[int, int]]
) -> dict[int, int]:
    match_ids_sorted = sorted(csv_match_ids)
    season_by_match_id: dict[int, int] = {}
    cursor = 0
    for season, match_count in json_season_counts:
        if cursor >= len(match_ids_sorted):
            break
        if cursor + match_count > len(match_ids_sorted):
            break
        for match_id in match_ids_sorted[cursor : cursor + match_count]:
            season_by_match_id[match_id] = season
        cursor += match_count
    return season_by_match_id


def build_json_matches(
    seasons_data: dict[int, dict[str, list[dict[str, object]]]]
) -> tuple[list[dict[str, object]], dict[str, dict[str, object]]]:
    rows: list[dict[str, object]] = []
    index: dict[str, dict[str, object]] = {}

    for season in sorted(seasons_data):
        season_data = seasons_data[season]
        for round_label, round_matches in season_data.items():
            round_number = parse_round_number(round_label)
            for match_position, match in enumerate(round_matches, start=1):
                json_match_id = f"{season}-{round_number:02d}-{match_position:02d}" if round_number else f"{season}-00-{match_position:02d}"
                clubs = match.get("clubs") or {}
                goals = match.get("goals") or {}
                coach = match.get("coach") or {}
                formation = match.get("formation") or {}
                row = {
                    "json_match_id": json_match_id,
                    "season": season,
                    "round_label_json": clean_text(round_label),
                    "round_number_json": round_number,
                    "match_position_in_round_json": match_position,
                    "match_date_raw_json": clean_text(match.get("date")),
                    "match_date_iso_json": parse_date(match.get("date"), year_hint=season),
                    "match_time_raw_json": clean_text(match.get("hour")),
                    "match_time_24h_json": parse_time(match.get("hour")),
                    "home_team_json": clean_text(clubs.get("home")),
                    "away_team_json": clean_text(clubs.get("away")),
                    "home_team_norm": normalize_team(clubs.get("home")),
                    "away_team_norm": normalize_team(clubs.get("away")),
                    "home_score_json": parse_int(goals.get("home")),
                    "away_score_json": parse_int(goals.get("away")),
                    "home_coach_json": clean_text(coach.get("home")),
                    "away_coach_json": clean_text(coach.get("away")),
                    "home_formation_json": clean_text(formation.get("home")),
                    "away_formation_json": clean_text(formation.get("away")),
                    "stadium_json": clean_text(match.get("stadium")),
                    "cards_section_present_json": 1 if isinstance(match.get("cards"), dict) else 0,
                    "goals_details_section_present_json": 1 if isinstance(match.get("goalsPlayer"), dict) else 0,
                    "stats_items_count_json": len(match.get("stats") or []),
                    "stats_json": match.get("stats") or [],
                    "goals_player_json": match.get("goalsPlayer"),
                    "cards_json": match.get("cards"),
                    "source_file_json": f"data/brasileirao-{season}.json",
                }
                rows.append(row)
                index[json_match_id] = row

    return rows, index


def build_csv_matches(season_by_match_id: dict[int, int]) -> list[dict[str, object]]:
    source_path = RAW_DIR / "campeonato-brasileiro-full.csv"
    rows: list[dict[str, object]] = []
    with source_path.open("r", encoding="utf-8-sig", newline="") as file_obj:
        reader = csv.DictReader(file_obj)
        for row in reader:
            match_id = parse_int(row.get("ID"))
            if match_id is None:
                continue
            winner_raw = clean_text(row.get("vencedor"))
            rows.append(
                {
                    "match_id_csv": match_id,
                    "season": season_by_match_id.get(match_id),
                    "round_number_csv": parse_round_number(row.get("rodata")),
                    "match_date_raw_csv": clean_text(row.get("data")),
                    "match_date_iso_csv": parse_date(row.get("data")),
                    "match_time_raw_csv": clean_text(row.get("hora")),
                    "match_time_24h_csv": parse_time(row.get("hora")),
                    "home_team_csv": clean_text(row.get("mandante")),
                    "away_team_csv": clean_text(row.get("visitante")),
                    "home_team_norm": normalize_team(row.get("mandante")),
                    "away_team_norm": normalize_team(row.get("visitante")),
                    "home_formation_csv": clean_text(row.get("formacao_mandante")),
                    "away_formation_csv": clean_text(row.get("formacao_visitante")),
                    "home_coach_csv": clean_text(row.get("tecnico_mandante")),
                    "away_coach_csv": clean_text(row.get("tecnico_visitante")),
                    "winner_team_csv": "" if winner_raw == "-" else winner_raw,
                    "is_draw_csv": 1 if winner_raw == "-" else 0,
                    "stadium_csv": clean_text(row.get("arena")),
                    "home_score_csv": parse_int(row.get("mandante_Placar")),
                    "away_score_csv": parse_int(row.get("visitante_Placar")),
                    "home_state_csv": clean_text(row.get("mandante_Estado")),
                    "away_state_csv": clean_text(row.get("visitante_Estado")),
                    "source_file_csv": source_path.name,
                }
            )
    return rows


def associate_matches(
    csv_matches: list[dict[str, object]], json_matches: list[dict[str, object]]
) -> tuple[dict[int, str], dict[str, int], dict[int, str]]:
    json_by_round_key: dict[tuple[object, object, str, str], list[str]] = defaultdict(list)
    json_by_pair_key: dict[tuple[object, str, str], list[str]] = defaultdict(list)
    json_by_date_key: dict[tuple[object, str, str, str], list[str]] = defaultdict(list)
    for json_match in json_matches:
        json_id = str(json_match["json_match_id"])
        season = json_match["season"]
        round_number = json_match["round_number_json"]
        home_norm = str(json_match["home_team_norm"])
        away_norm = str(json_match["away_team_norm"])
        date_iso = str(json_match["match_date_iso_json"])
        json_by_round_key[(season, round_number, home_norm, away_norm)].append(json_id)
        json_by_pair_key[(season, home_norm, away_norm)].append(json_id)
        json_by_date_key[(season, date_iso, home_norm, away_norm)].append(json_id)

    csv_to_json: dict[int, str] = {}
    json_to_csv: dict[str, int] = {}
    method_by_csv: dict[int, str] = {}
    for csv_match in sorted(csv_matches, key=lambda row: int(row["match_id_csv"])):
        match_id = int(csv_match["match_id_csv"])
        season = csv_match["season"]
        round_number = csv_match["round_number_csv"]
        home_norm = str(csv_match["home_team_norm"])
        away_norm = str(csv_match["away_team_norm"])
        date_iso = str(csv_match["match_date_iso_csv"])

        candidates = json_by_round_key.get((season, round_number, home_norm, away_norm), [])
        method = "season_round_teams"
        if len(candidates) != 1:
            candidates = json_by_pair_key.get((season, home_norm, away_norm), [])
            method = "season_teams"
        if len(candidates) != 1:
            candidates = json_by_date_key.get((season, date_iso, home_norm, away_norm), [])
            method = "season_date_teams"
        if len(candidates) == 1 and candidates[0] not in json_to_csv:
            json_id = candidates[0]
            csv_to_json[match_id] = json_id
            json_to_csv[json_id] = match_id
            method_by_csv[match_id] = method

    return csv_to_json, json_to_csv, method_by_csv


def build_unified_matches(
    csv_matches: list[dict[str, object]],
    json_matches_by_id: dict[str, dict[str, object]],
    csv_to_json: dict[int, str],
    json_to_csv: dict[str, int],
    association_method: dict[int, str],
) -> tuple[list[dict[str, object]], dict[int, str], dict[str, str], list[dict[str, object]]]:
    unified_rows: list[dict[str, object]] = []
    csv_to_unified: dict[int, str] = {}
    json_to_unified: dict[str, str] = {}
    association_rows: list[dict[str, object]] = []

    for csv_match in sorted(csv_matches, key=lambda row: int(row["match_id_csv"])):
        csv_id = int(csv_match["match_id_csv"])
        unified_match_id = f"M{csv_id}"
        json_id = csv_to_json.get(csv_id, "")
        json_match = json_matches_by_id.get(json_id) if json_id else None

        csv_to_unified[csv_id] = unified_match_id
        if json_id:
            json_to_unified[json_id] = unified_match_id

        home_score = coalesce(csv_match["home_score_csv"], json_match["home_score_json"] if json_match else None)
        away_score = coalesce(csv_match["away_score_csv"], json_match["away_score_json"] if json_match else None)
        is_draw = coalesce(
            csv_match["is_draw_csv"],
            1 if (home_score != "" and away_score != "" and home_score == away_score) else "",
        )

        winner_from_scores = ""
        if home_score != "" and away_score != "" and home_score != away_score:
            winner_from_scores = (
                coalesce(csv_match["home_team_csv"], json_match["home_team_json"] if json_match else "")
                if int(home_score) > int(away_score)
                else coalesce(csv_match["away_team_csv"], json_match["away_team_json"] if json_match else "")
            )

        row = {
            "unified_match_id": unified_match_id,
            "source_presence": "csv+json" if json_match else "csv",
            "csv_match_id": csv_id,
            "json_match_id": json_id,
            "association_method": association_method.get(csv_id, ""),
            "season": coalesce(csv_match["season"], json_match["season"] if json_match else None),
            "round_number": coalesce(csv_match["round_number_csv"], json_match["round_number_json"] if json_match else None),
            "round_number_csv": csv_match["round_number_csv"],
            "round_number_json": json_match["round_number_json"] if json_match else "",
            "round_label_json": json_match["round_label_json"] if json_match else "",
            "match_position_in_round_json": json_match["match_position_in_round_json"] if json_match else "",
            "match_date_raw_csv": csv_match["match_date_raw_csv"],
            "match_date_raw_json": json_match["match_date_raw_json"] if json_match else "",
            "match_date_iso_csv": csv_match["match_date_iso_csv"],
            "match_date_iso_json": json_match["match_date_iso_json"] if json_match else "",
            "match_date_iso": coalesce(csv_match["match_date_iso_csv"], json_match["match_date_iso_json"] if json_match else ""),
            "match_time_raw_csv": csv_match["match_time_raw_csv"],
            "match_time_raw_json": json_match["match_time_raw_json"] if json_match else "",
            "match_time_24h_csv": csv_match["match_time_24h_csv"],
            "match_time_24h_json": json_match["match_time_24h_json"] if json_match else "",
            "match_time_24h": coalesce(csv_match["match_time_24h_csv"], json_match["match_time_24h_json"] if json_match else ""),
            "home_team_csv": csv_match["home_team_csv"],
            "home_team_json": json_match["home_team_json"] if json_match else "",
            "home_team": coalesce(csv_match["home_team_csv"], json_match["home_team_json"] if json_match else ""),
            "away_team_csv": csv_match["away_team_csv"],
            "away_team_json": json_match["away_team_json"] if json_match else "",
            "away_team": coalesce(csv_match["away_team_csv"], json_match["away_team_json"] if json_match else ""),
            "home_formation_csv": csv_match["home_formation_csv"],
            "home_formation_json": json_match["home_formation_json"] if json_match else "",
            "home_formation": coalesce(csv_match["home_formation_csv"], json_match["home_formation_json"] if json_match else ""),
            "away_formation_csv": csv_match["away_formation_csv"],
            "away_formation_json": json_match["away_formation_json"] if json_match else "",
            "away_formation": coalesce(csv_match["away_formation_csv"], json_match["away_formation_json"] if json_match else ""),
            "home_coach_csv": csv_match["home_coach_csv"],
            "home_coach_json": json_match["home_coach_json"] if json_match else "",
            "home_coach": coalesce(csv_match["home_coach_csv"], json_match["home_coach_json"] if json_match else ""),
            "away_coach_csv": csv_match["away_coach_csv"],
            "away_coach_json": json_match["away_coach_json"] if json_match else "",
            "away_coach": coalesce(csv_match["away_coach_csv"], json_match["away_coach_json"] if json_match else ""),
            "stadium_csv": csv_match["stadium_csv"],
            "stadium_json": json_match["stadium_json"] if json_match else "",
            "stadium": coalesce(csv_match["stadium_csv"], json_match["stadium_json"] if json_match else ""),
            "home_score_csv": csv_match["home_score_csv"],
            "home_score_json": json_match["home_score_json"] if json_match else "",
            "home_score": home_score,
            "away_score_csv": csv_match["away_score_csv"],
            "away_score_json": json_match["away_score_json"] if json_match else "",
            "away_score": away_score,
            "winner_team_csv": csv_match["winner_team_csv"],
            "winner_team": coalesce(csv_match["winner_team_csv"], winner_from_scores),
            "is_draw_csv": csv_match["is_draw_csv"],
            "is_draw": is_draw,
            "home_state_csv": csv_match["home_state_csv"],
            "away_state_csv": csv_match["away_state_csv"],
            "cards_section_present_json": json_match["cards_section_present_json"] if json_match else "",
            "goals_details_section_present_json": json_match["goals_details_section_present_json"] if json_match else "",
            "stats_items_count_json": json_match["stats_items_count_json"] if json_match else "",
            "source_file_csv": csv_match["source_file_csv"],
            "source_file_json": json_match["source_file_json"] if json_match else "",
        }
        unified_rows.append(row)
        association_rows.append(
            {
                "csv_match_id": csv_id,
                "json_match_id": json_id,
                "association_method": association_method.get(csv_id, ""),
                "associated": 1 if json_id else 0,
            }
        )

    for json_id in sorted(json_matches_by_id):
        if json_id in json_to_csv:
            continue
        json_match = json_matches_by_id[json_id]
        unified_match_id = f"J{json_id}"
        json_to_unified[json_id] = unified_match_id
        home_score = json_match["home_score_json"]
        away_score = json_match["away_score_json"]
        is_draw = 1 if (home_score != "" and away_score != "" and home_score == away_score) else ""
        winner_from_scores = ""
        if home_score != "" and away_score != "" and home_score != away_score:
            winner_from_scores = (
                json_match["home_team_json"]
                if int(home_score) > int(away_score)
                else json_match["away_team_json"]
            )
        unified_rows.append(
            {
                "unified_match_id": unified_match_id,
                "source_presence": "json",
                "csv_match_id": "",
                "json_match_id": json_id,
                "association_method": "",
                "season": json_match["season"],
                "round_number": json_match["round_number_json"],
                "round_number_csv": "",
                "round_number_json": json_match["round_number_json"],
                "round_label_json": json_match["round_label_json"],
                "match_position_in_round_json": json_match["match_position_in_round_json"],
                "match_date_raw_csv": "",
                "match_date_raw_json": json_match["match_date_raw_json"],
                "match_date_iso_csv": "",
                "match_date_iso_json": json_match["match_date_iso_json"],
                "match_date_iso": json_match["match_date_iso_json"],
                "match_time_raw_csv": "",
                "match_time_raw_json": json_match["match_time_raw_json"],
                "match_time_24h_csv": "",
                "match_time_24h_json": json_match["match_time_24h_json"],
                "match_time_24h": json_match["match_time_24h_json"],
                "home_team_csv": "",
                "home_team_json": json_match["home_team_json"],
                "home_team": json_match["home_team_json"],
                "away_team_csv": "",
                "away_team_json": json_match["away_team_json"],
                "away_team": json_match["away_team_json"],
                "home_formation_csv": "",
                "home_formation_json": json_match["home_formation_json"],
                "home_formation": json_match["home_formation_json"],
                "away_formation_csv": "",
                "away_formation_json": json_match["away_formation_json"],
                "away_formation": json_match["away_formation_json"],
                "home_coach_csv": "",
                "home_coach_json": json_match["home_coach_json"],
                "home_coach": json_match["home_coach_json"],
                "away_coach_csv": "",
                "away_coach_json": json_match["away_coach_json"],
                "away_coach": json_match["away_coach_json"],
                "stadium_csv": "",
                "stadium_json": json_match["stadium_json"],
                "stadium": json_match["stadium_json"],
                "home_score_csv": "",
                "home_score_json": home_score,
                "home_score": home_score,
                "away_score_csv": "",
                "away_score_json": away_score,
                "away_score": away_score,
                "winner_team_csv": "",
                "winner_team": winner_from_scores,
                "is_draw_csv": "",
                "is_draw": is_draw,
                "home_state_csv": "",
                "away_state_csv": "",
                "cards_section_present_json": json_match["cards_section_present_json"],
                "goals_details_section_present_json": json_match["goals_details_section_present_json"],
                "stats_items_count_json": json_match["stats_items_count_json"],
                "source_file_csv": "",
                "source_file_json": json_match["source_file_json"],
            }
        )

    unified_rows.sort(key=lambda row: (str(row["unified_match_id"]).startswith("J"), row["unified_match_id"]))
    return unified_rows, csv_to_unified, json_to_unified, association_rows


def build_csv_team_stats() -> list[dict[str, object]]:
    source_path = RAW_DIR / "campeonato-brasileiro-estatisticas-full.csv"
    rows: list[dict[str, object]] = []
    with source_path.open("r", encoding="utf-8-sig", newline="") as file_obj:
        reader = csv.DictReader(file_obj)
        for row in reader:
            match_id = parse_int(row.get("partida_id"))
            if match_id is None:
                continue
            rows.append(
                {
                    "match_id_csv": match_id,
                    "round_number_csv": parse_round_number(row.get("rodata")),
                    "team_csv": clean_text(row.get("clube")),
                    "team_norm": normalize_team(row.get("clube")),
                    "shots_csv": parse_int(row.get("chutes")),
                    "shots_on_target_csv": parse_int(row.get("chutes_no_alvo")),
                    "possession_pct_csv": parse_percentage(row.get("posse_de_bola")),
                    "passes_csv": parse_int(row.get("passes")),
                    "pass_accuracy_pct_csv": parse_percentage(row.get("precisao_passes")),
                    "fouls_csv": parse_int(row.get("faltas")),
                    "yellow_cards_csv": parse_int(row.get("cartao_amarelo")),
                    "red_cards_csv": parse_int(row.get("cartao_vermelho")),
                    "offsides_csv": parse_int(row.get("impedimentos")),
                    "corners_csv": parse_int(row.get("escanteios")),
                    "source_file_csv": source_path.name,
                }
            )
    return rows


def build_json_team_stats(
    json_matches_by_id: dict[str, dict[str, object]]
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for json_id, json_match in json_matches_by_id.items():
        stats_items = json_match["stats_json"] or []
        side_values = {
            "home": {metric: None for metric in METRIC_KEYS},
            "away": {metric: None for metric in METRIC_KEYS},
        }
        for stat_item in stats_items:
            stat_key = STAT_NAME_MAP.get(normalize_token(stat_item.get("stat")))
            if not stat_key:
                continue
            side_values["home"][stat_key] = parse_percentage(stat_item.get("home"))
            side_values["away"][stat_key] = parse_percentage(stat_item.get("away"))
        for side in ("home", "away"):
            team_name = json_match[f"{side}_team_json"]
            rows.append(
                {
                    "json_match_id": json_id,
                    "season": json_match["season"],
                    "round_number_json": json_match["round_number_json"],
                    "team_json": team_name,
                    "team_norm": normalize_team(team_name),
                    "side_json": side,
                    "shots_json": side_values[side]["shots"],
                    "shots_on_target_json": side_values[side]["shots_on_target"],
                    "possession_pct_json": side_values[side]["possession_pct"],
                    "passes_json": side_values[side]["passes"],
                    "pass_accuracy_pct_json": side_values[side]["pass_accuracy_pct"],
                    "fouls_json": side_values[side]["fouls"],
                    "yellow_cards_json": side_values[side]["yellow_cards"],
                    "red_cards_json": side_values[side]["red_cards"],
                    "offsides_json": side_values[side]["offsides"],
                    "corners_json": side_values[side]["corners"],
                    "stats_items_count_json": json_match["stats_items_count_json"],
                    "source_file_json": json_match["source_file_json"],
                }
            )
    return rows


def build_unified_team_stats(
    csv_stats: list[dict[str, object]],
    json_stats: list[dict[str, object]],
    csv_to_json: dict[int, str],
    csv_to_unified: dict[int, str],
    json_to_unified: dict[str, str],
    match_meta_by_unified: dict[str, dict[str, object]],
) -> list[dict[str, object]]:
    csv_index: dict[tuple[str, str], dict[str, object]] = {}
    json_index: dict[tuple[str, str], dict[str, object]] = {}

    for row in csv_stats:
        unified_match_id = csv_to_unified.get(int(row["match_id_csv"]))
        if not unified_match_id:
            continue
        csv_index[(unified_match_id, str(row["team_norm"]))] = row

    for row in json_stats:
        unified_match_id = json_to_unified.get(str(row["json_match_id"]))
        if not unified_match_id:
            continue
        json_index[(unified_match_id, str(row["team_norm"]))] = row

    unified_rows: list[dict[str, object]] = []
    for key in sorted(set(csv_index) | set(json_index)):
        csv_row = csv_index.get(key)
        json_row = json_index.get(key)
        unified_match_id, _ = key
        match_meta = match_meta_by_unified.get(unified_match_id, {})
        source_presence = "csv+json" if csv_row and json_row else "csv" if csv_row else "json"
        output_row = {
            "unified_match_id": unified_match_id,
            "source_presence": source_presence,
            "csv_match_id": match_meta.get("csv_match_id", ""),
            "json_match_id": match_meta.get("json_match_id", ""),
            "season": match_meta.get("season", ""),
            "round_number": match_meta.get("round_number", ""),
            "team": coalesce(csv_row["team_csv"] if csv_row else "", json_row["team_json"] if json_row else ""),
            "team_csv": csv_row["team_csv"] if csv_row else "",
            "team_json": json_row["team_json"] if json_row else "",
            "side_json": json_row["side_json"] if json_row else "",
            "stats_items_count_json": json_row["stats_items_count_json"] if json_row else "",
            "source_file_csv": csv_row["source_file_csv"] if csv_row else "",
            "source_file_json": json_row["source_file_json"] if json_row else "",
        }
        for metric in METRIC_KEYS:
            csv_field = f"{metric}_csv"
            json_field = f"{metric}_json"
            output_row[csv_field] = csv_row[csv_field] if csv_row else ""
            output_row[json_field] = json_row[json_field] if json_row else ""
            output_row[metric] = coalesce(output_row[csv_field], output_row[json_field])
        unified_rows.append(output_row)

    return unified_rows


def build_csv_goal_events() -> list[dict[str, object]]:
    source_path = RAW_DIR / "campeonato-brasileiro-gols.csv"
    rows: list[dict[str, object]] = []
    with source_path.open("r", encoding="utf-8-sig", newline="") as file_obj:
        reader = csv.DictReader(file_obj)
        for row in reader:
            match_id = parse_int(row.get("partida_id"))
            if match_id is None:
                continue
            minute_base, minute_extra, minute_total = parse_minute(row.get("minuto"))
            rows.append(
                {
                    "match_id_csv": match_id,
                    "round_number_csv": parse_round_number(row.get("rodata")),
                    "team_csv": clean_text(row.get("clube")),
                    "team_norm": normalize_team(row.get("clube")),
                    "player_csv": clean_text(row.get("atleta")),
                    "player_norm": normalize_person(row.get("atleta")),
                    "minute_raw_csv": clean_text(row.get("minuto")),
                    "minute_base_csv": minute_base,
                    "minute_extra_csv": minute_extra,
                    "minute_total_csv": minute_total,
                    "goal_type_csv": clean_text(row.get("tipo_de_gol")),
                    "source_file_csv": source_path.name,
                }
            )
    return rows


def build_json_goal_events(json_matches_by_id: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for json_id, json_match in json_matches_by_id.items():
        goals_player_data = json_match.get("goals_player_json")
        if not isinstance(goals_player_data, dict):
            continue
        for side in ("home", "away"):
            team_name = json_match[f"{side}_team_json"]
            for goal_item in goals_player_data.get(side, []) or []:
                player_name = clean_text(goal_item.get("player"))
                for minute_raw in goal_item.get("gols", []) or []:
                    minute_base, minute_extra, minute_total = parse_minute(minute_raw)
                    is_penalty, is_own_goal = extract_goal_tags(minute_raw)
                    rows.append(
                        {
                            "json_match_id": json_id,
                            "season": json_match["season"],
                            "round_number_json": json_match["round_number_json"],
                            "side_json": side,
                            "team_json": team_name,
                            "team_norm": normalize_team(team_name),
                            "player_json": player_name,
                            "player_norm": normalize_person(player_name),
                            "minute_raw_json": clean_text(minute_raw),
                            "minute_base_json": minute_base,
                            "minute_extra_json": minute_extra,
                            "minute_total_json": minute_total,
                            "is_penalty_json": is_penalty,
                            "is_own_goal_json": is_own_goal,
                            "source_file_json": json_match["source_file_json"],
                        }
                    )
    return rows


def build_unified_goal_events(
    csv_goals: list[dict[str, object]],
    json_goals: list[dict[str, object]],
    csv_to_unified: dict[int, str],
    json_to_unified: dict[str, str],
    match_meta_by_unified: dict[str, dict[str, object]],
) -> list[dict[str, object]]:
    grouped_csv: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    grouped_json: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)

    for row in csv_goals:
        unified_match_id = csv_to_unified.get(int(row["match_id_csv"]))
        if not unified_match_id:
            continue
        minute_total = row["minute_total_csv"] if row["minute_total_csv"] is not None else -1
        event_key = (
            unified_match_id,
            row["team_norm"],
            row["player_norm"],
            minute_total,
        )
        grouped_csv[event_key].append(row)

    for row in json_goals:
        unified_match_id = json_to_unified.get(str(row["json_match_id"]))
        if not unified_match_id:
            continue
        minute_total = row["minute_total_json"] if row["minute_total_json"] is not None else -1
        event_key = (
            unified_match_id,
            row["team_norm"],
            row["player_norm"],
            minute_total,
        )
        grouped_json[event_key].append(row)

    unified_rows: list[dict[str, object]] = []
    event_id = 1
    for event_key in sorted(set(grouped_csv) | set(grouped_json)):
        csv_list = grouped_csv.get(event_key, [])
        json_list = grouped_json.get(event_key, [])
        limit = max(len(csv_list), len(json_list))
        for index in range(limit):
            csv_row = csv_list[index] if index < len(csv_list) else None
            json_row = json_list[index] if index < len(json_list) else None
            unified_match_id = str(event_key[0])
            match_meta = match_meta_by_unified.get(unified_match_id, {})
            source_presence = "csv+json" if csv_row and json_row else "csv" if csv_row else "json"
            minute_base = coalesce(
                csv_row["minute_base_csv"] if csv_row else "",
                json_row["minute_base_json"] if json_row else "",
            )
            minute_extra = coalesce(
                csv_row["minute_extra_csv"] if csv_row else "",
                json_row["minute_extra_json"] if json_row else "",
            )
            minute_total = coalesce(
                csv_row["minute_total_csv"] if csv_row else "",
                json_row["minute_total_json"] if json_row else "",
            )
            unified_rows.append(
                {
                    "unified_goal_event_id": event_id,
                    "unified_match_id": unified_match_id,
                    "source_presence": source_presence,
                    "csv_match_id": match_meta.get("csv_match_id", ""),
                    "json_match_id": match_meta.get("json_match_id", ""),
                    "season": match_meta.get("season", ""),
                    "round_number": match_meta.get("round_number", ""),
                    "team": coalesce(csv_row["team_csv"] if csv_row else "", json_row["team_json"] if json_row else ""),
                    "team_csv": csv_row["team_csv"] if csv_row else "",
                    "team_json": json_row["team_json"] if json_row else "",
                    "side_json": json_row["side_json"] if json_row else "",
                    "player": coalesce(csv_row["player_csv"] if csv_row else "", json_row["player_json"] if json_row else ""),
                    "player_csv": csv_row["player_csv"] if csv_row else "",
                    "player_json": json_row["player_json"] if json_row else "",
                    "minute_raw_csv": csv_row["minute_raw_csv"] if csv_row else "",
                    "minute_raw_json": json_row["minute_raw_json"] if json_row else "",
                    "minute_base_csv": csv_row["minute_base_csv"] if csv_row else "",
                    "minute_base_json": json_row["minute_base_json"] if json_row else "",
                    "minute_base": minute_base,
                    "minute_extra_csv": csv_row["minute_extra_csv"] if csv_row else "",
                    "minute_extra_json": json_row["minute_extra_json"] if json_row else "",
                    "minute_extra": minute_extra,
                    "minute_total_csv": csv_row["minute_total_csv"] if csv_row else "",
                    "minute_total_json": json_row["minute_total_json"] if json_row else "",
                    "minute_total": minute_total,
                    "goal_type_csv": csv_row["goal_type_csv"] if csv_row else "",
                    "is_penalty_json": json_row["is_penalty_json"] if json_row else "",
                    "is_own_goal_json": json_row["is_own_goal_json"] if json_row else "",
                    "source_file_csv": csv_row["source_file_csv"] if csv_row else "",
                    "source_file_json": json_row["source_file_json"] if json_row else "",
                }
            )
            event_id += 1

    return unified_rows


def build_csv_card_events() -> list[dict[str, object]]:
    source_path = RAW_DIR / "campeonato-brasileiro-cartoes.csv"
    rows: list[dict[str, object]] = []
    with source_path.open("r", encoding="utf-8-sig", newline="") as file_obj:
        reader = csv.DictReader(file_obj)
        for row in reader:
            match_id = parse_int(row.get("partida_id"))
            if match_id is None:
                continue
            minute_base, minute_extra, minute_total = parse_minute(row.get("minuto"))
            card_color = normalize_card_color(row.get("cartao"))
            rows.append(
                {
                    "match_id_csv": match_id,
                    "round_number_csv": parse_round_number(row.get("rodata")),
                    "team_csv": clean_text(row.get("clube")),
                    "team_norm": normalize_team(row.get("clube")),
                    "card_color_csv": card_color,
                    "player_csv": clean_text(row.get("atleta")),
                    "player_norm": normalize_person(row.get("atleta")),
                    "shirt_number_csv": parse_int(row.get("num_camisa")),
                    "position_csv": clean_text(row.get("posicao")),
                    "minute_raw_csv": clean_text(row.get("minuto")),
                    "minute_base_csv": minute_base,
                    "minute_extra_csv": minute_extra,
                    "minute_total_csv": minute_total,
                    "source_file_csv": source_path.name,
                }
            )
    return rows


def build_json_card_events(json_matches_by_id: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for json_id, json_match in json_matches_by_id.items():
        cards_data = json_match.get("cards_json")
        if not isinstance(cards_data, dict):
            continue
        for side in ("home", "away"):
            team_name = json_match[f"{side}_team_json"]
            side_cards = cards_data.get(side) or {}
            for card_color in ("yellow", "red"):
                for card_item in side_cards.get(card_color, []) or []:
                    minute_base, minute_extra, minute_total = parse_minute(card_item.get("time"))
                    player_name = clean_text(card_item.get("player"))
                    rows.append(
                        {
                            "json_match_id": json_id,
                            "season": json_match["season"],
                            "round_number_json": json_match["round_number_json"],
                            "team_json": team_name,
                            "team_norm": normalize_team(team_name),
                            "side_json": side,
                            "card_color_json": normalize_card_color(card_color),
                            "player_json": player_name,
                            "player_norm": normalize_person(player_name),
                            "shirt_number_json": parse_int(card_item.get("number")),
                            "position_json": clean_text(card_item.get("position")),
                            "minute_raw_json": clean_text(card_item.get("time")),
                            "minute_base_json": minute_base,
                            "minute_extra_json": minute_extra,
                            "minute_total_json": minute_total,
                            "source_file_json": json_match["source_file_json"],
                        }
                    )
    return rows


def build_unified_card_events(
    csv_cards: list[dict[str, object]],
    json_cards: list[dict[str, object]],
    csv_to_unified: dict[int, str],
    json_to_unified: dict[str, str],
    match_meta_by_unified: dict[str, dict[str, object]],
) -> list[dict[str, object]]:
    grouped_csv: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    grouped_json: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)

    for row in csv_cards:
        unified_match_id = csv_to_unified.get(int(row["match_id_csv"]))
        if not unified_match_id:
            continue
        minute_total = row["minute_total_csv"] if row["minute_total_csv"] is not None else -1
        event_key = (
            unified_match_id,
            row["team_norm"],
            row["player_norm"],
            row["card_color_csv"],
            minute_total,
        )
        grouped_csv[event_key].append(row)

    for row in json_cards:
        unified_match_id = json_to_unified.get(str(row["json_match_id"]))
        if not unified_match_id:
            continue
        minute_total = row["minute_total_json"] if row["minute_total_json"] is not None else -1
        event_key = (
            unified_match_id,
            row["team_norm"],
            row["player_norm"],
            row["card_color_json"],
            minute_total,
        )
        grouped_json[event_key].append(row)

    unified_rows: list[dict[str, object]] = []
    event_id = 1
    for event_key in sorted(set(grouped_csv) | set(grouped_json)):
        csv_list = grouped_csv.get(event_key, [])
        json_list = grouped_json.get(event_key, [])
        limit = max(len(csv_list), len(json_list))
        for index in range(limit):
            csv_row = csv_list[index] if index < len(csv_list) else None
            json_row = json_list[index] if index < len(json_list) else None
            unified_match_id = str(event_key[0])
            match_meta = match_meta_by_unified.get(unified_match_id, {})
            source_presence = "csv+json" if csv_row and json_row else "csv" if csv_row else "json"
            minute_base = coalesce(
                csv_row["minute_base_csv"] if csv_row else "",
                json_row["minute_base_json"] if json_row else "",
            )
            minute_extra = coalesce(
                csv_row["minute_extra_csv"] if csv_row else "",
                json_row["minute_extra_json"] if json_row else "",
            )
            minute_total = coalesce(
                csv_row["minute_total_csv"] if csv_row else "",
                json_row["minute_total_json"] if json_row else "",
            )
            card_color = coalesce(
                csv_row["card_color_csv"] if csv_row else "",
                json_row["card_color_json"] if json_row else "",
            )
            unified_rows.append(
                {
                    "unified_card_event_id": event_id,
                    "unified_match_id": unified_match_id,
                    "source_presence": source_presence,
                    "csv_match_id": match_meta.get("csv_match_id", ""),
                    "json_match_id": match_meta.get("json_match_id", ""),
                    "season": match_meta.get("season", ""),
                    "round_number": match_meta.get("round_number", ""),
                    "team": coalesce(csv_row["team_csv"] if csv_row else "", json_row["team_json"] if json_row else ""),
                    "team_csv": csv_row["team_csv"] if csv_row else "",
                    "team_json": json_row["team_json"] if json_row else "",
                    "side_json": json_row["side_json"] if json_row else "",
                    "card_color": card_color,
                    "card_color_csv": csv_row["card_color_csv"] if csv_row else "",
                    "card_color_json": json_row["card_color_json"] if json_row else "",
                    "player": coalesce(csv_row["player_csv"] if csv_row else "", json_row["player_json"] if json_row else ""),
                    "player_csv": csv_row["player_csv"] if csv_row else "",
                    "player_json": json_row["player_json"] if json_row else "",
                    "shirt_number_csv": csv_row["shirt_number_csv"] if csv_row else "",
                    "shirt_number_json": json_row["shirt_number_json"] if json_row else "",
                    "shirt_number": coalesce(
                        csv_row["shirt_number_csv"] if csv_row else "",
                        json_row["shirt_number_json"] if json_row else "",
                    ),
                    "position_csv": csv_row["position_csv"] if csv_row else "",
                    "position_json": json_row["position_json"] if json_row else "",
                    "position": coalesce(csv_row["position_csv"] if csv_row else "", json_row["position_json"] if json_row else ""),
                    "minute_raw_csv": csv_row["minute_raw_csv"] if csv_row else "",
                    "minute_raw_json": json_row["minute_raw_json"] if json_row else "",
                    "minute_base_csv": csv_row["minute_base_csv"] if csv_row else "",
                    "minute_base_json": json_row["minute_base_json"] if json_row else "",
                    "minute_base": minute_base,
                    "minute_extra_csv": csv_row["minute_extra_csv"] if csv_row else "",
                    "minute_extra_json": json_row["minute_extra_json"] if json_row else "",
                    "minute_extra": minute_extra,
                    "minute_total_csv": csv_row["minute_total_csv"] if csv_row else "",
                    "minute_total_json": json_row["minute_total_json"] if json_row else "",
                    "minute_total": minute_total,
                    "source_file_csv": csv_row["source_file_csv"] if csv_row else "",
                    "source_file_json": json_row["source_file_json"] if json_row else "",
                }
            )
            event_id += 1

    return unified_rows


def main() -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    for filename in CLEANUP_OUTPUT_FILES:
        file_path = BASE_DIR / filename
        if file_path.exists():
            file_path.unlink()

    seasons_data = load_json_seasons()
    json_season_counts = [
        (season, sum(len(matches) for matches in seasons_data[season].values()))
        for season in sorted(seasons_data)
    ]

    csv_matches_preview = build_csv_matches({})
    csv_match_ids = [int(row["match_id_csv"]) for row in csv_matches_preview]
    season_by_match_id = build_season_by_csv_match_id(csv_match_ids, json_season_counts)
    csv_matches = build_csv_matches(season_by_match_id)
    json_matches, json_matches_by_id = build_json_matches(seasons_data)

    csv_to_json, json_to_csv, association_method = associate_matches(csv_matches, json_matches)

    (
        unified_matches,
        csv_to_unified,
        json_to_unified,
        association_rows,
    ) = build_unified_matches(
        csv_matches=csv_matches,
        json_matches_by_id=json_matches_by_id,
        csv_to_json=csv_to_json,
        json_to_csv=json_to_csv,
        association_method=association_method,
    )

    match_meta_by_unified = {
        str(row["unified_match_id"]): {
            "csv_match_id": row["csv_match_id"],
            "json_match_id": row["json_match_id"],
            "season": row["season"],
            "round_number": row["round_number"],
        }
        for row in unified_matches
    }

    csv_team_stats = build_csv_team_stats()
    json_team_stats = build_json_team_stats(json_matches_by_id)
    unified_team_stats = build_unified_team_stats(
        csv_stats=csv_team_stats,
        json_stats=json_team_stats,
        csv_to_json=csv_to_json,
        csv_to_unified=csv_to_unified,
        json_to_unified=json_to_unified,
        match_meta_by_unified=match_meta_by_unified,
    )

    csv_goals = build_csv_goal_events()
    json_goals = build_json_goal_events(json_matches_by_id)
    unified_goals = build_unified_goal_events(
        csv_goals=csv_goals,
        json_goals=json_goals,
        csv_to_unified=csv_to_unified,
        json_to_unified=json_to_unified,
        match_meta_by_unified=match_meta_by_unified,
    )

    csv_cards = build_csv_card_events()
    json_cards = build_json_card_events(json_matches_by_id)
    unified_cards = build_unified_card_events(
        csv_cards=csv_cards,
        json_cards=json_cards,
        csv_to_unified=csv_to_unified,
        json_to_unified=json_to_unified,
        match_meta_by_unified=match_meta_by_unified,
    )

    write_csv(
            BASE_DIR / "matches_unified.csv",
            [
                "unified_match_id",
                "source_presence",
                "csv_match_id",
                "json_match_id",
                "association_method",
                "season",
                "round_number",
                "round_number_csv",
                "round_number_json",
                "round_label_json",
                "match_position_in_round_json",
                "match_date_raw_csv",
                "match_date_raw_json",
                "match_date_iso_csv",
                "match_date_iso_json",
                "match_date_iso",
                "match_time_raw_csv",
                "match_time_raw_json",
                "match_time_24h_csv",
                "match_time_24h_json",
                "match_time_24h",
                "home_team_csv",
                "home_team_json",
                "home_team",
                "away_team_csv",
                "away_team_json",
                "away_team",
                "home_formation_csv",
                "home_formation_json",
                "home_formation",
                "away_formation_csv",
                "away_formation_json",
                "away_formation",
                "home_coach_csv",
                "home_coach_json",
                "home_coach",
                "away_coach_csv",
                "away_coach_json",
                "away_coach",
                "stadium_csv",
                "stadium_json",
                "stadium",
                "home_score_csv",
                "home_score_json",
                "home_score",
                "away_score_csv",
                "away_score_json",
                "away_score",
                "winner_team_csv",
                "winner_team",
                "is_draw_csv",
                "is_draw",
                "home_state_csv",
                "away_state_csv",
                "cards_section_present_json",
                "goals_details_section_present_json",
                "stats_items_count_json",
                "source_file_csv",
                "source_file_json",
            ],
            unified_matches,
        )
    write_csv(
            BASE_DIR / "match_associations.csv",
            ["csv_match_id", "json_match_id", "association_method", "associated"],
            association_rows,
        )
    write_csv(
            BASE_DIR / "match_team_stats_unified.csv",
            [
                "unified_match_id",
                "source_presence",
                "csv_match_id",
                "json_match_id",
                "season",
                "round_number",
                "team",
                "team_csv",
                "team_json",
                "side_json",
                "stats_items_count_json",
                "shots_csv",
                "shots_json",
                "shots",
                "shots_on_target_csv",
                "shots_on_target_json",
                "shots_on_target",
                "possession_pct_csv",
                "possession_pct_json",
                "possession_pct",
                "passes_csv",
                "passes_json",
                "passes",
                "pass_accuracy_pct_csv",
                "pass_accuracy_pct_json",
                "pass_accuracy_pct",
                "fouls_csv",
                "fouls_json",
                "fouls",
                "yellow_cards_csv",
                "yellow_cards_json",
                "yellow_cards",
                "red_cards_csv",
                "red_cards_json",
                "red_cards",
                "offsides_csv",
                "offsides_json",
                "offsides",
                "corners_csv",
                "corners_json",
                "corners",
                "source_file_csv",
                "source_file_json",
            ],
            unified_team_stats,
        )
    write_csv(
            BASE_DIR / "goal_events_unified.csv",
            [
                "unified_goal_event_id",
                "unified_match_id",
                "source_presence",
                "csv_match_id",
                "json_match_id",
                "season",
                "round_number",
                "team",
                "team_csv",
                "team_json",
                "side_json",
                "player",
                "player_csv",
                "player_json",
                "minute_raw_csv",
                "minute_raw_json",
                "minute_base_csv",
                "minute_base_json",
                "minute_base",
                "minute_extra_csv",
                "minute_extra_json",
                "minute_extra",
                "minute_total_csv",
                "minute_total_json",
                "minute_total",
                "goal_type_csv",
                "is_penalty_json",
                "is_own_goal_json",
                "source_file_csv",
                "source_file_json",
            ],
            unified_goals,
        )
    write_csv(
            BASE_DIR / "card_events_unified.csv",
            [
                "unified_card_event_id",
                "unified_match_id",
                "source_presence",
                "csv_match_id",
                "json_match_id",
                "season",
                "round_number",
                "team",
                "team_csv",
                "team_json",
                "side_json",
                "card_color",
                "card_color_csv",
                "card_color_json",
                "player",
                "player_csv",
                "player_json",
                "shirt_number_csv",
                "shirt_number_json",
                "shirt_number",
                "position_csv",
                "position_json",
                "position",
                "minute_raw_csv",
                "minute_raw_json",
                "minute_base_csv",
                "minute_base_json",
                "minute_base",
                "minute_extra_csv",
                "minute_extra_json",
                "minute_extra",
                "minute_total_csv",
                "minute_total_json",
                "minute_total",
                "source_file_csv",
                "source_file_json",
            ],
            unified_cards,
        )


if __name__ == "__main__":
    main()
