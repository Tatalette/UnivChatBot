from unittest.mock import MagicMock, patch

from chatbot.services import llm


def test_thinking_is_stripped():
    assert llm._strip_thinking("<think>\n\n</think>\n\n1. Redémarrez") == "1. Redémarrez"
    assert llm._strip_thinking("<think>je réfléchis\nlongtemps</think>2") == "2"
    # Raisonnement coupé par max_tokens : rien d'exploitable
    assert llm._strip_thinking("<think>je réfléchis encore") == ""
    assert llm._strip_thinking(None) == ""


def _fake_client(content):
    client = MagicMock()
    client.__enter__.return_value = client
    client.post.return_value.json.return_value = {"choices": [{"message": {"content": content}}]}
    return client


def test_no_think_disables_reasoning():
    client = _fake_client("<think></think>3")
    with patch.object(llm.settings, "llm_no_think", True), \
         patch("chatbot.services.llm.httpx.Client", return_value=client):
        n = llm.choose_kb_entry("wifi", [("a", "b"), ("c", "d"), ("e", "f")])
    assert n == 2
    assert client.post.call_args.kwargs["json"]["reasoning_effort"] == "none"


def test_no_think_switch_off_by_default():
    client = _fake_client("1")
    with patch.object(llm.settings, "llm_no_think", False), \
         patch("chatbot.services.llm.httpx.Client", return_value=client):
        llm.choose_kb_entry("wifi", [("a", "b")])
    # Le serveur de l'université (vLLM + Gemma) ne connaît pas ce paramètre
    assert "reasoning_effort" not in client.post.call_args.kwargs["json"]


def test_plain_text_normalizes_numbering_and_code():
    out = llm._plain_text("1 Lancez `teams --trace` dans un terminal.  \n2. Redémarrez\n10 Fin")
    assert out == "1. Lancez teams --trace dans un terminal.\n2. Redémarrez\n3. Fin"
    # Une ligne qui commence par une valeur n'est pas une étape
    assert llm._plain_text("5 GHz est plus rapide") == "5 GHz est plus rapide"


def test_rewrite_question_keeps_first_line_and_falls_back():
    with patch("chatbot.services.llm._chat", return_value="« Teams plante encore sur Ubuntu »\nExplication"):
        assert llm.rewrite_question([("q", "a")], "encore") == "Teams plante encore sur Ubuntu"
    with patch("chatbot.services.llm._chat", return_value="   "):
        assert llm.rewrite_question([("q", "a")], "encore") == "encore"


def test_generate_sends_history_as_turns():
    with patch("chatbot.services.llm._chat", return_value="ok") as chat:
        llm.generate("Q2", "ctx", [("Q1", "A" * 2000)])
    messages = chat.call_args.args[0]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert len(messages[2]["content"]) == llm.HISTORY_ANSWER_CHARS
    assert "Q2" in messages[3]["content"]


def test_plain_text_renumbers_continued_list():
    assert llm._plain_text("6. Vérifiez le pare-feu\n7. Contactez un technicien") == \
        "1. Vérifiez le pare-feu\n2. Contactez un technicien"


def test_renumber_keeps_separate_lists_apart():
    text = "Sur Windows :\n1. Ouvrez\n3. Fermez\nSur Mac :\n1. Ouvrez\n  • détail\n2. Fermez"
    assert llm.renumber(text) == "Sur Windows :\n1. Ouvrez\n2. Fermez\nSur Mac :\n1. Ouvrez\n  • détail\n2. Fermez"
