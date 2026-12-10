import unittest
from unittest.mock import patch
from bson import ObjectId
import numpy as np

from camera import EstabilizadorAlertas, Vigia, classificar_rosto, normalizar_texto_lcd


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

    def test_does_not_reshuffle_on_alternations_within_five_seconds(self):
        vigia = Vigia(lambda *_: None)
        serial_connection = FakeSerial()
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(True, agora=0.0)
        vigia._atualizar_protecao_maquininha(False, agora=1.0)
        vigia._atualizar_protecao_maquininha(True, agora=2.0)
        vigia._atualizar_protecao_maquininha(False, agora=3.0)
        vigia._atualizar_protecao_maquininha(True, agora=4.9)

        self.assertEqual(
            serial_connection.commands,
            [b"S", b"N", b"P", b"N", b"P"],
        )
        self.assertEqual(vigia.ultimo_embaralhamento, 0.0)

    def test_reshuffles_after_five_seconds_when_spy_is_detected(self):
        vigia = Vigia(lambda *_: None)
        serial_connection = FakeSerial()
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(True, agora=0.0)
        vigia._atualizar_protecao_maquininha(True, agora=2.5)
        vigia._atualizar_protecao_maquininha(False, agora=3.0)
        vigia._atualizar_protecao_maquininha(True, agora=4.0)
        vigia._atualizar_protecao_maquininha(True, agora=5.0)
        vigia._atualizar_protecao_maquininha(True, agora=7.0)
        vigia._atualizar_protecao_maquininha(True, agora=10.0)

        self.assertEqual(
            serial_connection.commands,
            [b"S", b"N", b"P", b"S", b"S"],
        )
        self.assertEqual(vigia.ultimo_embaralhamento, 10.0)

    def test_does_not_reshuffle_after_five_seconds_without_detection(self):
        vigia = Vigia(lambda *_: None)
        serial_connection = FakeSerial()
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(True, agora=0.0)
        vigia._atualizar_protecao_maquininha(False, agora=1.5)
        vigia._atualizar_protecao_maquininha(False, agora=5.5)
        vigia._atualizar_protecao_maquininha(True, agora=6.5)

        self.assertEqual(serial_connection.commands, [b"S", b"N", b"S"])
        self.assertEqual(vigia.ultimo_embaralhamento, 6.5)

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

    def test_pin_from_keypad_sends_welcome_and_error_messages(self):
        def validar_pin(pin):
            if pin == "1234":
                return {"aceito": True, "nome": "João"}
            return {"aceito": False, "mensagem": "ROSTO NAO CONFERE!"}

        vigia = Vigia(lambda *_: None, validar_pin)
        serial_connection = FakeSerial([b"PIN:1234\r\nPIN:1111\r\n"])
        vigia.maquininha = serial_connection

        vigia._atualizar_protecao_maquininha(False)

        self.assertEqual(
            serial_connection.commands,
            [b"BBem-Vindo Joao\n", b"EROSTO NAO CONFERE!\n"],
        )
        self.assertEqual(normalizar_texto_lcd("Bem-Vindo Gênesis"), "Bem-Vindo Genesis")


class FakeRecognizer:
    def __init__(self, embedding_atual):
        self.embedding_atual = list(embedding_atual)

    def extrair_embedding(self, frame, rosto):
        crop = np.zeros((112, 112, 3), dtype=np.uint8)
        return list(self.embedding_atual), crop

    def comparar(self, embedding_cadastrado, embedding_atual, limiar=None):
        alvo = 0.363 if limiar is None else limiar
        v1 = np.asarray(embedding_cadastrado, dtype=np.float32)
        v2 = np.asarray(embedding_atual, dtype=np.float32)
        denom = float(np.linalg.norm(v1) * np.linalg.norm(v2))
        sim = float(np.dot(v1, v2) / denom) if denom > 0 else 0.0
        return sim >= alvo, sim


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find(self, query=None):
        query = query or {}
        return [
            dict(doc)
            for doc in self.docs
            if all(doc.get(k) == v for k, v in query.items())
        ]

    def find_one(self, query):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return dict(doc)
        return None

    def insert_one(self, doc):
        novo = {"_id": ObjectId(), **doc}
        self.docs.append(novo)
        return type("InsertResult", (), {"inserted_id": novo["_id"]})()

    def update_one(self, query, update):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                doc.update(update.get("$set", {}))
                return


