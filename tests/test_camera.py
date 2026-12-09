import unittest

from camera import EstabilizadorAlertas, Vigia, classificar_rosto


class FakeSerial:
    def __init__(self, incoming=None):
        self.commands = []
        self._incoming = list(incoming or [])

    def read_all(self):
        if self._incoming:
            return self._incoming.pop(0)
        return b""

    def write(self, command):
        self.commands.append(command)


class KeypadProtectionTests(unittest.TestCase):
    def test_sends_commands_only_when_spy_presence_changes(self):
        vigia = Vigia(lambda *_: None)
        serial_connection = FakeSerial()
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(False)
        vigia._atualizar_protecao_maquininha(True)
        vigia._atualizar_protecao_maquininha(True)
        vigia._atualizar_protecao_maquininha(False)
        vigia._atualizar_protecao_maquininha(False)

        self.assertEqual(serial_connection.commands, [b"S", b"N"])
        self.assertFalse(vigia.protecao_ativa)

    def test_reconnect_resends_current_protection_state(self):
        vigia = Vigia(lambda *_: None)
        serial_connection = FakeSerial()
        vigia._abrir_maquininha = lambda: serial_connection

        vigia._atualizar_protecao_maquininha(True)

        self.assertIs(vigia.maquininha, serial_connection)
        self.assertEqual(serial_connection.commands, [b"S"])
        self.assertTrue(vigia.protecao_ativa)

    def test_pin_from_keypad_authenticates_and_sends_feedback(self):
        recebidos = []

        def validar_pin(pin):
            recebidos.append(pin)
            return pin == "123456"

        vigia = Vigia(lambda *_: None, validar_pin)
        serial_connection = FakeSerial([
            b"Botao E (Confirmar): 123456\r\nPIN:123",
            b"456\r\nPIN:9999\r\n",
        ])
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(False)
        vigia._atualizar_protecao_maquininha(False)

        self.assertEqual(recebidos, ["123456", "9999"])
        self.assertEqual(serial_connection.commands, [b"O", b"X"])


class FaceClassificationTests(unittest.TestCase):
    def test_primary_face_is_user_and_direction_is_reported(self):
        frontal = [0, 0, 100, 100, 30, 30, 70, 30, 50, 40]
        lateral = [0, 0, 100, 100, 30, 30, 70, 30, 80, 40]

        self.assertEqual(classificar_rosto(0, frontal), ("usuario", "Usuario: Olhando para Frente"))
        self.assertEqual(classificar_rosto(0, lateral), ("usuario", "Usuario: Olhando para o Lado"))

    def test_non_primary_face_is_critical_or_possible_by_gaze_and_size(self):
        frontal = [0, 0, 60, 60, 30, 30, 70, 30, 50, 40]
        looking_away = [0, 0, 100, 100, 30, 30, 70, 30, 80, 40]
        too_small_for_critical = [0, 0, 50, 50, 30, 30, 70, 30, 50, 40]

        self.assertEqual(classificar_rosto(1, frontal)[0], "critico")
        self.assertEqual(classificar_rosto(1, looking_away)[0], "possivel")
        self.assertEqual(classificar_rosto(1, too_small_for_critical)[0], "possivel")


class AlertStabilityTests(unittest.TestCase):
    def test_critical_alert_requires_confirmation_and_holds_before_downgrade(self):
        stabilizer = EstabilizadorAlertas(confirmar_critico=0.25, manter_critico=0.6)

        self.assertEqual(stabilizer.atualizar(1, True, 0.0), (False, True))
        self.assertEqual(stabilizer.atualizar(1, True, 0.2), (False, True))
        self.assertEqual(stabilizer.atualizar(1, True, 0.3), (True, False))
        self.assertEqual(stabilizer.atualizar(1, False, 0.8), (True, False))
        self.assertEqual(stabilizer.atualizar(1, False, 0.91), (False, True))
        self.assertEqual(stabilizer.atualizar(0, False, 1.0), (False, False))


if __name__ == "__main__":
    unittest.main()
