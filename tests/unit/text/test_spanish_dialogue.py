"""Spanish dialogue dashes: no stray spaces or commas around speech markers."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("— Voy a la venta, señor —respondió.", "Voy a la venta, señor, respondió."),
        ("Pero —añadió con calma— no hoy.", "Pero, añadió con calma, no hoy."),
        ("Entonces dijo: —Vámonos de aquí.", "Entonces dijo: Vámonos de aquí."),
        ("Dijo: —Vámonos, y luego: —Callad.", "Dijo: Vámonos, y luego: Callad."),
        ("—Ven aquí —dijo ella—, y siéntate.", "Ven aquí, dijo ella, y siéntate."),
        ("—Hola.\n—Hola, ¿cómo estás?", "Hola. Hola, ¿cómo estás?"),
        ("—¡Cállate! —gritó—. ¡No quiero oírte!", "¡Cállate!, gritó. ¡No quiero oírte!"),
    ],
)
def test_spanish_dialogue(raw, expected):
    assert sanitize_for_tts(raw, lang="es") == expected


def test_dialogue_dash_in_the_middle_of_a_line():
    raw = "Llama desde la puerta. -Tomás, eres buen vecino. Al salir me despide."
    assert sanitize_for_tts(raw, lang="es") == "Llama desde la puerta. Tomás, eres buen vecino. Al salir me despide."

