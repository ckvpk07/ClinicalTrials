"""Build the architecture diagrams for the Confluence pages as PNG files.

Each diagram is laid out as HTML/CSS with brand logos (Simple Icons, CC0) and
rendered to PNG by headless Microsoft Edge.

Usage (from anywhere):
    python -I build_diagrams.py <icons_dir> <output_dir> [<edge_exe>]

Outputs: architecture-overview.png, dbt-lineage.png, ci-pipeline.png
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

# --------------------------------------------------------------------------
# Logos
# --------------------------------------------------------------------------

BRAND = {
    "snowflake": "#29B5E8",
    "dbt": "#FF694B",
    "apacheairflow": "#017CEE",
    "jenkins": "#D24939",
    "terraform": "#844FBA",
    "streamlit": "#FF4B4B",
    "python": "#3776AB",
    "docker": "#2496ED",
    "amazons3": "#569A31",
    "amazonwebservices": "#232F3E",
    "vault": "#000000",
    "github": "#181717",
    "windows": "#0078D4",
    "pandas": "#150458",
    "postgresql": "#4169E1",
}

TINT = {
    "snowflake": "#E6F7FD",
    "dbt": "#FFF0EC",
    "apacheairflow": "#E6F2FE",
    "jenkins": "#FBECEB",
    "terraform": "#F2ECF9",
    "streamlit": "#FFEDED",
    "python": "#EBF1F7",
    "docker": "#E9F4FE",
    "amazons3": "#EEF5EA",
    "amazonwebservices": "#FFF4E0",
    "vault": "#FFEC6E",
    "github": "#EEEEEE",
    "windows": "#E5F1FB",
    "pandas": "#ECEAF3",
    "postgresql": "#ECF0FC",
    "fivetran": "#E5F0FF",
    "ctgov": "#E8EEF6",
}

ICONS: dict[str, str] = {}


def load_icons(icons_dir: Path) -> None:
    for svg in icons_dir.glob("*.svg"):
        match = re.search(r'<path[^>]*\sd="([^"]+)"', svg.read_text(encoding="utf-8"))
        if match:
            ICONS[svg.stem] = match.group(1)


def logo(name: str, size: int = 30) -> str:
    """Inline SVG for a brand logo, or a hand-drawn stand-in for brands without one."""
    if name == "fivetran":
        return (
            f'<svg viewBox="0 0 24 24" width="{size}" height="{size}">'
            '<rect x="2" y="2" width="20" height="20" rx="5" fill="#0073FF"/>'
            '<path d="M8 6.5h8.5v2.6H11v2.2h4.6v2.5H11v3.7H8z" fill="#fff"/></svg>'
        )
    if name == "ctgov":
        return (
            f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" '
            'stroke="#1F5C99" stroke-width="1.6">'
            '<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4.2" ry="9.5"/>'
            '<path d="M2.8 8.5h18.4M2.8 15.5h18.4M12 2.5v19"/></svg>'
        )
    color = BRAND.get(name, "#333")
    return (
        f'<svg viewBox="0 0 24 24" width="{size}" height="{size}">'
        f'<path fill="{color}" d="{ICONS[name]}"/></svg>'
    )


def tile(name: str, size: int = 52, icon: int = 30) -> str:
    return (
        f'<div class="tile" style="width:{size}px;height:{size}px;background:{TINT.get(name, "#F1F2F4")}">'
        f"{logo(name, icon)}</div>"
    )


def pill(kind: str) -> str:
    label = {
        "prod": "Production",
        "built": "Built · not scheduled",
        "manual": "Manual trigger",
        "validating": "Under validation",
        "prototype": "Prototype",
        "lab": "Lab",
        "active": "Active on PRs",
        "planned": "Planned",
    }[kind]
    return f'<span class="pill {kind}">{label}</span>'


def arrow(label: str = "", width: int = 70) -> str:
    return (
        f'<div class="arrow" style="width:{width}px">'
        f'<svg viewBox="0 0 {width} 24" width="{width}" height="24">'
        f'<line x1="2" y1="12" x2="{width - 12}" y2="12" stroke="#8590A2" stroke-width="2.5"/>'
        f'<path d="M{width - 14} 5 L{width - 2} 12 L{width - 14} 19 z" fill="#8590A2"/></svg>'
        f'<div class="arrow-label">{label}</div></div>'
    )


def down_arrow(label: str) -> str:
    return (
        '<div class="down">'
        '<svg viewBox="0 0 24 30" width="20" height="26">'
        '<line x1="12" y1="1" x2="12" y2="20" stroke="#8590A2" stroke-width="2.5"/>'
        '<path d="M5 18 L12 29 L19 18 z" fill="#8590A2"/></svg>'
        f'<span class="down-label">{logo("dbt", 16)} {label}</span></div>'
    )


# --------------------------------------------------------------------------
# Shared styles
# --------------------------------------------------------------------------

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Segoe UI', system-ui, sans-serif; color: #172B4D;
       background: #FFFFFF; padding: 36px 44px; }
.title { font-size: 30px; font-weight: 700; letter-spacing: -0.3px; }
.subtitle { font-size: 16px; color: #626F86; margin-top: 4px; margin-bottom: 26px; }
.tile { border-radius: 12px; display: flex; align-items: center; justify-content: center; flex: none; }
.card { background: #fff; border: 1px solid #DCDFE4; border-radius: 14px;
        box-shadow: 0 2px 6px rgba(9,30,66,.08); padding: 14px 16px;
        display: flex; gap: 14px; align-items: flex-start; }
.card .name { font-size: 16px; font-weight: 700; line-height: 1.25; }
.card .meta { font-size: 13px; color: #44546F; line-height: 1.45; margin-top: 3px; }
.card code, .layer code, .node code { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12.5px;
        background: #F1F2F4; border-radius: 4px; padding: 0 4px; color: #172B4D; }
.pill { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: .3px;
        text-transform: uppercase; padding: 3px 8px; border-radius: 10px; margin-top: 7px; }
.pill.prod { background: #DCFFF1; color: #216E4E; }
.pill.built, .pill.manual { background: #E9F2FF; color: #0055CC; }
.pill.validating { background: #FFF3EB; color: #A54800; }
.pill.prototype { background: #F3F0FF; color: #5E4DB2; }
.pill.lab, .pill.planned { background: #F1F2F4; color: #44546F; }
.pill.active { background: #DCFFF1; color: #216E4E; }
.col-head { font-size: 12px; font-weight: 800; letter-spacing: 1.4px; color: #626F86;
            text-transform: uppercase; margin-bottom: 12px; }
.arrow { display: flex; flex-direction: column; align-items: center; justify-content: center; flex: none; }
.arrow-label { font-size: 11.5px; color: #626F86; margin-top: 4px; text-align: center; line-height: 1.3; }
.down { display: flex; align-items: center; gap: 10px; padding: 6px 0 6px 26px; }
.down-label { font-size: 12.5px; color: #44546F; display: flex; align-items: center; gap: 6px; font-weight: 600; }
.logos { display: flex; gap: 6px; }
"""


