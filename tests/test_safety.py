import pytest

from chatbot.services import llm, safety


@pytest.mark.parametrize("line", [
    "2. Désactivez temporairement votre antivirus pour permettre l'installation, puis réactivez-le.",
    "5. Activez ou désactivez la double authentification sur votre compte si nécessaire.",
    "Coupez le pare-feu Windows le temps de l'installation.",
    "Si le problème ne se résout pas, désactivez Windows Defender.",
    "Le pare-feu peut être désactivé depuis le panneau de configuration.",
])
def test_dangerous_advice_detected(line):
    assert safety.advises_disabling(line)


@pytest.mark.parametrize("line", [
    "7. Évitez de désactiver la protection antivirus ou le pare-feu.",
    "Ne désactivez pas votre antivirus.",
    "N'arrêtez jamais le pare-feu.",
    "Votre antivirus ne doit pas être désactivé.",
    "Ajoutez le logiciel à la liste des exceptions de votre antivirus.",
    "Jetez un coup d'œil aux journaux du pare-feu.",
    "Vérifiez que la double authentification est bien configurée sur votre téléphone.",
])
def test_safe_advice_kept(line):
    assert not safety.advises_disabling(line)


def test_apply_removes_step_adds_note_and_fixes_tutoiement():
    answer = ("1. Vérifie que le logiciel est à jour.\n"
              "2. Désactivez temporairement votre antivirus.\n"
              "3. Exécutez l'installation en tant qu'administrateur.")
    fixed, fixes = safety.apply(answer)
    out = llm.renumber(fixed)
    assert out.splitlines()[:2] == ["1. Vérifiez que le logiciel est à jour.",
                                    "2. Exécutez l'installation en tant qu'administrateur."]
    assert out.endswith(safety.SAFE_NOTE)
    assert len(fixes) == 2


def test_apply_leaves_clean_answer_untouched():
    answer = "1. Redémarrez l'ordinateur.\n2. Vérifiez le câble."
    assert safety.apply(answer) == (answer, [])
