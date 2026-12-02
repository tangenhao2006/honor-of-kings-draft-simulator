"""Data loading module: reads hero JSON and CSV data, builds the HeroGraph.

This module handles all file I/O and graph construction. It merges data from
three sources:
    - herolist.json: hero ID, names, and role types
    - hero_info.csv: position, ban rate, counter/pair relationships (English names)
    - name_mapping.csv: maps English names in hero_info.csv to id_names in herolist.json
"""
from __future__ import annotations
import csv
import json
import os
from graph import HeroGraph, HeroNode

HERO_LIST_PATH = os.path.join(os.path.dirname(__file__), 'data', 'herolist.json')
HERO_INFO_PATH = os.path.join(os.path.dirname(__file__), 'data', 'hero_data.csv')
NAME_MAPPING_PATH = os.path.join(os.path.dirname(__file__), 'data', 'name_mapping.csv')
HERO_POSITIONS_PATH = os.path.join(os.path.dirname(__file__), 'data', 'hero_positions.csv')


def load_hero_graph() -> HeroGraph:
    """Load hero data from JSON and CSV files and build the hero graph."""
    graph = HeroGraph()

    # Step 1: Load hero list from JSON
    hero_json_data = _load_json(HERO_LIST_PATH)

    # Build a lookup from id_name -> JSON entry for role and cname info
    json_lookup: dict[str, dict] = {}
    for entry in hero_json_data:
        json_lookup[entry['id_name']] = entry

    # Step 2: Load name mapping (English name -> id_name)
    name_to_id = _load_name_mapping(NAME_MAPPING_PATH)

    # Step 3: Load hero info CSV
    csv_rows = _load_csv(HERO_INFO_PATH) if os.path.exists(HERO_INFO_PATH) else []

    # Step 4: Create nodes by merging CSV + JSON data
    for row in csv_rows:
        english_name = row['name'].strip()
        id_name = name_to_id.get(english_name, '')
        if not id_name or id_name not in json_lookup:
            continue

        json_entry = json_lookup[id_name]
        roles = [json_entry['hero_type']]
        if 'hero_type2' in json_entry:
            roles.append(json_entry['hero_type2'])

        pos_str = (row.get('position') or '').strip()
        positions_set = {p.strip().lower() for p in pos_str.split('/') if p.strip()}

        node = HeroNode(
            ename=json_entry['ename'],
            id_name=id_name,
            cname=json_entry['cname'],
            roles=roles,
            positions=positions_set,
            ban_rate=_parse_float(row.get('banrate') or '0'),
            eng_name=english_name
        )
        graph.add_node(node)

    # Add heroes that are in JSON but not in CSV (with default values)
    for id_name, json_entry in json_lookup.items():
        if graph.get_node(id_name) is None:
            roles = [json_entry['hero_type']]
            if 'hero_type2' in json_entry:
                roles.append(json_entry['hero_type2'])
            node = HeroNode(
                ename=json_entry['ename'],
                id_name=id_name,
                cname=json_entry['cname'],
                roles=roles,
                eng_name=id_name
            )
            graph.add_node(node)

    # ==========================================
    # Load and inject multi-position data for flex heroes
    # ==========================================
    pos_path = HERO_POSITIONS_PATH
    if not os.path.exists(pos_path):
        fallback_path = os.path.join(os.path.dirname(__file__), 'hero_positions.csv')
        if os.path.exists(fallback_path):
            pos_path = fallback_path

    if os.path.exists(pos_path):
        positions_data = _load_csv(pos_path)
        matched_count = 0
        for row in positions_data:
            csv_name = row.get('id_name', row.get('name', '')).strip()
            position_str = row.get('position', '').strip()

            if not csv_name:
                continue

            # Robust Lookup Strategy
            node = graph.get_node(csv_name)
            if not node:
                mapped_id = name_to_id.get(csv_name)
                if mapped_id:
                    node = graph.get_node(mapped_id)
            if not node:
                for n in graph.get_all_nodes().values():
                    if n.id_name.lower() == csv_name.lower() or n.cname == csv_name:
                        node = n
                        break

            if node:
                # Resolve multi-label text collapsing issue
                node.positions = {p.strip().lower() for p in position_str.split('/') if p.strip()}
                matched_count += 1
            else:
                print(f"Warning: Could not match hero '{csv_name}' in positions file.")

        print(f"Success: Loaded multi-position data for {matched_count} heroes.")
    else:
        print(f"Warning: Could not find multi-position file at {pos_path}")

    # Step 5: Add counter and pair edges from CSV
    for row in csv_rows:
        english_name = row['name'].strip()
        hero_id = name_to_id.get(english_name, '')
        if not hero_id or graph.get_node(hero_id) is None:
            continue

        for i in range(1, 4):
            target_eng = (row.get(f'ct hero{i}') or '').strip()
            target_id = name_to_id.get(target_eng, '')
            index = _parse_float(row.get(f'ct index{i}') or '0')
            if target_id and graph.get_node(target_id) is not None and index > 0:
                graph.add_counter_edge(hero_id, target_id, index)

        for i in range(1, 4):
            source_eng = (row.get(f'ctb hero{i}') or '').strip()
            source_id = name_to_id.get(source_eng, '')
            index = _parse_float(row.get(f'ctb index{i}') or '0')
            if source_id and graph.get_node(source_id) is not None and index > 0:
                graph.add_counter_edge(source_id, hero_id, index)

        for i in range(1, 4):
            partner_eng = (row.get(f'pair hero{i}') or '').strip()
            partner_id = name_to_id.get(partner_eng, '')
            pair_wr = _parse_float(row.get(f'pair wr{i}') or '0')
            pair_index = _parse_float(row.get(f'pair index{i}') or '0')
            if (partner_id and partner_id != hero_id
                    and graph.get_node(partner_id) is not None and pair_index > 0):
                graph.add_pair_edge(hero_id, partner_id, pair_index, pair_wr)

    return graph


def _load_json(path: str) -> list[dict]:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def _load_csv(path: str) -> list[dict[str, str]]:
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        return list(reader)

def _load_name_mapping(path: str) -> dict[str, str]:
    mapping = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if 'name' in row and 'id_name' in row:
                mapping[row['name'].strip()] = row['id_name'].strip()
    return mapping

def _parse_float(value: str) -> float:
    try:
        return float(value.strip().rstrip('%'))
    except (ValueError, AttributeError):
        return 0.0

if __name__ == '__main__':
    import python_ta
    python_ta.check_all(config={
        'max-line-length': 100,
        'extra-imports': ['csv', 'json', 'os', 'graph', 'sys', 'logging'],
        'allowed-io': ['_load_json', '_load_csv', '_load_name_mapping'],
    })