def page(body: str, width: int, extra_css: str = "") -> str:
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        + CSS
        + f"body {{ width: {width}px; }}"
        + extra_css
        + "</style></head><body>"
        + body
        + "</body></html>"
    )


# --------------------------------------------------------------------------
# Diagram 1: architecture overview
# --------------------------------------------------------------------------

OVERVIEW_CSS = """
.flow { display: flex; align-items: stretch; }
.col { display: flex; flex-direction: column; }
.col .stack { display: flex; flex-direction: column; gap: 14px; flex: 1; justify-content: center; }
.source { width: 230px; } .ingest { width: 330px; } .consume { width: 290px; }
.wh { flex: 1; background: linear-gradient(180deg, #F0FAFE 0%, #E3F5FC 100%);
      border: 2px solid #29B5E8; border-radius: 18px; padding: 18px 20px; }
.wh-head { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
.wh-head .t { font-size: 19px; font-weight: 700; }
.wh-head .s { font-size: 13px; color: #44546F; }
.layer { background: #fff; border-radius: 12px; border: 1px solid #C7E8F5; padding: 12px 14px; }
.layer .lh { display: flex; align-items: center; gap: 10px; }
.badge { font-size: 12px; font-weight: 800; letter-spacing: 1px; color: #fff; border-radius: 6px; padding: 3px 9px; }
.b-raw { background: #8F7EE7; } .b-stg { background: #1D7AFC; } .b-mart { background: #22A06B; }
.layer .desc { font-size: 13px; color: #44546F; }
.objs { display: flex; gap: 8px; margin-top: 9px; align-items: center; flex-wrap: wrap; }
.obj { border: 1px solid #DCDFE4; border-radius: 8px; padding: 6px 9px; font-size: 12.5px; background: #FAFBFC; }
.obj b { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12.5px; }
.obj span { display: block; color: #626F86; font-size: 11.5px; }
.obj.dashed { border-style: dashed; background: #fff; }
.chev { color: #8590A2; font-weight: 700; }
.band { margin-top: 26px; border: 1px solid #DCDFE4; border-radius: 16px; padding: 16px 20px; background: #F7F8F9; }
.chips { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.chip { display: flex; gap: 12px; align-items: center; background: #fff; border: 1px solid #DCDFE4;
        border-radius: 12px; padding: 10px 12px; }
.chip .name { font-size: 14.5px; font-weight: 700; }
.chip .meta { font-size: 12.5px; color: #44546F; line-height: 1.35; }
"""


