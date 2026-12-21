"""Voice notes: transcripts reach the AI, voice replies follow the text, failures never block the text."""
from app import voice
from app.models import Message
from app.services.conversation import Incoming, handle_incoming
from tests.test_flow import CUSTOMER_TG, claude, shop, text  # noqa: F401 (fixtures)


def voice_in(t, url="/media/voice/in.ogg"):
    handle_incoming(Incoming(telegram_id=CUSTOMER_TG, text=f"🎤 {t}", name="Chioma", audio_url=url))


def test_voice_note_gets_a_voice_reply_only(claude, outbox, shop, db, monkeypatch):
    monkeypatch.setattr(voice, "synthesize", lambda t, v="af_heart", speed=1.0: b"OggS-fake")
    monkeypatch.setattr(voice, "save_audio", lambda data, ext="ogg": "/media/voice/out.ogg")
    claude.steps = [lambda m: ("end_turn", [text("Yes o! We have 21k chains from ₦424,000.")])]
    voice_in("Do you get chain?")

    kinds = [s.kind for s in outbox.to(CUSTOMER_TG)]
    assert kinds == ["voice"]  # a voice note straight back, no text before it
    assert claude.requests[0]["messages"][-1]["content"] == "🎤 Do you get chain?"
    msgs = db.query(Message).order_by(Message.id).all()
    assert msgs[0].audio_url == "/media/voice/in.ogg"
    assert msgs[-1].sender == "ai" and msgs[-1].audio_url == "/media/voice/out.ogg"


def test_typed_message_gets_no_voice(claude, outbox, shop, monkeypatch):
    monkeypatch.setattr(voice, "synthesize", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not speak")))
    claude.steps = [lambda m: ("end_turn", [text("Hello!")])]
    handle_incoming(Incoming(telegram_id=CUSTOMER_TG, text="hi", name="Chioma"))
    assert [s.kind for s in outbox.to(CUSTOMER_TG)] == ["text"]


def test_voice_replies_can_be_switched_off(claude, outbox, shop, db, monkeypatch):
    from app.settings_store import set_setting

    set_setting(db, "voice_replies", False)
    db.commit()
    monkeypatch.setattr(voice, "synthesize", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not speak")))
    claude.steps = [lambda m: ("end_turn", [text("Sure!")])]
    voice_in("hello")
    assert [s.kind for s in outbox.to(CUSTOMER_TG)] == ["text"]


def test_tts_failure_still_delivers_text(claude, outbox, shop, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model missing")

    monkeypatch.setattr(voice, "synthesize", boom)
    claude.steps = [lambda m: ("end_turn", [text("We have rings too.")])]
    voice_in("Rings nko?")
    sent = outbox.to(CUSTOMER_TG)
    assert [s.kind for s in sent] == ["text"] and sent[0].text == "We have rings too."


def test_speakable_reads_naturally():
    out = voice.speakable("Yes! 🎉 The *21k* chain (12.5g) is ₦1,250,000 today.\n- Pickup: Ikeja\nhttps://x.y/z")
    assert "🎉" not in out and "*" not in out and "http" not in out
    assert "21 karat" in out and "12.5 grams" in out and "1250000 naira" in out
    assert len(voice.speakable("Word. " * 400)) <= 1200


def test_long_reply_voice_then_full_text(claude, outbox, shop, monkeypatch):
    monkeypatch.setattr(voice, "synthesize", lambda t, v="af_heart", speed=1.0: b"OggS-fake")
    monkeypatch.setattr(voice, "save_audio", lambda data, ext="ogg": "/media/voice/out.ogg")
    long = "We have many lovely pieces. " * 60
    claude.steps = [lambda m: ("end_turn", [text(long)])]
    voice_in("Tell me everything")
    assert [s.kind for s in outbox.to(CUSTOMER_TG)] == ["voice", "text"]  # too long to speak fully: text follows


def test_telegram_voice_send_failure_falls_back_to_text(claude, outbox, shop, monkeypatch):
    monkeypatch.setattr(voice, "synthesize", lambda t, v="af_heart", speed=1.0: b"OggS-fake")
    monkeypatch.setattr(outbox, "send_voice", lambda *a, **k: None)
    claude.steps = [lambda m: ("end_turn", [text("Yes we do!")])]
    voice_in("Do you have rings?")
    sent = outbox.to(CUSTOMER_TG)
    assert [s.kind for s in sent] == ["text"] and sent[0].text == "Yes we do!"
