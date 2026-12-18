"""Synthetic table fixtures and UI helpers for the three Phase 5 batch 2 tasks."""
import copy
from conftest import fixture


def project(rows=3, cols=3, **layout):
    p = copy.deepcopy(fixture("poc2_complet.json"))
    t = next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "table")
    t["elementId"] = "batch2-table"
    t["layout"] = dict(x=.1, y=.1, width=.45, height=.3, rotation=0)
    t["layout"].update(layout)
    t["content"] = {
        "columns": [{"columnKey": f"c{c}", "header": f"Col {c}"} for c in range(1, cols + 1)],
        "rows": [{"rowKey": f"r{r}", "cells": {f"c{c}": {"value": f"{r}/{c}", "bindingId": None} for c in range(1, cols + 1)}} for r in range(1, rows + 1)],
    }
    t["style"] = {"fontFamily": "Calibri", "fontSizePt": 11, "bodyBackground": "#FFFFFF", "bodyColor": "#000000",
                  "borderColor": "#000000", "border": {"widthPt": .75, "dash": "solid", "inner": "all", "outer": True},
                  "showHeader": False, "zebra": False,
                  "columnStyles": {f"c{c}": {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for c in range(1, cols + 1)}}
    t["bindings"] = []
    if cols >= 2:
        t["bindings"] = [{"bindingId": "stable-financial", "role": "cell", "label": "Synthetic NAV", "seriesId": "fixture_fonds|ZZF01 XX|NAV",
                          "universeId": "fixture_fonds", "dateRule": {"kind": "report"}, "observation": {"requested": "2026-08-31", "observed": "2026-08-31"}}]
        t["content"]["rows"][0]["cells"]["c2"] = {"value": 108.31, "bindingId": "stable-financial"}
    p["reportingDate"] = "2026-08-31"
    p["slides"] = [dict(p["slides"][0], elements=[t])]
    return p


def table(page):
    return page.evaluate("()=>__ws.getProject().slides[0].elements[0]")


def td(page, row, col):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='batch2-table'] td[data-dm-row='{row}'][data-dm-col='{col}']")


def tab(page, name):
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name=name, exact=True).click()


def button(page, name):
    return page.locator(".dm-workspace-ribbon").get_by_role("button", name=name, exact=True)


def menu(page, name):
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=name, exact=True).click()


def border(page, name):
    button(page, "Bordures").click()
    menu(page, name)


def pen(page, name):
    button(page, "Style des bordures").click()
    menu(page, name)


def geometry(page):
    return page.locator(".dm-workspace-slide [data-dm-element-id='batch2-table']").evaluate("""n=>{
      const slide=n.closest('.dm-workspace-slide'),scale=slide.getBoundingClientRect().width/960,box=n.getBoundingClientRect();
      return {width:box.width/scale,height:box.height/scale,
        rows:[...n.querySelectorAll('tbody tr')].map(r=>r.getBoundingClientRect().height/scale),
        cols:[...n.querySelectorAll('colgroup col')].map(c=>parseFloat(getComputedStyle(c).width)/scale)};
    }""")
