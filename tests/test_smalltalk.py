from chatbot.services import smalltalk


def test_small_talk_detected():
    assert smalltalk.reply("Bonjour") == smalltalk.GREETING_REPLY
    assert smalltalk.reply("Salut TARS !") == smalltalk.GREETING_REPLY
    assert smalltalk.reply("Merci beaucoup") == smalltalk.THANKS_REPLY
    assert smalltalk.reply("Au revoir") == smalltalk.BYE_REPLY
    assert smalltalk.reply("ok ça marche") == smalltalk.VAGUE_REPLY
    assert smalltalk.reply("Très bien, merci !") == smalltalk.THANKS_REPLY


def test_real_questions_are_not_small_talk():
    for q in ["Bonjour, mon wifi ne marche pas", "ça marche pas", "non toujours pas",
              "merci mais l'imprimante est toujours hors ligne", "VPN", ""]:
        assert smalltalk.reply(q) is None, q