def card(logos: list[str], name: str, meta: str, status: str | None = None) -> str:
    icon_html = tile(logos[0]) if len(logos) == 1 else (
        '<div style="display:flex;flex-direction:column;gap:6px">' + "".join(tile(l, 40, 24) for l in logos) + "</div>"
    )
    return (
        f'<div class="card">{icon_html}<div><div class="name">{name}</div>'
        f'<div class="meta">{meta}</div>{pill(status) if status else ""}</div></div>'
    )


def chip(logo_name: str, name: str, meta: str, status: str | None = None) -> str:
    return (
        f'<div class="chip">{tile(logo_name, 44, 26)}<div><div class="name">{name}</div>'
        f'<div class="meta">{meta}</div>{pill(status) if status else ""}</div></div>'
    )


def overview() -> str:
    source = (
        '<div class="col source"><div class="col-head">Source</div><div class="stack">'
        + card(["ctgov"], "ClinicalTrials.gov API v2",
               "Public REST API<br>Paginated JSON, 1,000 per page<br>Phase 2/3 interventional, "
               "submitted since 2015")
        + "</div></div>"
    )
    ingest = (
        '<div class="col ingest"><div class="col-head">Ingestion</div><div class="stack">'
        + card(["python", "pandas"], "Python batch loader",
               "<code>extract_clinical_trials.py</code><br>Truncate + <code>write_pandas</code><br>"
               "Watermark from fact table", "prod")
        + card(["snowflake", "docker"], "Snowpark Container Services",
               "Same loader + dbt as container jobs<br>Key from Snowflake secret", "built")
        + card(["fivetran"], "Fivetran Connector SDK",
               "Upsert by <code>NCT_ID</code>, state checkpoint<br>Lands in <code>FIVETRAN_RAW</code>",
               "validating")
        + "</div></div>"
    )
    warehouse = (
        '<div class="col" style="flex:1"><div class="col-head">Warehouse · Transformation</div>'
        '<div class="wh"><div class="wh-head">' + tile("snowflake", 48, 30)
        + '<div><div class="t">Snowflake · <code style="font-size:16px">CLINICAL_TRIALS</code></div>'
        '<div class="s">Transformed by dbt · <code>dbt build --select +stg_ctgov_studies+</code></div></div></div>'
        # RAW
        '<div class="layer"><div class="lh"><span class="badge b-raw">RAW</span>'
        '<span class="desc">Landing zone · one JSON document per row</span></div>'
        '<div class="objs"><div class="obj"><b>RAW_CTGOV_STUDIES</b><span>RAW_JSON · LOADED_DATE</span></div>'
        '<div class="obj dashed"><b>FIVETRAN_RAW.CTGOV_STUDIES</b><span>planned source after cut-over</span></div>'
        "</div></div>"
        + down_arrow("parse · type · deduplicate")
        # STAGING
        + '<div class="layer"><div class="lh"><span class="badge b-stg">STAGING</span>'
        '<span class="desc">Typed, flattened, incremental</span></div>'
        '<div class="objs">'
        '<div class="obj"><b>stg_ctgov_studies</b><span>view · latest per NCT_ID</span></div><span class="chev">›</span>'
        '<div class="obj"><b>int_study_interventions</b><span>view · interventions × phases</span></div><span class="chev">›</span>'
        '<div class="obj"><b>fct_study_interventions</b><span>incremental MERGE · Phase 2/3</span></div>'
        "</div></div>"
        + down_arrow("aggregate by sponsor class")
        # MART
        + '<div class="layer"><div class="lh"><span class="badge b-mart">MART</span>'
        '<span class="desc">Business metrics</span></div>'
        '<div class="objs"><div class="obj"><b>sponsor_trial_summary</b>'
        "<span>TOTAL_TRIALS · EARLY_STOPPED_TRIALS · CLOSED_TRIALS · EARLY_STOP_RATE</span></div></div></div>"
        "</div></div>"
    )
    consume = (
        '<div class="col consume"><div class="col-head">Consumption</div><div class="stack">'
        + card(["streamlit"], "Clinical Trials Explorer",
               "Streamlit app<br>Reads <code>MART.SPONSOR_TRIAL_SUMMARY</code>", "prototype")
        + card(["amazons3"], "Amazon S3 export",
               "<code>COPY INTO</code> external stage<br>Parquet / CSV, partitioned <code>dt=</code><br>"
               "Run by an Airflow DAG", "manual")
        + "</div></div>"
    )
    flow = (
        '<div class="flow">' + source + arrow("REST<br>JSON") + ingest + arrow("RAW_JSON")
        + warehouse + arrow("SQL") + consume + "</div>"
    )
    band = (
        '<div class="band"><div class="col-head">Orchestration · CI/CD · Infrastructure · Security</div>'
        '<div class="chips">'
        + chip("windows", "Task Scheduler", "Monthly, first Monday 00:00<br>Runs loader, then dbt build", "prod")
        + chip("apacheairflow", "Apache Airflow 3", "Ingestion, dbt and S3 DAGs<br>Docker · CeleryExecutor", "manual")
        + chip("jenkins", "Jenkins CI", "dbt parse on every branch<br>dbt build in <code>CI_PR_&lt;n&gt;_*</code>", "active")
        + chip("github", "GitHub", "Pull requests · branch protection<br>Status check from Jenkins")
        + chip("terraform", "Terraform", "Fivetran group + Snowflake<br>destination (key-pair auth)", "lab")
        + chip("vault", "HashiCorp Vault", "Policy: read<br><code>secret/clinicaltrials/dev</code>", "lab")
        + chip("amazonwebservices", "AWS Secrets Manager", "Secret <code>dev/snowflake</code><br>Connectivity test", "lab")
        + chip("snowflake", "Key-pair auth", "<code>SVC_CLINICAL_INGEST</code> · <code>SVC_DBT_CI</code><br>"
               "<code>FIVETRAN_USER</code> · no passwords")
        + "</div></div>"
    )
    body = (
        '<div class="title">Clinical Trials Data Platform — Architecture</div>'
        '<div class="subtitle">ClinicalTrials.gov → Snowflake → dbt → sponsor-level early-stop metrics</div>'
        + flow + band
    )
    return page(body, 1820, OVERVIEW_CSS)


