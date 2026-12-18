"""E7 : aucune disparition silencieuse des commentaires des deux sources."""
import io
import zipfile

import pytest

from trame import projets
from conftest import fixture_projet
from test_export_conservation import DEPOT, projet_importe, source_pptx


def rapport(client, p):
    rep = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200
    return rep.json()


def test_commentaires_trame_signales_sans_modifier_le_fil(client, reglages, enregistrer):
    p = enregistrer(fixture_projet())
    url = f"/api/projets/{p['projectId']}/commentaires"
    rep = client.put(url, json={"action": "create", "base": 0, "text": "Discussion synthetique",
                               "authorName": "Test", "target": {"slideId": p["slides"][0]["slideId"], "elementId": None}})
    assert rep.status_code == 200
    avant = client.get(url).json()
    r = rapport(client, p)
    assert r["exportable"]
    assert any(a["code"] == "commentaires-exportes" and a["niveau"] == "info" for a in r["avertissements"])
    exported=client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert exported.status_code == 200 and r['commentaires']['count']==1
    with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
        parts=[n for n in z.namelist() if n.startswith('ppt/comments/')]
        assert len(parts)==1 and b'Discussion synthetique' in z.read(parts[0])
    assert client.get(url).json() == avant


def test_commentaires_pptx_origine_signales(client, reglages):
    p = projets.creer(reglages, projet_importe(reglages, source_pptx()), "Test")
    source = reglages.depots / DEPOT / "source.pptx"
    for part in ("ppt/comments/comment1.xml", "ppt/comments/modernComment_1.xml"):
        # La détection E7 inventorie les parties sans lire ni transformer leurs auteurs/textes.
        with zipfile.ZipFile(io.BytesIO(source_pptx())) as z:
            flux = io.BytesIO()
            with zipfile.ZipFile(flux, "w", zipfile.ZIP_DEFLATED) as dest:
                for n in z.namelist():
                    dest.writestr(n, z.read(n))
                dest.writestr(part, b'<comments/>')
        source.write_bytes(flux.getvalue())
        avant = source.read_bytes()
        r = rapport(client, p)
        assert not r["exportable"]
        assert any(a["code"] == "commentaires-source-non-importes" and a['niveau']=='bloquant' for a in r["avertissements"])
        assert client.post(f"/api/projets/{p['projectId']}/export.pptx",json={'revision':p['trame']['revision']}).status_code==422
        assert source.read_bytes() == avant


def test_source_corrompue_demande_confirmation_avant_reconstruction(client, reglages):
    p = projets.creer(reglages, projet_importe(reglages, source_pptx()), "Test")
    (reglages.depots / DEPOT / "source.pptx").write_bytes(b"PK\x03\x04source corrompue")
    r = rapport(client, p)
    assert r["exportable"] and r["mode"] == "vierge"
    assert r["confirmationsRequises"] == ["origine-indisponible"]
    url = f"/api/projets/{p['projectId']}/export.pptx"
    body = {"revision": p["trame"]["revision"]}
    assert client.post(url, json=body).status_code == 422
    assert client.post(url, json={**body, "confirmations": ["origine-indisponible"]}).status_code == 200


@pytest.mark.parametrize("route", ["export/rapport", "export.pptx"])
def test_erreur_inattendue_renvoie_500_sans_chemin(client, enregistrer, monkeypatch, route):
    from trame import export_pptx
    p = enregistrer(fixture_projet())
    def casser(*args):
        raise RuntimeError("secret chemin prive a ne pas publier")
    monkeypatch.setattr(export_pptx, "ecrire", casser)
    rep = client.post(f"/api/projets/{p['projectId']}/{route}", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 500
    assert "journal" in rep.json()["detail"]
    assert "secret" not in rep.text and "chemin prive" not in rep.text


def test_connecteur_reancre_signale_avec_objet_cible(client, enregistrer):
    p = enregistrer(fixture_projet())
    r = rapport(client, p)
    ecarts = [a for a in r["avertissements"] if a["code"] == "connecteur-reancre"]
    assert len(ecarts) == 1 and ecarts[0]["elementId"] == "el-connecteur"
    assert ecarts[0]["niveau"] == "avertissement" and r["exportable"]


@pytest.mark.parametrize("contenu_interdit", ["macro", "relation-externe"])
def test_source_active_ou_externe_refusee_sans_mutation(client, reglages, contenu_interdit):
    from pptx import Presentation
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    prs = Presentation(io.BytesIO(source_pptx()))
    if contenu_interdit == "macro":
        # Marqueur inerte : aucun code VBA executable et aucune ouverture Office.
        part = Part(PackURI("/ppt/vbaProject.bin"), "application/vnd.ms-office.vbaProject",
                    prs.part.package, b"SYNTHETIC NON EXECUTABLE MARKER")
        prs.part.relate_to(part, "http://schemas.microsoft.com/office/2006/relationships/vbaProject")
    else:
        prs.part.relate_to("https://example.invalid/synthetic",
                          "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    flux = io.BytesIO()
    prs.save(flux)
    p = projets.creer(reglages, projet_importe(reglages, flux.getvalue()), "Test")
    source = reglages.depots / DEPOT / "source.pptx"
    avant = source.read_bytes()
    r = rapport(client, p)
    assert not r["exportable"]
    assert any(a["niveau"] == "bloquant" and a["code"] == "export-impossible" for a in r["avertissements"])
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 422 and "origine" in rep.json()["detail"]
    assert "example.invalid" not in rep.text
    assert source.read_bytes() == avant