class FaceCaptureAndPinMatchTests(unittest.TestCase):
    def test_capture_and_verify_face_from_recent_frame(self):
        reconhecedor = FakeRecognizer([1.0, 0.0, 0.0, 0.0])
        vigia = Vigia(lambda *_: None, reconhecedor_face=reconhecedor)
        quadro = np.zeros((240, 320, 3), dtype=np.uint8)
        rosto_valido = [50, 50, 100, 120, 70, 80, 120, 80, 95, 100, 75, 130, 115, 130, 0.95]

        sem_camera = vigia.capturar_face_usuario(agora=1.0)
        self.assertFalse(sem_camera["sucesso"])

        vigia.registrar_quadro_face(quadro, [rosto_valido], agora=1.0)
        captura = vigia.capturar_face_usuario(agora=1.1)
        self.assertTrue(captura["sucesso"])
        self.assertEqual(captura["embedding"], [1.0, 0.0, 0.0, 0.0])
        self.assertTrue(captura["preview"].startswith("data:image/jpeg;base64,"))

        ok = vigia.verificar_face_usuario([1.0, 0.0, 0.0, 0.0], agora=1.2)
        self.assertTrue(ok["sucesso"])

        reconhecedor.embedding_atual = [0.0, 1.0, 0.0, 0.0]
        divergente = vigia.verificar_face_usuario([1.0, 0.0, 0.0, 0.0], agora=1.2)
        self.assertFalse(divergente["sucesso"])
        self.assertEqual(divergente["motivo"], "rosto_nao_confere")

    def test_registration_and_session_locked_keypad_validation(self):
        import db

        reconhecedor = FakeRecognizer([1.0, 0.0, 0.0, 0.0])
        quadro = np.zeros((240, 320, 3), dtype=np.uint8)
        rosto_valido = [50, 50, 100, 120, 70, 80, 120, 80, 95, 100, 75, 130, 115, 130, 0.95]
        fake_usuarios = FakeCollection([
            {
                "_id": ObjectId(),
                "nome": "Nicolas",
                "pin": "123",
                "ativo": True,
                "face_embedding": [0.0, 1.0, 0.0, 0.0],
            }
        ])
        fake_incidentes = FakeCollection()

        with (
            patch.object(db, "usuarios", fake_usuarios),
            patch.object(db, "incidentes", fake_incidentes),
            patch.object(db.vigia, "_reconhecedor_face", reconhecedor),
        ):
            db._capturas_pendentes.clear()
            db._limpar_evento_maquininha()
            db.vigia._camera_ativa = False
            db.vigia.usuario = None
            db.vigia.registrar_quadro_face(quadro, [rosto_valido], agora=10.0)

            client = db.app.test_client()
            resp_cap = client.post("/capturar-face")
            self.assertEqual(resp_cap.status_code, 200)
            token = resp_cap.get_json()["face_token"]

            resp_user = client.post(
                "/usuarios",
                json={"nome": "Yuri", "pin": "4321", "face_token": token},
            )
            self.assertEqual(resp_user.status_code, 200)
            yuri_doc = next(u for u in fake_usuarios.docs if u["nome"] == "Yuri")
            self.assertEqual(yuri_doc["face_embedding"], [1.0, 0.0, 0.0, 0.0])

            # Sem login ativo no painel, a maquininha exige identificacao previa
            with patch("time.monotonic", return_value=10.1):
                sem_login = db.autenticar_pin_maquininha("4321")
            self.assertEqual(
                sem_login,
                {"aceito": False, "mensagem": "FACA LOGIN PRIMEIRO!"},
            )
            self.assertIsNone(db.vigia.usuario)

            # Yuri se identifica no login do sistema
            resp_login = client.post("/login", json={"pin": "4321"})
            self.assertEqual(resp_login.status_code, 200)
            self.assertEqual(db.vigia.usuario["nome"], "Yuri")

            # Nicolas coloca a propria face + proprio PIN cadastrado ("123") durante a sessao do Yuri:
            # deve ser bloqueado, NAO deve trocar a sessao para Nicolas e deve registrar incidente para Yuri
            reconhecedor.embedding_atual = [0.0, 1.0, 0.0, 0.0]
            with patch("time.monotonic", return_value=10.2):
                tentativa_nicolas = db.autenticar_pin_maquininha("123")
            self.assertEqual(
                tentativa_nicolas,
                {"aceito": False, "mensagem": "ROSTO NAO CONFERE!"},
            )
            self.assertEqual(db.vigia.usuario["nome"], "Yuri")
            self.assertEqual(len(fake_incidentes.docs), 1)
            self.assertEqual(fake_incidentes.docs[0]["tipo"], "rosto_nao_confere")
            self.assertEqual(fake_incidentes.docs[0]["usuario_nome"], "Yuri")

            # Yuri coloca a propria face, mas digita o PIN do Nicolas ("123"): deve falhar como PIN invalido
            reconhecedor.embedding_atual = [1.0, 0.0, 0.0, 0.0]
            with patch("time.monotonic", return_value=10.3):
                pin_outro = db.autenticar_pin_maquininha("123")
            self.assertEqual(
                pin_outro,
                {"aceito": False, "mensagem": "PIN INVALIDO!"},
            )
            self.assertEqual(db.vigia.usuario["nome"], "Yuri")
            self.assertEqual(len(fake_incidentes.docs), 1)

            # Yuri valida seu proprio PIN + sua propria face: sucesso e reinicio do login (sessao limpa)
            with patch("time.monotonic", return_value=10.4):
                aprovado = db.autenticar_pin_maquininha("4321")
            self.assertEqual(
                aprovado,
                {"aceito": True, "nome": "Yuri", "mensagem": "Bem-Vindo Yuri"},
            )
            self.assertIsNone(db.vigia.usuario)
            status_json = client.get("/status").get_json()
            self.assertIsNone(status_json["usuario"])
            self.assertTrue(status_json["evento_maquininha"]["aceito"])
            self.assertEqual(status_json["evento_maquininha"]["nome"], "Yuri")

    def test_automatic_panel_facial_login_selects_matching_user(self):
        import db

        reconhecedor = FakeRecognizer([0.0, 1.0, 0.0, 0.0])
        quadro = np.zeros((240, 320, 3), dtype=np.uint8)
        rosto_frontal = [50, 50, 100, 120, 70, 80, 120, 80, 95, 100, 75, 130, 115, 130, 0.95]
        rosto_lateral = [50, 50, 100, 120, 70, 80, 120, 80, 140, 100, 75, 130, 115, 130, 0.95]
        fake_usuarios = FakeCollection([
            {"_id": ObjectId(), "nome": "Yuri", "pin": "1111", "ativo": True, "face_embedding": [1.0, 0.0, 0.0, 0.0]},
            {"_id": ObjectId(), "nome": "Isabelle", "pin": "2222", "ativo": True, "face_embedding": [0.0, 1.0, 0.0, 0.0]},
        ])

        with (
            patch.object(db, "usuarios", fake_usuarios),
            patch.object(db.vigia, "_reconhecedor_face", reconhecedor),
        ):
            db.vigia.usuario = None
            client = db.app.test_client()

            # Rosto olhando muito para o lado não deve autenticar automaticamente
            db.vigia.registrar_quadro_face(quadro, [rosto_lateral], agora=20.0)
            resp_lado = client.post("/login-facial").get_json()
            self.assertFalse(resp_lado["sucesso"])
            self.assertEqual(resp_lado["motivo"], "olhando_lado")
            self.assertIsNone(db.vigia.usuario)

            # Rosto desconhecido não deve autenticar
            reconhecedor.embedding_atual = [0.0, 0.0, 1.0, 0.0]
            db.vigia.registrar_quadro_face(quadro, [rosto_frontal], agora=21.0)
            resp_desc = client.post("/login-facial").get_json()
            self.assertFalse(resp_desc["sucesso"])
            self.assertEqual(resp_desc["motivo"], "nao_reconhecido")
            self.assertIsNone(db.vigia.usuario)

            # Rosto frontal da Isabelle autentica automaticamente no painel
            reconhecedor.embedding_atual = [0.0, 1.0, 0.0, 0.0]
            db.vigia.registrar_quadro_face(quadro, [rosto_frontal], agora=22.0)
            resp_ok = client.post("/login-facial").get_json()
            self.assertTrue(resp_ok["sucesso"])
            self.assertEqual(resp_ok["origem"], "face")
            self.assertEqual(resp_ok["nome"], "Isabelle")
            self.assertEqual(db.vigia.usuario["nome"], "Isabelle")
            isabelle_id = resp_ok["usuario_id"]

            # Apos encerrar/reiniciar a sessao de Isabelle, ignorar_usuario_id evita relogar Isabelle imediatamente
            db.vigia.usuario = None
            resp_mesma = client.post(
                "/login-facial", json={"ignorar_usuario_id": isabelle_id}
            ).get_json()
            self.assertFalse(resp_mesma["sucesso"])
            self.assertEqual(resp_mesma["motivo"], "aguardando_proximo_usuario")
            self.assertIsNone(db.vigia.usuario)

            # Mas se outro usuario (Yuri) olhar para a camera, entra automaticamente
            reconhecedor.embedding_atual = [1.0, 0.0, 0.0, 0.0]
            db.vigia.registrar_quadro_face(quadro, [rosto_frontal], agora=23.0)
            resp_outro = client.post(
                "/login-facial", json={"ignorar_usuario_id": isabelle_id}
            ).get_json()
            self.assertTrue(resp_outro["sucesso"])
            self.assertEqual(resp_outro["nome"], "Yuri")
            self.assertEqual(db.vigia.usuario["nome"], "Yuri")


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