# --------------------------------------------------------------------------
# Diagram 2: dbt lineage
# --------------------------------------------------------------------------

LINEAGE_CSS = """
.row { display: flex; align-items: stretch; }
.node { width: 262px; background: #fff; border: 1px solid #DCDFE4; border-radius: 14px;
        box-shadow: 0 2px 6px rgba(9,30,66,.08); overflow: hidden; display: flex; flex-direction: column; }
.node .bar { height: 6px; }
.node .in { padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.node .hd { display: flex; align-items: center; gap: 10px; }
.node .nm { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 14px; font-weight: 700; word-break: break-all; }
.node .sch { font-size: 12px; color: #626F86; font-weight: 600; letter-spacing: .5px; }
.node .ds { font-size: 13px; color: #44546F; line-height: 1.45; }
.mat { align-self: flex-start; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .3px;
       padding: 3px 8px; border-radius: 10px; }
.m-src { background: #E6F7FD; color: #0B6E99; } .m-view { background: #E9F2FF; color: #0055CC; }
.m-inc { background: #FFF0EC; color: #C9372C; } .m-tbl { background: #DCFFF1; color: #216E4E; }
.m-test { background: #F3F0FF; color: #5E4DB2; }
.tests { display: flex; flex-wrap: wrap; gap: 5px; margin-top: auto; padding-top: 6px; }
.t { font-size: 11.5px; background: #F1F2F4; border-radius: 6px; padding: 2px 7px; color: #44546F; }
.t::before { content: '✓ '; color: #22A06B; font-weight: 700; }
.foot { margin-top: 22px; display: flex; gap: 14px; }
.fnote { flex: 1; border: 1px solid #DCDFE4; border-radius: 12px; background: #F7F8F9; padding: 12px 14px;
         font-size: 13px; color: #44546F; line-height: 1.45; }
.fnote b { color: #172B4D; }
"""


