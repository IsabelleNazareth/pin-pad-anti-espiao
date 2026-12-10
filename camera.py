import base64, cv2, logging, os, time, threading, unicodedata
from datetime import datetime
import serial
from serial.tools import list_ports
from YuNetModel import LIMIAR_LOGIN_FACIAL, SFaceRecognizer, YuNetModel

PASTA = "videos"
CAMERA_INDEX = 1
LOGGER = logging.getLogger(__name__)
SERIAL_RETRY_SECONDS = 5
REEMBARALHAR_SEGUNDOS = 5.0
LARGURA_MINIMA_FACE_USUARIO = 65
JANELA_MEMORIA_FACE_SEGUNDOS = 0.8

CODECS = [("avc1", "mp4"), ("VP80", "webm"), ("mp4v", "mp4")]
FONTE = cv2.FONT_HERSHEY_SIMPLEX


def normalizar_texto_lcd(texto):
    sem_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", str(texto or ""))
        if not unicodedata.combining(c)
    )
    limpo = "".join(c if 32 <= ord(c) <= 126 else " " for c in sem_acentos)
    return " ".join(limpo.split())


def classificar_rosto(indice, rosto):
    largura = int(rosto[2])
    landmarks = list(map(int, rosto[4:10]))
    centro_olhos_x = (landmarks[0] + landmarks[2]) // 2
    desvio_nariz_x = abs(landmarks[4] - centro_olhos_x)

    if indice == 0 and largura > 80:
        if desvio_nariz_x < largura * 0.2:
            return "usuario", "Usuario: Olhando para Frente"
        return "usuario", "Usuario: Olhando para o Lado"

    if desvio_nariz_x < largura * 0.2 and largura > 50:
        return "critico", "ESPIAO: Olhando pro PIN Pad!"
    return "possivel", "Possivel Espiao"


class EstabilizadorAlertas:
    def __init__(self, confirmar_critico=0.25, manter_critico=0.6):
        self.confirmar_critico = confirmar_critico
        self.manter_critico = manter_critico
        self.critico_ativo = False
        self.candidato_desde = None
        self.ultimo_critico = None

    def atualizar(self, espioes, critico_bruto, agora):
        if espioes == 0:
            self.critico_ativo = False
            self.candidato_desde = None
            self.ultimo_critico = None
            return False, False

        if critico_bruto:
            if self.candidato_desde is None:
                self.candidato_desde = agora
            self.ultimo_critico = agora
            if agora - self.candidato_desde >= self.confirmar_critico:
                self.critico_ativo = True
        else:
            self.candidato_desde = None
            if (
                self.critico_ativo
                and agora - self.ultimo_critico >= self.manter_critico
            ):
                self.critico_ativo = False

        return self.critico_ativo, not self.critico_ativo


