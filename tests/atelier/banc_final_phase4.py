"""Banc ciblé du dernier lot : Edge, vraie API, projets synthétiques et captures facultatives."""
import os
from pathlib import Path

import pytest

from test_task07_avance import CREER
from test_tableaux_dimensions_bordures import enregistrer


class Scene:
    def __init__(self, page, url):
        self.page, self.url = page, url

    def create(self, elements):
        self.page.goto(self.url + "/donnees")
        self.page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = self.page.evaluate(CREER, elements)
        self.open(pid)
        return pid

    def open(self, pid):
        self.page.goto(self.url + "/projets/" + pid)
        self.page.wait_for_selector(".dm-workspace-slide")

    def project(self, pid):
        return self.page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)

    def element(self, pid, eid="el-tab"):
        return next(e for s in self.project(pid)["slides"] for e in s["elements"] if e["elementId"] == eid)

    def save(self):
        enregistrer(self.page)

    def capture(self, name):
        folder = os.environ.get("TRAME_FINAL_CAPTURES")
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            self.page.evaluate("() => Promise.all(document.getAnimations().filter(a => a.effect.getComputedTiming().iterations !== Infinity).map(a => a.finished.catch(() => null)))")
            self.page.screenshot(path=str(Path(folder) / (name + ".png")), full_page=True)


@pytest.fixture
def final_scene(navigateur, request):
    url = os.environ.get("TRAME_FINAL_TEST_URL") or request.getfixturevalue("trame")
    context = navigateur.new_context(viewport={"width": 1440, "height": 1000})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Recette finale synthétique'))")
    page = context.new_page()
    errors, failures = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: failures.append((r.status, r.url)) if r.status >= 400 else None)
    yield Scene(page, url)
    context.close()
    assert not errors, errors
    assert not failures, failures