def node(color: str, logo_name: str, name: str, schema: str, mat_cls: str, mat: str, desc: str,
         tests: list[str]) -> str:
    return (
        f'<div class="node"><div class="bar" style="background:{color}"></div><div class="in">'
        f'<div class="hd">{tile(logo_name, 40, 24)}<div><div class="sch">{schema}</div></div></div>'
        f'<div class="nm">{name}</div><span class="mat {mat_cls}">{mat}</span>'
        f'<div class="ds">{desc}</div>'
        + ('<div class="tests">' + "".join(f'<span class="t">{t}</span>' for t in tests) + "</div>" if tests else "")
        + "</div></div>"
    )


def lineage() -> str:
    row = (
        '<div class="row">'
        + node("#29B5E8", "snowflake", "RAW_CTGOV_STUDIES", "SOURCE · RAW", "m-src", "source",
               "Raw API documents in <code>RAW_JSON</code>, plus <code>LOADED_DATE</code>.", [])
        + arrow("", 46)
        + node("#FF694B", "dbt", "stg_ctgov_studies", "STAGING", "m-view", "view",
               "<code>PARSE_JSON</code>, typed columns from <code>protocolSection</code>, latest row per "
               "<code>NCT_ID</code>.", ["not_null NCT_ID"])
        + arrow("", 46)
        + node("#FF694B", "dbt", "int_study_interventions", "STAGING", "m-view", "view",
               "Double <code>LATERAL FLATTEN</code>: one row per study × intervention × phase. MD5 surrogate key.",
               ["unique key", "not_null key"])
        + arrow("", 46)
        + node("#FF694B", "dbt", "fct_study_interventions", "STAGING", "m-inc", "incremental · merge",
               "Phase 2/3 only. Window: last update − 1 day. Also the loader's watermark.",
               ["unique key", "not_null key"])
        + arrow("", 46)
        + node("#22A06B", "dbt", "sponsor_trial_summary", "MART", "m-tbl", "table",
               "One row per sponsor class: total, early-stopped and closed trials, early-stop rate.",
               ["test_early_stop_rate"])
        + "</div>"
    )
    foot = (
        '<div class="foot">'
        '<div class="fnote"><b>Run:</b> <code>dbt build --select +stg_ctgov_studies+ --target dev</code>. '
        "Models and tests run in dependency order, and a failing test stops the models after it.</div>"
        '<div class="fnote"><b>Schemas:</b> <code>STAGING</code> and <code>MART</code> on <code>dev</code>. '
        "The <code>ci</code> target writes to <code>CI_PR_&lt;n&gt;_STAGING</code> / <code>_MART</code> "
        "through <code>generate_schema_name</code>.</div>"
        '<div class="fnote"><b>Early-stop rate:</b> TERMINATED + WITHDRAWN + SUSPENDED ÷ closed trials '
        "(those plus COMPLETED). The singular test keeps it between 0 and 1.</div>"
        "</div>"
    )
    body = (
        '<div class="title">dbt Lineage</div>'
        '<div class="subtitle">clinical_trials_dbt · RAW → STAGING → MART, with the tests on each model</div>'
        + row + foot
    )
    return page(body, 1620, LINEAGE_CSS)


