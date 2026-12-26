"""Generate the Power BI project (PBIP: TMDL semantic model + PBIR report) from code.

The report reads the CSV star schema in powerbi/data via a DataFolder parameter, so the
whole model, its DAX measures and every visual are reviewable text under version control.

    python -m src.build_pbip            # writes powerbi/RetailForecast.*
"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import os

ROOT = Path(__file__).resolve().parent.parent
# PBIP paths must stay under Windows' 260-character limit: set PBIP_OUT to a short folder if needed
PBI = Path(os.environ.get("PBIP_OUT", ROOT / "powerbi"))
NAME = "RetailForecast"
SM = PBI / f"{NAME}.SemanticModel"
RP = PBI / f"{NAME}.Report"
THEME = "CY25SU12"
THEME_SRC = Path(r"C:\Program Files\Microsoft Power BI Desktop\bin\WebView2Resources\minerva"
                 r"\sharedresources\BaseThemes") / f"{THEME}.json"
S = "https://developer.microsoft.com/json-schemas/fabric"


def tag() -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"retail-forecast/{next(_counter)}"))


def _count():
    i = 0
    while True:
        i += 1
        yield i


_counter = _count()

# ----------------------------------------------------------------------------------------
# Semantic model
# ----------------------------------------------------------------------------------------
# table -> list of (column, tmdl dataType, M type, extra properties)
TABLES = {
    "dim_sector": [
        ("sector_id", "string", "type text", {}),
        ("sector_name", "string", "type text", {"sortByColumn": "sort_order"}),
        ("value_cdid", "string", "type text", {}),
        ("volume_cdid", "string", "type text", {}),
        ("online_cdid", "string", "type text", {}),
        ("sort_order", "int64", "Int64.Type", {"isHidden": True}),
        ("is_nonfood_subsector", "boolean", "type logical", {}),
    ],
    "dim_date": [
        ("month", "dateTime", "type date", {"formatString": "mmm yyyy"}),
        ("year", "int64", "Int64.Type", {}),
        ("month_num", "int64", "Int64.Type", {"isHidden": True}),
        ("month_name", "string", "type text", {"sortByColumn": "month_num"}),
        ("quarter", "string", "type text", {}),
        ("year_month", "string", "type text", {}),
        ("is_golden_quarter_peak", "boolean", "type logical", {}),
        ("is_covid_disruption", "boolean", "type logical", {}),
    ],
    "fact_retail_metrics": [
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("month", "dateTime", "type date", {"isHidden": True}),
        ("value_index", "double", "type number", {}),
        ("volume_index", "double", "type number", {}),
        ("online_share_pct", "double", "type number", {}),
        ("avg_weekly_sales_gbp_m", "double", "type number", {}),
        ("implied_price_index", "double", "type number", {}),
        ("value_yoy_pct", "double", "type number", {}),
        ("volume_yoy_pct", "double", "type number", {}),
        ("price_yoy_pct", "double", "type number", {}),
        ("volume_12m_growth_pct", "double", "type number", {}),
    ],
    "fact_forecast": [
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("measure", "string", "type text", {}),
        ("month", "dateTime", "type date", {"isHidden": True}),
        ("model", "string", "type text", {}),
        ("forecast", "double", "type number", {}),
        ("is_selected", "boolean", "type logical", {}),
        ("lo95", "double", "type number", {}),
        ("lo80", "double", "type number", {}),
        ("hi80", "double", "type number", {}),
        ("hi95", "double", "type number", {}),
    ],
    "fact_accuracy": [
        ("model", "string", "type text", {}),
        ("mape", "double", "type number", {}),
        ("bias_pct", "double", "type number", {}),
        ("n", "int64", "Int64.Type", {}),
        ("mase", "double", "type number", {}),
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("measure", "string", "type text", {}),
        ("is_selected", "boolean", "type logical", {}),
    ],
    "fact_accuracy_horizon": [
        ("model", "string", "type text", {}),
        ("horizon", "int64", "Int64.Type", {}),
        ("mape", "double", "type number", {}),
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("measure", "string", "type text", {}),
    ],
    "seasonality_index": [
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("month_num", "int64", "Int64.Type", {"isHidden": True}),
        ("month_name", "string", "type text", {"sortByColumn": "month_num"}),
        ("seasonal_index", "double", "type number", {}),
    ],
    "outlook_2027": [
        ("sector_id", "string", "type text", {"isHidden": True}),
        ("sector_name", "string", "type text", {"isHidden": True}),
        ("measure", "string", "type text", {}),
        ("avg_index_2026", "double", "type number", {}),
        ("avg_index_2027", "double", "type number", {}),
        ("growth_2027_pct", "double", "type number", {}),
        ("growth_2027_lo80_pct", "double", "type number", {}),
        ("growth_2027_hi80_pct", "double", "type number", {}),
    ],
}

PCT = '0.0%;-0.0%;0.0%'
IDX = '#,0.0'
# table -> list of (measure name, DAX, format string)
MEASURES = {
    "fact_retail_metrics": [
        ("Latest Month", "CALCULATE(MAX(fact_retail_metrics[month]), REMOVEFILTERS(dim_date))", "mmm yyyy"),
        ("Data To", '"Data to " & FORMAT([Latest Month], "mmm yyyy")', None),
        ("Volume Index", "AVERAGE(fact_retail_metrics[volume_index])", IDX),
        ("Value Index", "AVERAGE(fact_retail_metrics[value_index])", IDX),
        ("Volume (since 2018)", "IF(MAX(dim_date[year]) >= 2018, [Volume Index])", IDX),
        ("Volume (since 2019)", "IF(MAX(dim_date[year]) >= 2019, [Volume Index])", IDX),
        ("Value (since 2019)", "IF(MAX(dim_date[year]) >= 2019, [Value Index])", IDX),
        ("Implied Price (since 2019)",
         "IF(MAX(dim_date[year]) >= 2019, AVERAGE(fact_retail_metrics[implied_price_index]))", IDX),
        ("Latest Volume YoY",
         "VAR m = [Latest Month] RETURN CALCULATE(AVERAGE(fact_retail_metrics[volume_yoy_pct]), "
         "REMOVEFILTERS(dim_date), dim_date[month] = m) / 100", PCT),
        ("Latest Value YoY",
         "VAR m = [Latest Month] RETURN CALCULATE(AVERAGE(fact_retail_metrics[value_yoy_pct]), "
         "REMOVEFILTERS(dim_date), dim_date[month] = m) / 100", PCT),
        ("Latest Online Share",
         "VAR m = [Latest Month] RETURN CALCULATE(AVERAGE(fact_retail_metrics[online_share_pct]), "
         "REMOVEFILTERS(dim_date), dim_date[month] = m) / 100", PCT),
    ],
    "fact_forecast": [
        ("Forecast Volume",
         'CALCULATE(AVERAGE(fact_forecast[forecast]), fact_forecast[is_selected] = TRUE(), '
         'fact_forecast[measure] = "volume_index")', IDX),
        ("Forecast Low 80",
         'CALCULATE(AVERAGE(fact_forecast[lo80]), fact_forecast[is_selected] = TRUE(), '
         'fact_forecast[measure] = "volume_index")', IDX),
        ("Forecast High 80",
         'CALCULATE(AVERAGE(fact_forecast[hi80]), fact_forecast[is_selected] = TRUE(), '
         'fact_forecast[measure] = "volume_index")', IDX),
        ("Forecast Value",
         'CALCULATE(AVERAGE(fact_forecast[forecast]), fact_forecast[is_selected] = TRUE(), '
         'fact_forecast[measure] = "value_index")', IDX),
    ],
    "outlook_2027": [
        ("2027 Volume Growth",
         'CALCULATE(AVERAGE(outlook_2027[growth_2027_pct]), outlook_2027[measure] = "volume_index") / 100', PCT),
        ("2027 Value Growth",
         'CALCULATE(AVERAGE(outlook_2027[growth_2027_pct]), outlook_2027[measure] = "value_index") / 100', PCT),
        ("2027 Volume Low 80",
         'CALCULATE(AVERAGE(outlook_2027[growth_2027_lo80_pct]), outlook_2027[measure] = "volume_index") / 100',
         PCT),
        ("2027 Volume High 80",
         'CALCULATE(AVERAGE(outlook_2027[growth_2027_hi80_pct]), outlook_2027[measure] = "volume_index") / 100',
         PCT),
    ],
    "fact_accuracy": [
        ("Avg MAPE", "AVERAGE(fact_accuracy[mape]) / 100", "0.00%"),
        ("Avg MASE", "AVERAGE(fact_accuracy[mase])", "0.00"),
        ("Selected Model",
         'CALCULATE(FIRSTNONBLANK(fact_accuracy[model], 1), fact_accuracy[is_selected] = TRUE(), '
         'fact_accuracy[measure] = "volume_index")', None),
        ("Selected Model MAPE",
         'CALCULATE(AVERAGE(fact_accuracy[mape]), fact_accuracy[is_selected] = TRUE(), '
         'fact_accuracy[measure] = "volume_index") / 100', "0.00%"),
        ("Naive MAPE",
         'CALCULATE(AVERAGE(fact_accuracy[mape]), fact_accuracy[model] = "seasonal_naive", '
         'fact_accuracy[measure] = "volume_index") / 100', "0.00%"),
        ("Error Reduction vs Naive", "1 - DIVIDE([Selected Model MAPE], [Naive MAPE])", PCT),
    ],
    "fact_accuracy_horizon": [
        ("MAPE by Horizon",
         'CALCULATE(AVERAGE(fact_accuracy_horizon[mape]), fact_accuracy_horizon[measure] = "volume_index") / 100',
         "0.00%"),
    ],
    "seasonality_index": [
        ("Seasonal Index", "AVERAGE(seasonality_index[seasonal_index])", "0"),
    ],
}

RELATIONSHIPS = [
    ("fact_retail_metrics", "sector_id", "dim_sector", "sector_id"),
    ("fact_retail_metrics", "month", "dim_date", "month"),
    ("fact_forecast", "sector_id", "dim_sector", "sector_id"),
    ("fact_forecast", "month", "dim_date", "month"),
    ("fact_accuracy", "sector_id", "dim_sector", "sector_id"),
    ("fact_accuracy_horizon", "sector_id", "dim_sector", "sector_id"),
    ("seasonality_index", "sector_id", "dim_sector", "sector_id"),
    ("outlook_2027", "sector_id", "dim_sector", "sector_id"),
]


def q(name: str) -> str:
    return f"'{name}'" if any(c in name for c in " ()-0123456789") else name


def table_tmdl(table: str) -> str:
    cols = TABLES[table]
    out = [f"table {table}", f"\tlineageTag: {tag()}", ""]
    for name, dax, fmt in MEASURES.get(table, []):
        out.append(f"\tmeasure {q(name)} = {dax}")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out.append(f"\t\tlineageTag: {tag()}")
        out.append("")
    for name, dtype, _, extra in cols:
        out.append(f"\tcolumn {name}")
        out.append(f"\t\tdataType: {dtype}")
        if "formatString" in extra:
            out.append(f"\t\tformatString: {extra['formatString']}")
        if extra.get("isHidden"):
            out.append("\t\tisHidden")
        out.append(f"\t\tlineageTag: {tag()}")
        out.append("\t\tsummarizeBy: none")
        out.append(f"\t\tsourceColumn: {name}")
        if "sortByColumn" in extra:
            out.append(f"\t\tsortByColumn: {extra['sortByColumn']}")
        out.append("")
    types = ", ".join(f'{{"{n}", {m}}}' for n, _, m, _ in cols)
    out += [
        f"\tpartition {table} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "{table}.csv"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
        "\t\t\t\tin",
        "\t\t\t\t    Typed",
        "",
    ]
    return "\n".join(out)


def write_semantic_model() -> None:
    if SM.exists():
        shutil.rmtree(SM)
    (SM / "definition" / "tables").mkdir(parents=True)
    (SM / "definition.pbism").write_text(json.dumps({
        "$schema": f"{S}/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}}, indent=2))
    (SM / "definition" / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1600\n\n")
    model = ["model Model", "\tculture: en-GB", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-GB", "\tdataAccessOptions", "\t\tlegacyRedirects",
             "\t\treturnErrorValuesAsNull", "",
             '\tannotation PBI_QueryOrder = ' + json.dumps(["DataFolder", *TABLES]), "",
             "\tannotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {t}" for t in TABLES]
    (SM / "definition" / "model.tmdl").write_text("\n".join(model) + "\n")
    folder = os.environ.get("PBIP_DATA", str((PBI / "data").resolve()) + "\\")
    (SM / "definition" / "expressions.tmdl").write_text(
        f'expression DataFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", '
        f'IsParameterQueryRequired = true]\n\tlineageTag: {tag()}\n\n'
        "\tannotation PBI_ResultType = Text\n")
    rel = []
    for i, (ft, fc, tt, tc) in enumerate(RELATIONSHIPS):
        rel += [f"relationship {tag()}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
    (SM / "definition" / "relationships.tmdl").write_text("\n".join(rel))
    for t in TABLES:
        (SM / "definition" / "tables" / f"{t}.tmdl").write_text(table_tmdl(t))


# ----------------------------------------------------------------------------------------
# Report (PBIR)
# ----------------------------------------------------------------------------------------
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def mea(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field, display=None):
    kind = "Column" if "Column" in field else "Measure"
    ent = field[kind]["Expression"]["SourceRef"]["Entity"]
    prop = field[kind]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": display or prop}
    if display:
        p["displayName"] = display
    return p


def title(text):
    return {"title": [{"properties": {"show": lit("true"), "text": lit(f"'{text}'"),
                                      "fontSize": lit("12D"), "bold": lit("true")}}]}


def series_style(*specs):
    """specs: (queryRef, colour, dashed?) -> objects for line charts"""
    dp, ls = [], []
    for ref, colour, dashed in specs:
        dp.append({"properties": {"fill": {"solid": {"color": lit(f"'{colour}'")}}}, "selector": {"metadata": ref}})
        ls.append({"properties": {"lineStyle": lit("'dashed'" if dashed else "'solid'"),
                                  "strokeWidth": lit("1L" if dashed else "3L")}, "selector": {"metadata": ref}})
    return {"dataPoint": dp, "lineStyles": ls,
            "valueAxis": [{"properties": {"showAxisTitle": lit("false")}}],
            "categoryAxis": [{"properties": {"showAxisTitle": lit("false")}}]}


def visual(name, vtype, x, y, w, h, query=None, objects=None, vco=None, z=0, filters=None, sort=None):
    v = {"visualType": vtype}
    if query:
        v["query"] = {"queryState": query}
        if sort:
            v["query"]["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}],
                                            "isDefaultSort": False}
    if objects:
        v["objects"] = objects
    if vco:
        v["visualContainerObjects"] = vco
    v["drillFilterOtherVisuals"] = True
    out = {"$schema": f"{S}/item/report/definition/visualContainer/1.8.0/schema.json", "name": name,
           "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": v}
    if filters:
        out["filterConfig"] = {"filters": filters}
    return out


def textbox(name, text, sub, x, y, w, h):
    paras = [{"textRuns": [{"value": text, "textStyle": {"fontSize": "20pt", "fontWeight": "bold",
                                                        "color": "#1f2937"}}]}]
    if sub:
        paras.append({"textRuns": [{"value": sub, "textStyle": {"fontSize": "11pt", "color": "#6b7280"}}]})
    return visual(name, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]})


def sector_slicer(name, x, y, w=300, h=70, default="All retailing"):
    flt = {"Version": 2, "From": [{"Name": "d", "Entity": "dim_sector", "Type": 0}],
           "Where": [{"Condition": {"In": {"Expressions": [
               {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "sector_name"}}],
               "Values": [[{"Literal": {"Value": f"'{default}'"}}]]}}}]}
    return visual(name, "slicer", x, y, w, h,
                  query={"Values": {"projections": [proj(col("dim_sector", "sector_name"), "Sector")]}},
                  objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                           "selection": [{"properties": {"singleSelect": lit("true")}}],
                           "general": [{"properties": {"filter": {"filter": flt}}}]},
                  vco=title("Sector"))


def card(name, m_entity, m_prop, label, x, y, w=240, h=110):
    return visual(name, "card", x, y, w, h,
                  query={"Values": {"projections": [proj(mea(m_entity, m_prop), label)]}},
                  objects={"labels": [{"properties": {"fontSize": lit("24D")}}],
                           "categoryLabels": [{"properties": {"show": lit("true")}}]})


def pages():
    P = {}
    # 1 Overview ------------------------------------------------------------------------
    v = [textbox("title1", "UK Retail Sales Forecast 2027",
                 "ONS Retail Sales Index, Great Britain · volume = quantity bought, value = £ spent", 20, 10, 900, 70),
         sector_slicer("slicer1", 960, 10),
         card("card_data", "fact_retail_metrics", "Data To", "Latest data", 20, 95),
         card("card_volyoy", "fact_retail_metrics", "Latest Volume YoY", "Volume vs last year", 270, 95),
         card("card_valyoy", "fact_retail_metrics", "Latest Value YoY", "Value vs last year", 520, 95),
         card("card_online", "fact_retail_metrics", "Latest Online Share", "Online share", 770, 95),
         card("card_2027", "outlook_2027", "2027 Volume Growth", "2027 volume growth (forecast)", 1020, 95),
         visual("line_fc", "lineChart", 20, 220, 1240, 480, query={
             "Category": {"projections": [proj(col("dim_date", "month"), "Month")]},
             "Y": {"projections": [proj(mea("fact_retail_metrics", "Volume (since 2018)"), "Actual"),
                                   proj(mea("fact_forecast", "Forecast Volume"), "Forecast"),
                                   proj(mea("fact_forecast", "Forecast Low 80"), "Low (80%)"),
                                   proj(mea("fact_forecast", "Forecast High 80"), "High (80%)")]}},
             objects=series_style(("fact_retail_metrics.Volume (since 2018)", "#1f2937", False),
                                  ("fact_forecast.Forecast Volume", "#2563eb", False),
                                  ("fact_forecast.Forecast Low 80", "#93c5fd", True),
                                  ("fact_forecast.Forecast High 80", "#93c5fd", True)),
             vco=title("Sales volume index: actuals and 13-month forecast with 80% interval"))]
    P["overview"] = ("Overview", v, [])
    # 2 Sector outlook --------------------------------------------------------------------
    v = [textbox("title2", "Sector outlook", "2027 growth by sector, and the gap between £ spent and quantity bought",
                 20, 10, 900, 70),
         sector_slicer("slicer2", 960, 10),
         visual("bar_outlook", "clusteredBarChart", 20, 95, 600, 330, query={
             "Category": {"projections": [proj(col("dim_sector", "sector_name"), "Sector")]},
             "Y": {"projections": [proj(mea("outlook_2027", "2027 Volume Growth"), "Volume"),
                                   proj(mea("outlook_2027", "2027 Value Growth"), "Value")]}},
             sort=(mea("outlook_2027", "2027 Volume Growth"), "Descending"),
             objects={"dataPoint": [
                 {"properties": {"fill": {"solid": {"color": lit("'#2563eb'")}}},
                  "selector": {"metadata": "outlook_2027.2027 Volume Growth"}},
                 {"properties": {"fill": {"solid": {"color": lit("'#ea580c'")}}},
                  "selector": {"metadata": "outlook_2027.2027 Value Growth"}}],
                 "labels": [{"properties": {"show": lit("true")}}],
                 "valueAxis": [{"properties": {"showAxisTitle": lit("false")}}],
                 "categoryAxis": [{"properties": {"showAxisTitle": lit("false")}}]},
             vco=title("Forecast growth in 2027 vs 2026")),
         visual("line_valvol", "lineChart", 640, 95, 620, 330, query={
             "Category": {"projections": [proj(col("dim_date", "month"), "Month")]},
             "Y": {"projections": [proj(mea("fact_retail_metrics", "Value (since 2019)"), "Value"),
                                   proj(mea("fact_retail_metrics", "Volume (since 2019)"), "Volume"),
                                   proj(mea("fact_retail_metrics", "Implied Price (since 2019)"),
                                        "Implied price")]}},
             objects=series_style(("fact_retail_metrics.Value (since 2019)", "#ea580c", False),
                                  ("fact_retail_metrics.Volume (since 2019)", "#2563eb", False),
                                  ("fact_retail_metrics.Implied Price (since 2019)", "#1f2937", True)),
             vco=title("Value vs volume since 2019 (selected sector)")),
         visual("tbl_outlook", "tableEx", 20, 440, 1240, 260, query={
             "Values": {"projections": [proj(col("dim_sector", "sector_name"), "Sector"),
                                        proj(mea("outlook_2027", "2027 Volume Growth"), "2027 volume"),
                                        proj(mea("outlook_2027", "2027 Volume Low 80"), "Low (80%)"),
                                        proj(mea("outlook_2027", "2027 Volume High 80"), "High (80%)"),
                                        proj(mea("outlook_2027", "2027 Value Growth"), "2027 value"),
                                        proj(mea("fact_accuracy", "Selected Model"), "Model"),
                                        proj(mea("fact_accuracy", "Selected Model MAPE"), "Backtest MAPE")]}},
             vco=title("Forecast summary by sector"))]
    # the bar chart and table show every sector, so the slicer must not filter them
    P["outlook"] = ("Sector outlook", v, [("slicer2", "bar_outlook"), ("slicer2", "tbl_outlook")])
    # 3 Seasonality -----------------------------------------------------------------------
    v = [textbox("title3", "Seasonality", "100 = an average month (2015-19 and 2022-25, pandemic years excluded)",
                 20, 10, 900, 70),
         sector_slicer("slicer3", 960, 10),
         visual("mx_season", "pivotTable", 20, 95, 1240, 300, query={
             "Rows": {"projections": [proj(col("dim_sector", "sector_name"), "Sector")]},
             "Columns": {"projections": [proj(col("seasonality_index", "month_name"), "Month")]},
             "Values": {"projections": [proj(mea("seasonality_index", "Seasonal Index"), "Index")]}},
             objects={"values": [{"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {
                 "Input": mea("seasonality_index", "Seasonal Index"),
                 "FillRule": {"linearGradient3": {
                     "min": {"color": {"Literal": {"Value": "'#2563eb'"}}, "value": {"Literal": {"Value": "80D"}}},
                     "mid": {"color": {"Literal": {"Value": "'#ffffff'"}}, "value": {"Literal": {"Value": "100D"}}},
                     "max": {"color": {"Literal": {"Value": "'#dc2626'"}}, "value": {"Literal": {"Value": "130D"}}},
                     "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}}}}}}},
                 "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                              "metadata": "seasonality_index.Seasonal Index"}}],
                 "subTotals": [{"properties": {"rowSubtotals": lit("false"), "columnSubtotals": lit("false")}}]},
             vco=title("Seasonal index by sector and month")),
         visual("col_season", "clusteredColumnChart", 20, 410, 1240, 290, query={
             "Category": {"projections": [proj(col("seasonality_index", "month_name"), "Month")]},
             "Y": {"projections": [proj(mea("seasonality_index", "Seasonal Index"), "Seasonal index")]}},
             vco=title("Seasonal profile (selected sector)"))]
    P["season"] = ("Seasonality", v, [("slicer3", "mx_season")])
    # 4 Model accuracy --------------------------------------------------------------------
    v = [textbox("title4", "Forecast accuracy",
                 "Rolling-origin backtest: 13 forecast origins, 12 months ahead each, volume series", 20, 10, 1100, 70),
         visual("col_mape", "clusteredColumnChart", 20, 95, 600, 300, query={
             "Category": {"projections": [proj(col("fact_accuracy_horizon", "model"), "Model")]},
             "Y": {"projections": [proj(mea("fact_accuracy_horizon", "MAPE by Horizon"), "MAPE")]}},
             sort=(mea("fact_accuracy_horizon", "MAPE by Horizon"), "Ascending"),
             objects={"labels": [{"properties": {"show": lit("true")}}],
                      "valueAxis": [{"properties": {"showAxisTitle": lit("false")}}],
                      "categoryAxis": [{"properties": {"showAxisTitle": lit("false")}}]},
             vco=title("Average error (MAPE) by model")),
         visual("line_hz", "lineChart", 640, 95, 620, 300, query={
             "Category": {"projections": [proj(col("fact_accuracy_horizon", "horizon"), "Months ahead")]},
             "Series": {"projections": [proj(col("fact_accuracy_horizon", "model"), "Model")]},
             "Y": {"projections": [proj(mea("fact_accuracy_horizon", "MAPE by Horizon"), "MAPE")]}},
             objects={"valueAxis": [{"properties": {"showAxisTitle": lit("false")}}]},
             vco=title("Error grows with forecast horizon")),
         visual("tbl_acc", "tableEx", 20, 410, 1240, 290, query={
             "Values": {"projections": [proj(col("dim_sector", "sector_name"), "Sector"),
                                        proj(mea("fact_accuracy", "Selected Model"), "Selected model"),
                                        proj(mea("fact_accuracy", "Selected Model MAPE"), "Model MAPE"),
                                        proj(mea("fact_accuracy", "Naive MAPE"), "Seasonal naive MAPE"),
                                        proj(mea("fact_accuracy", "Error Reduction vs Naive"),
                                             "Error reduction")]}},
             vco=title("Selected model per sector vs seasonal-naive benchmark"))]
    P["accuracy"] = ("Model accuracy", v, [])
    return P


def write_report() -> None:
    if RP.exists():
        shutil.rmtree(RP)
    d = RP / "definition"
    (d / "pages").mkdir(parents=True)
    (RP / "definition.pbir").write_text(json.dumps({
        "$schema": f"{S}/item/report/definitionProperties/1.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2))
    (d / "version.json").write_text(json.dumps({
        "$schema": f"{S}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2))
    (d / "report.json").write_text(json.dumps({
        "$schema": f"{S}/item/report/definition/report/1.3.0/schema.json",
        "themeCollection": {"baseTheme": {"name": THEME, "reportVersionAtImport": "5.61",
                                          "type": "SharedResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": THEME, "path": f"BaseThemes/{THEME}.json",
                                         "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True}}, indent=2))
    tdir = RP / "StaticResources" / "SharedResources" / "BaseThemes"
    tdir.mkdir(parents=True)
    shutil.copy(THEME_SRC, tdir / f"{THEME}.json")
    P = pages()
    (d / "pages" / "pages.json").write_text(json.dumps({
        "$schema": f"{S}/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": list(P), "activePageName": next(iter(P))}, indent=2))
    for pid, (display, visuals, no_filter) in P.items():
        pd_ = d / "pages" / pid
        (pd_ / "visuals").mkdir(parents=True)
        page = {"$schema": f"{S}/item/report/definition/page/1.0.0/schema.json", "name": pid,
                "displayName": display, "displayOption": "FitToPage", "height": 720, "width": 1280}
        if no_filter:
            page["visualInteractions"] = [{"source": a, "target": b, "type": "NoFilter"} for a, b in no_filter]
        (pd_ / "page.json").write_text(json.dumps(page, indent=2))
        for i, v in enumerate(visuals):
            v["position"]["z"] = i * 1000
            v["position"]["tabOrder"] = i * 1000
            vd = pd_ / "visuals" / v["name"]
            vd.mkdir()
            (vd / "visual.json").write_text(json.dumps(v, indent=2))


def main() -> None:
    PBI.mkdir(parents=True, exist_ok=True)
    if PBI.resolve() != (ROOT / "powerbi").resolve():
        shutil.copytree(ROOT / "powerbi" / "data", PBI / "data", dirs_exist_ok=True)
    write_semantic_model()
    write_report()
    (PBI / f"{NAME}.pbip").write_text(json.dumps({
        "$schema": f"{S}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}},
        indent=2))
    (PBI / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
    print(f"wrote {PBI / (NAME + '.pbip')}")


if __name__ == "__main__":
    main()
