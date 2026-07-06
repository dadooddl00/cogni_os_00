from datetime import date

from cogni_os_00.models import SavoirActuel
from cogni_os_00.arbiter import arbitrer, detecter_contradiction


def _savoir(confiance, texte="x", jour=1, sujet="s"):
    return SavoirActuel(texte=texte, source="src", date=date(2024, 1, jour), confiance=confiance, sujet=sujet)


def test_aucun_savoir():
    verdict = arbitrer([])
    assert verdict.retenu is None
    assert verdict.tranche is False


def test_savoir_unique_pas_de_contradiction():
    savoir = _savoir(0.7)
    verdict = arbitrer([savoir])
    assert verdict.tranche is True
    assert verdict.retenu == savoir
    assert verdict.ecartes == []


def test_deux_savoirs_ecart_net_tranche():
    fort = _savoir(0.9, texte="fort")
    faible = _savoir(0.5, texte="faible")
    verdict = arbitrer([fort, faible])
    assert verdict.tranche is True
    assert verdict.retenu.texte == "fort"
    assert faible in verdict.ecartes


def test_deux_savoirs_ecart_sous_seuil_ne_tranche_pas():
    a = _savoir(0.6, texte="a")
    b = _savoir(0.55, texte="b")  # écart de 0.05 < seuil 0.15
    verdict = arbitrer([a, b])
    assert verdict.tranche is False
    assert verdict.retenu is None
    assert len(verdict.ecartes) == 2


def test_detecter_contradiction():
    assert detecter_contradiction([]) is False
    assert detecter_contradiction([_savoir(0.5)]) is False
    assert detecter_contradiction([_savoir(0.5), _savoir(0.6)]) is True