# --------------------------------------------------------------------------
# Diagram 3: CI pipeline
# --------------------------------------------------------------------------

CI_CSS = """
.row { display: flex; align-items: stretch; }
.step { width: 270px; background: #fff; border: 1px solid #DCDFE4; border-radius: 14px;
        box-shadow: 0 2px 6px rgba(9,30,66,.08); padding: 16px; display: flex; flex-direction: column; gap: 8px; }
.step .hd { display: flex; align-items: center; gap: 12px; }
.step .no { font-size: 12px; font-weight: 800; color: #626F86; letter-spacing: 1px; }
.step .name { font-size: 16px; font-weight: 700; line-height: 1.25; }
.step .meta { font-size: 13px; color: #44546F; line-height: 1.45; }
.step code { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12.5px; background: #F1F2F4;
             border-radius: 4px; padding: 0 4px; }
.cond { align-self: flex-start; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .3px;
        padding: 3px 8px; border-radius: 10px; margin-top: auto; }
.c-all { background: #DCFFF1; color: #216E4E; } .c-pr { background: #FFF3EB; color: #A54800; }
.c-always { background: #F3F0FF; color: #5E4DB2; } .c-gh { background: #F1F2F4; color: #44546F; }
.return { margin: 14px 0 0 0; position: relative; height: 54px; }
.return > svg { position: absolute; left: 0; top: 0; }
.return .lbl { position: absolute; left: 50%; top: 26px; transform: translateX(-50%); background: #fff;
               padding: 2px 12px; font-size: 13px; color: #44546F; font-weight: 600; display: flex; gap: 8px;
               align-items: center; border: 1px solid #DCDFE4; border-radius: 14px; }
.notes { display: flex; gap: 14px; margin-top: 18px; }
.fnote { flex: 1; border: 1px solid #DCDFE4; border-radius: 12px; background: #F7F8F9; padding: 12px 14px;
         font-size: 13px; color: #44546F; line-height: 1.45; }
.fnote b { color: #172B4D; }
.fnote code { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12.5px; background: #fff;
              border-radius: 4px; padding: 0 4px; }
"""


def step(no: str, logos: list[str], name: str, meta: str, cond_cls: str, cond: str) -> str:
    return (
        '<div class="step"><div class="hd">' + "".join(tile(l, 44, 26) for l in logos)
        + f'<div><div class="no">{no}</div><div class="name">{name}</div></div></div>'
        f'<div class="meta">{meta}</div><span class="cond {cond_cls}">{cond}</span></div>'
    )