class Vigia:
    """Dona da webcam: detecta rostos, alimenta o stream e grava clipes de incidente."""

    def __init__(self, ao_gravar, ao_confirmar_pin=None, reconhecedor_face=None):
        self.ao_gravar = ao_gravar
        self.ao_confirmar_pin = ao_confirmar_pin
        self._reconhecedor_face = reconhecedor_face
        self.usuario = None
        self.jpeg = None
        self.porta_maquininha = None
        self.status = {
            "rostos": 0,
            "espioes": 0,
            "alerta": False,
            "gravando": False,
            "maquininha_conectada": False,
            "porta_maquininha": None,
        }
        self.maquininha = None
        self.protecao_ativa = False
        self.ultimo_embaralhamento = None
        self.reembaralhar_segundos = REEMBARALHAR_SEGUNDOS
        self.sincronizacao_serial_pendente = False
        self.proxima_tentativa_serial = 0
        self._buffer_serial = ""
        self._erro_serial_logado = False
        self._lock_face = threading.Lock()
        self._ultimo_quadro_atual = None
        self._rostos_atuais = []
        self._ultimo_quadro_rosto = None
        self._ultimo_rosto_principal = None
        self._ultimo_rosto_em = 0.0
        self._camera_ativa = False
        self._incidente_forcado = None
        self.estabilizador_alertas = EstabilizadorAlertas()
        os.makedirs(PASTA, exist_ok=True)

    def _obter_reconhecedor_face(self):
        if self._reconhecedor_face is None:
            self._reconhecedor_face = SFaceRecognizer()
        return self._reconhecedor_face

    def registrar_quadro_face(self, quadro, rostos, agora=None):
        if agora is None:
            agora = time.monotonic()
        copia_quadro = quadro.copy()
        lista_rostos = [r.copy() if hasattr(r, "copy") else list(r) for r in rostos]
        with self._lock_face:
            self._ultimo_quadro_atual = copia_quadro
            self._rostos_atuais = lista_rostos
            if lista_rostos and int(lista_rostos[0][2]) >= LARGURA_MINIMA_FACE_USUARIO:
                self._ultimo_quadro_rosto = copia_quadro
                self._ultimo_rosto_principal = lista_rostos[0]
                self._ultimo_rosto_em = agora

    def _obter_quadro_e_rosto_recente(self, agora):
        if self._ultimo_quadro_atual is None:
            return None, None, "camera_indisponivel"
        if self._rostos_atuais:
            rosto = self._rostos_atuais[0]
            if int(rosto[2]) >= LARGURA_MINIMA_FACE_USUARIO:
                return self._ultimo_quadro_atual, rosto, "ok"
            return None, None, "rosto_distante"
        if (
            self._ultimo_rosto_principal is not None
            and (agora - self._ultimo_rosto_em) <= JANELA_MEMORIA_FACE_SEGUNDOS
        ):
            return self._ultimo_quadro_rosto, self._ultimo_rosto_principal, "ok"
        return None, None, "sem_rosto"

    def capturar_face_usuario(self, agora=None):
        if agora is None:
            agora = time.monotonic()
        with self._lock_face:
            quadro, rosto, motivo = self._obter_quadro_e_rosto_recente(agora)
            if motivo != "ok":
                mensagens = {
                    "camera_indisponivel": "A câmera ainda está inicializando. Aguarde um instante e tente novamente.",
                    "rosto_distante": "Aproxime-se um pouco mais da câmera do PIN Pad para cadastrar a face.",
                    "sem_rosto": "Nenhum rosto detectado. Posicione seu rosto em frente à câmera do PIN Pad.",
                }
                return {
                    "sucesso": False,
                    "motivo": motivo,
                    "mensagem": mensagens.get(motivo, "Não foi possível capturar o rosto."),
                }
            reconhecedor = self._obter_reconhecedor_face()
            embedding, alinhado = reconhecedor.extrair_embedding(quadro, rosto)

        ok_jpg, buf = cv2.imencode(".jpg", alinhado)
        preview = (
            "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")
            if ok_jpg
            else None
        )
        return {"sucesso": True, "embedding": embedding, "preview": preview}

    def verificar_face_usuario(self, embedding_cadastrado, agora=None):
        if not embedding_cadastrado:
            return {"sucesso": False, "motivo": "sem_face_cadastrada", "similaridade": 0.0}
        if agora is None:
            agora = time.monotonic()
        with self._lock_face:
            quadro, rosto, motivo = self._obter_quadro_e_rosto_recente(agora)
            if motivo != "ok":
                return {"sucesso": False, "motivo": motivo, "similaridade": 0.0}
            reconhecedor = self._obter_reconhecedor_face()
            embedding_atual, _ = reconhecedor.extrair_embedding(quadro, rosto)
            aprovado, similaridade = reconhecedor.comparar(
                embedding_cadastrado, embedding_atual
            )
        return {
            "sucesso": bool(aprovado),
            "motivo": "ok" if aprovado else "rosto_nao_confere",
            "similaridade": similaridade,
        }

    def identificar_usuario_por_face(self, candidatos, limiar=LIMIAR_LOGIN_FACIAL):
        lista_candidatos = [u for u in candidatos if u.get("face_embedding")]
        if not lista_candidatos:
            return {
                "sucesso": False,
                "motivo": "nenhum_usuario_com_face",
                "similaridade": 0.0,
            }

        with self._lock_face:
            if self._ultimo_quadro_atual is None:
                return {
                    "sucesso": False,
                    "motivo": "camera_indisponivel",
                    "similaridade": 0.0,
                }
            if not self._rostos_atuais:
                return {"sucesso": False, "motivo": "sem_rosto", "similaridade": 0.0}

            rosto = self._rostos_atuais[0]
            largura = int(rosto[2])
            if largura < LARGURA_MINIMA_FACE_USUARIO:
                return {"sucesso": False, "motivo": "rosto_distante", "similaridade": 0.0}

            landmarks = list(map(int, rosto[4:10]))
            centro_olhos_x = (landmarks[0] + landmarks[2]) // 2
            desvio_nariz_x = abs(landmarks[4] - centro_olhos_x)
            if desvio_nariz_x >= largura * 0.30:
                return {"sucesso": False, "motivo": "olhando_lado", "similaridade": 0.0}

            reconhecedor = self._obter_reconhecedor_face()
            embedding_atual, _ = reconhecedor.extrair_embedding(
                self._ultimo_quadro_atual, rosto
            )

            melhor_usuario = None
            melhor_similaridade = -1.0
            for candidato in lista_candidatos:
                _, similaridade = reconhecedor.comparar(
                    candidato["face_embedding"], embedding_atual, limiar=limiar
                )
                if similaridade > melhor_similaridade:
                    melhor_similaridade = similaridade
                    melhor_usuario = candidato

        if melhor_usuario is not None and melhor_similaridade >= limiar:
            return {
                "sucesso": True,
                "motivo": "ok",
                "usuario": melhor_usuario,
                "similaridade": melhor_similaridade,
            }
        return {
            "sucesso": False,
            "motivo": "nao_reconhecido",
            "similaridade": max(0.0, melhor_similaridade),
        }

    def _notificar_gravacao(self, usuario_id, nome_arquivo, tipo="espiao"):
        if tipo == "espiao":
            self.ao_gravar(usuario_id, nome_arquivo)
            return
        try:
            self.ao_gravar(usuario_id, nome_arquivo, tipo)
        except TypeError:
            self.ao_gravar(usuario_id, nome_arquivo)

    def solicitar_incidente(self, usuario_id, tipo="rosto_nao_confere", duracao=4.0):
        if not self._camera_ativa:
            self._notificar_gravacao(usuario_id, None, tipo)
            return
        self._incidente_forcado = {
            "usuario_id": usuario_id,
            "tipo": tipo,
            "ate": time.time() + duracao,
        }

    def iniciar(self):
        self.maquininha = self._abrir_maquininha()
        self.ultimo_embaralhamento = None
        self.sincronizacao_serial_pendente = self.maquininha is not None
        self.proxima_tentativa_serial = time.monotonic() + SERIAL_RETRY_SECONDS
        threading.Thread(target=self._loop, daemon=True).start()

    def _abrir_maquininha(self):
        porta = os.getenv("PINPAD_SERIAL_PORT")
        if not porta:
            dispositivos = [
                item for item in list_ports.comports()
                if item.vid is not None
            ]
            if len(dispositivos) > 1:
                candidatos = [
                    item for item in dispositivos
                    if item.vid in {0x2341, 0x2A03, 0x1A86, 0x10C4, 0x0403}
                    or any(
                        termo in (item.description or "").lower()
                        for termo in ("arduino", "ch340", "cp210", "usb-serial")
                    )
                ]
                if len(candidatos) == 1:
                    dispositivos = candidatos

            if len(dispositivos) == 0:
                if not self._erro_serial_logado:
                    LOGGER.warning(
                        "Nenhum Arduino detectado via USB. Conecte o cabo USB da maquininha."
                    )
                    self._erro_serial_logado = True
                return None

            if len(dispositivos) > 1:
                if not self._erro_serial_logado:
                    LOGGER.error(
                        "Mais de uma porta serial USB encontrada (%s). "
                        "Configure PINPAD_SERIAL_PORT com a porta COM da maquininha.",
                        ", ".join(item.device for item in dispositivos),
                    )
                    self._erro_serial_logado = True
                return None

            porta = dispositivos[0].device

        try:
            conexao = serial.Serial(porta, 9600, timeout=0, write_timeout=1)
        except serial.SerialException as erro:
            if not self._erro_serial_logado:
                LOGGER.error("Não foi possível abrir a maquininha em %s: %s", porta, erro)
                self._erro_serial_logado = True
            return None

        time.sleep(2)
        conexao.reset_input_buffer()
        self.porta_maquininha = porta
        self._buffer_serial = ""
        self._erro_serial_logado = False
        LOGGER.info("Maquininha conectada na porta %s.", porta)
        return conexao

    def _responder_validacao_pin(self, resultado):
        if isinstance(resultado, dict):
            aceito = bool(resultado.get("aceito"))
            mensagem = resultado.get("mensagem")
            if aceito and not mensagem and resultado.get("nome"):
                mensagem = f"Bem-Vindo {resultado['nome']}"
            if mensagem:
                texto = normalizar_texto_lcd(mensagem)
                prefixo = "B" if aceito else "E"
                self.maquininha.write(f"{prefixo}{texto}\n".encode("ascii"))
                return
            self.maquininha.write(b"O" if aceito else b"X")
            return

        self.maquininha.write(b"O" if bool(resultado) else b"X")

    def _processar_entrada_maquininha(self, dados):
        if not dados:
            return
        self._buffer_serial += dados.decode("utf-8", errors="ignore")
        while "\n" in self._buffer_serial:
            linha, self._buffer_serial = self._buffer_serial.split("\n", 1)
            linha = linha.strip()
            if linha.startswith("PIN:"):
                pin = linha[4:].strip()
                if pin and self.ao_confirmar_pin is not None:
                    resultado = self.ao_confirmar_pin(pin)
                    self._responder_validacao_pin(resultado)

    def _atualizar_protecao_maquininha(self, espiao_detectado, agora=None):
        if agora is None:
            agora = time.monotonic()

        if self.maquininha is None:
            if agora < self.proxima_tentativa_serial:
                return
            self.maquininha = self._abrir_maquininha()
            self.proxima_tentativa_serial = agora + SERIAL_RETRY_SECONDS
            if self.maquininha is None:
                return
            self.ultimo_embaralhamento = None
            self.sincronizacao_serial_pendente = True

        comando = None
        embaralhar = False
        if espiao_detectado:
            pode_embaralhar = (
                self.ultimo_embaralhamento is None
                or (agora - self.ultimo_embaralhamento) >= self.reembaralhar_segundos
            )
            if pode_embaralhar:
                comando = b"S"
                embaralhar = True
            elif self.sincronizacao_serial_pendente or not self.protecao_ativa:
                comando = b"P"
        elif self.sincronizacao_serial_pendente or self.protecao_ativa:
            comando = b"N"

        try:
            dados = self.maquininha.read_all()
            if dados:
                self._processar_entrada_maquininha(dados)
            if comando is not None:
                self.maquininha.write(comando)
        except serial.SerialException:
            LOGGER.exception("Falha na comunicação serial com a maquininha.")
            self.maquininha.close()
            self.maquininha = None
            self.porta_maquininha = None
            self._buffer_serial = ""
            self.ultimo_embaralhamento = None
            self.sincronizacao_serial_pendente = True
            self.proxima_tentativa_serial = agora + SERIAL_RETRY_SECONDS
            return

        if embaralhar:
            self.ultimo_embaralhamento = agora
        self.protecao_ativa = espiao_detectado
        self.sincronizacao_serial_pendente = False

    def _abrir_writer(self, w, h):
        agora_dt = datetime.now()
        base = agora_dt.strftime("incidente_%Y%m%d_%H%M%S")
        for fourcc, ext in CODECS:
            nome = f"{base}.{ext}"
            caminho = os.path.join(PASTA, nome)
            if os.path.exists(caminho):
                nome = f"{base}_{agora_dt.strftime('%f')[:3]}.{ext}"
                caminho = os.path.join(PASTA, nome)
            wr = cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*fourcc), 20, (w, h))
            if wr.isOpened():
                return wr, nome
        return None, None

    def _loop(self):
        cam = cv2.VideoCapture(CAMERA_INDEX)
        modelo = YuNetModel(threshold=0.6)
        writer = nome = dono_id = None
        tipo_gravacao = "espiao"
        inicio = ultimo_alerta = 0
        while True:
            ok, img = cam.read()
            if not ok:
                time.sleep(0.5)
                continue

            self._camera_ativa = True
            agora = time.time()
            agora_monotonic = time.monotonic()
            rostos = sorted(modelo.detect(img), key=lambda r: r[2] * r[3], reverse=True)
            self.registrar_quadro_face(img, rostos, agora_monotonic)

            alerta_espiao_critico = False
            alerta_possivel_espiao = False
            espioes = 0
            for i, r in enumerate(rostos):
                x, y, w, h = map(int, r[:4])
                landmarks = list(map(int, r[4:10]))
                for j in range(0, 6, 2):
                    cv2.circle(img, (landmarks[j], landmarks[j + 1]), 2, (0, 0, 255), -1)

                classificacao, estado = classificar_rosto(i, r)
                if classificacao == "usuario":
                    cor = (255, 255, 0)
                    cor_texto = (0, 255, 0)
                elif classificacao == "critico":
                    espioes += 1
                    alerta_espiao_critico = True
                    cor = (0, 0, 255)
                    cor_texto = cor
                else:
                    espioes += 1
                    alerta_possivel_espiao = True
                    cor = (0, 255, 255)
                    cor_texto = cor

                cv2.rectangle(img, (x, y), (x + w, y + h), cor, 2)
                cv2.putText(img, estado, (x, y - 10), FONTE, 0.5, cor_texto, 2)

            alerta_espiao_critico, alerta_possivel_espiao = self.estabilizador_alertas.atualizar(
                espioes, alerta_espiao_critico, agora_monotonic
            )
            alerta = alerta_espiao_critico or alerta_possivel_espiao
            self._atualizar_protecao_maquininha(alerta, agora_monotonic)
            if alerta:
                ultimo_alerta = agora

            incidente_forcado = self._incidente_forcado
            forcado_ativo = incidente_forcado is not None and agora <= incidente_forcado["ate"]
            if incidente_forcado is not None and not forcado_ativo:
                self._incidente_forcado = None

            usuario_atual = self.usuario
            if forcado_ativo:
                ultimo_alerta = agora
                if writer is not None and dono_id != incidente_forcado["usuario_id"]:
                    writer.release()
                    self._notificar_gravacao(dono_id, nome, tipo_gravacao)
                    writer = None
                if writer is None:
                    writer, nome = self._abrir_writer(img.shape[1], img.shape[0])
                    if writer is not None:
                        inicio = agora
                        dono_id = incidente_forcado["usuario_id"]
                        tipo_gravacao = incidente_forcado["tipo"]
                    else:
                        self._notificar_gravacao(
                            incidente_forcado["usuario_id"], None, incidente_forcado["tipo"]
                        )
                        self._incidente_forcado = None
                        forcado_ativo = False
            elif writer is None and alerta and usuario_atual:
                writer, nome = self._abrir_writer(img.shape[1], img.shape[0])
                if writer is not None:
                    inicio = agora
                    dono_id = usuario_atual["usuario_id"]
                    tipo_gravacao = "espiao"

            if forcado_ativo:
                cv2.putText(
                    img, "ALERTA: ROSTO NAO CONFERE!", (20, 120), FONTE, 0.9, (0, 0, 255), 3
                )

            if alerta_espiao_critico:
                cv2.putText(img, "ALERTA: ESPIAO NO PIN PAD!", (20, 80), FONTE, 1, (0, 0, 255), 3)
            elif alerta_possivel_espiao:
                cv2.putText(img, "CUIDADO: Pessoa no fundo", (20, 80), FONTE, 1, (0, 255, 255), 3)

            cv2.putText(img, f"Rostos detectados: {len(rostos)}", (20, 40), FONTE, 0.8, (255, 0, 0), 2)
            if writer is not None:
                cv2.putText(img, "REC", (img.shape[1] - 80, 40), FONTE, 0.9, (0, 0, 255), 2)
                writer.write(img)
                if agora - ultimo_alerta > 2 or agora - inicio > 20:
                    writer.release()
                    self._notificar_gravacao(dono_id, nome, tipo_gravacao)
                    writer = None

            self.status = {
                "rostos": len(rostos),
                "espioes": espioes,
                "alerta": alerta or forcado_ativo,
                "gravando": writer is not None,
                "maquininha_conectada": self.maquininha is not None,
                "porta_maquininha": self.porta_maquininha,
            }
            self.jpeg = cv2.imencode(".jpg", img)[1].tobytes()
