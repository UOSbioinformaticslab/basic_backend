"""
example_script.py

Self-contained demonstration of seeding and querying the cancer_term_mappings
table for the /datasets/extra-terms endpoint.

Run with: /usr/bin/python3 example_script.py
"""

import os
import sys
import json
import sqlite3

# Path to SQLite DB file
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cruk_datahub.db")

# -------------------------------------------------------------------------
# 1. Seeding Dictionary Format
# -------------------------------------------------------------------------
# Seeding format expected by seeders/extra_term_seeder.py & helpers/change_extra_terms.py:
#
# {
#   "Topography_Label": {
#     "Histology_Label": [
#       {
#         "id": "Filter_Tag_ID",
#         "label": "Display Tag Label",
#         "category": "tcgaTerms | snomedTerms | crukTerms",
#         "primaryGroup": "cancer-type",
#         "description": "Optional description"
#       }
#     ]
#   }
# }
# -------------------------------------------------------------------------

EXAMPLE_SEED_DATA = {
    "Breast": {
        "Adenocarcinoma": [
            {
                "id": "0_0_2_100",
                "label": "Invasive Breast Carcinoma (TCGA-BRCA)",
                "category": "tcgaTerms",
                "primaryGroup": "cancer-type",
                "description": "TCGA classification for invasive breast carcinoma"
            },
            {
                "id": "0_0_2_101",
                "label": "Breast Adenocarcinoma (SNOMED-1234)",
                "category": "snomedTerms",
                "primaryGroup": "cancer-type",
                "description": "SNOMED CT mapping for adenocarcinoma of breast"
            }
        ],
        "Ductal Carcinoma": [
            {
                "id": "0_0_2_102",
                "label": "Infiltrating Ductal Carcinoma",
                "category": "tcgaTerms",
                "primaryGroup": "cancer-type",
                "description": "Infiltrating ductal carcinoma of breast"
            }
        ]
    },
    "Lung": {
        "Squamous Cell Carcinoma": [
            {
                "id": "0_0_2_200",
                "label": "Lung Squamous Cell Carcinoma (TCGA-LUSC)",
                "category": "tcgaTerms",
                "primaryGroup": "cancer-type",
                "description": "TCGA classification for lung squamous cell carcinoma"
            }
        ]
    }
}


def init_db(conn):
    """Ensure the cancer_term_mappings table exists."""
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cancer_term_mappings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topography TEXT,
            histology TEXT,
            associated_terms JSON
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS ix_cancer_term_mappings_topography ON cancer_term_mappings(topography)")
    cursor.execute("CREATE INDEX IF NOT EXISTS ix_cancer_term_mappings_histology ON cancer_term_mappings(histology)")
    conn.commit()


def seed_database(conn):
    """Clear existing mappings and seed sample records."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cancer_term_mappings")

    count = 0
    for topo_label, histo_dict in EXAMPLE_SEED_DATA.items():
        for histo_label, terms_list in histo_dict.items():
            cursor.execute(
                "INSERT INTO cancer_term_mappings (topography, histology, associated_terms) VALUES (?, ?, ?)",
                (topo_label, histo_label, json.dumps(terms_list))
            )
            count += 1
            print(f"  Staged: Topography='{topo_label}', Histology='{histo_label}' ({len(terms_list)} tag(s))")

    conn.commit()
    print(f"--> Successfully seeded {count} mapping records.\n")


def query_extra_terms_endpoint_logic(conn, requested_topographies, requested_histologies):
    """
    Executes the exact SQL query and nested dictionary formatting
    performed by backend POST /datasets/extra-terms.
    """
    cursor = conn.cursor()

    placeholders_topo = ",".join("?" for _ in requested_topographies)
    placeholders_histo = ",".join("?" for _ in requested_histologies)

    sql = f"""
        SELECT topography, histology, associated_terms 
        FROM cancer_term_mappings 
        WHERE topography IN ({placeholders_topo})
          AND histology IN ({placeholders_histo})
    """

    params = requested_topographies + requested_histologies
    cursor.execute(sql, params)
    rows = cursor.fetchall()

    nested_map = {}
    for topo, histo, terms_json in rows:
        terms = json.loads(terms_json) if isinstance(terms_json, str) else terms_json
        if topo not in nested_map:
            nested_map[topo] = {}
        nested_map[topo][histo] = terms

    return nested_map


def main():
    print("=" * 70)
    print("DEMO: /datasets/extra-terms Seeding & SQL Query Execution")
    print("=" * 70)
    print(f"Target Database: {DB_PATH}\n")

    conn = sqlite3.connect(DB_PATH)
    try:
        # Step 1: Initialize DB
        init_db(conn)

        # Step 2: Seed DB
        print("[1/3] Seeding database with CancerTermMapping entries...")
        seed_database(conn)

        # Step 3: Run backend SQL lookup for a request payload
        requested_topographies = ["Breast", "Lung"]
        requested_histologies = ["Adenocarcinoma", "Squamous Cell Carcinoma"]

        print(f"[2/3] Simulating Frontend Request to POST /datasets/extra-terms")
        print(f"Request Payload:")
        print(json.dumps({
            "topographies": requested_topographies,
            "histologies": requested_histologies
        }, indent=2))
        print()

        print("[3/3] SQL Output Returned by Backend Endpoint to Frontend:")
        result = query_extra_terms_endpoint_logic(conn, requested_topographies, requested_histologies)
        print(json.dumps(result, indent=2))
        print("\n" + "=" * 70)
        print("Demo completed successfully!")
        print("=" * 70)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