def ci() -> str:
    width = 1620
    row = (
        '<div class="row">'
        + step("STEP 1", ["github"], "Pull request",
               "A PR is opened or updated on GitHub. Jenkins picks it up by scanning every 5 min, or by webhook.",
               "c-gh", "Trigger")
        + arrow("", 44)
        + step("STEP 2", ["jenkins"], "Multibranch job",
               "<code>clinical-trials-dbt-pr</code> runs <code>ci/Jenkinsfile.dbt</code> on a Jenkins image "
               "with dbt 1.12 preinstalled.", "c-gh", "30 min timeout")
        + arrow("", 44)
        + step("STEP 3", ["dbt"], "dbt parse",
               "Catches Jinja and YAML errors, broken <code>ref()</code> / <code>source()</code> and bad configs. "
               "Doesn't need Snowflake.", "c-all", "Every branch + PR")
        + arrow("", 44)
        + step("STEP 4", ["dbt", "snowflake"], "dbt build",
               "Builds and tests every model in <code>CI_PR_&lt;n&gt;_STAGING</code> / <code>_MART</code> "
               "as <code>SVC_DBT_CI</code>.", "c-pr", "PRs · DBT_CI_SNOWFLAKE=enabled")
        + arrow("", 44)
        + step("STEP 5", ["snowflake"], "Clean up",
               "<code>drop_ci_schemas</code> runs before the build to clear leftovers, and always after it.",
               "c-always", "Always")
        + "</div>"
    )
    ret = (
        f'<div class="return"><svg viewBox="0 0 {width - 88} 54" width="{width - 88}" height="54">'
        f'<path d="M{width - 230} 2 V26 H140 V12" fill="none" stroke="#8590A2" stroke-width="2.5" '
        'stroke-dasharray="7 5"/><path d="M133 14 L140 1 L147 14 z" fill="#8590A2"/></svg>'
        f'<div class="lbl">{logo("github", 16)} Status check <code>continuous-integration/jenkins/pr-merge</code> '
        "can block the merge into <code>main</code></div></div>"
    )
    notes = (
        '<div class="notes">'
        '<div class="fnote"><b>Secrets:</b> the Snowflake private key comes from the Jenkins credential '
        "<code>snowflake-dbt-ci-private-key</code>. The account id is a Jenkins global environment variable, "
        "not stored in the repo.</div>"
        '<div class="fnote"><b>Kept after each build:</b> <code>manifest.json</code>, <code>run_results.json</code> '
        "and <code>dbt.log</code>. A new push cancels the PR's running build.</div>"
        '<div class="fnote"><b>Not covered yet:</b> deploying after merge, and CI for the Python loader, '
        "Airflow DAGs, container images and Terraform.</div>"
        "</div>"
    )
    body = (
        '<div class="title">CI/CD · dbt Pull Request Checks</div>'
        '<div class="subtitle">GitHub → Jenkins → dbt → short-lived Snowflake schemas → status check</div>'
        + row + ret + notes
    )
    return page(body, width, CI_CSS)


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

DIAGRAMS = {
    "architecture-overview": (overview, 1820),
    "dbt-lineage": (lineage, 1620),
    "ci-pipeline": (ci, 1620),
}


def render(edge: str, html: str, out_png: Path, width: int, work: Path) -> None:
    html_path = work / (out_png.stem + ".html")
    html_path.write_text(html, encoding="utf-8")
    subprocess.run(
        [
            edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            f"--user-data-dir={work / 'edge-profile'}",
            "--force-device-scale-factor=2", f"--window-size={width},1400",
            f"--screenshot={out_png}", html_path.as_uri(),
        ],
        check=True, capture_output=True, timeout=120,
    )


def trim(png: Path) -> None:
    """Crop the empty white space below the content."""
    from PIL import Image, ImageChops

    img = Image.open(png).convert("RGB")
    bg = Image.new("RGB", img.size, (255, 255, 255))
    box = ImageChops.difference(img, bg).getbbox()
    if box:
        pad = 56
        img.crop((0, 0, img.width, min(img.height, box[3] + pad))).save(png, optimize=True)


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    icons_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    edge = sys.argv[3] if len(sys.argv) > 3 else r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    load_icons(icons_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name, (build, width) in DIAGRAMS.items():
            out = out_dir / f"{name}.png"
            render(edge, build(), out, width, work)
            trim(out)
            print(f"wrote {out}")


if __name__ == "__main__":
    main()
