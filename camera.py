import cv2, logging, os, time, threading
from datetime import datetime
import serial
from serial.tools import list_ports
from YuNetModel import YuNetModel

PASTA = "videos"
CAMERA_INDEX = 1
LOGGER = logging.getLogger(__name__)
SERIAL_RETRY_SECONDS = 5

CODECS = [("avc1", "mp4"), ("VP80", "webm"), ("mp4v", "mp4")]
FONTE = cv2.FONT_HERSHEY_SIMPLEX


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

    def __init__(self, ao_gravar, ao_confirmar_pin=None):
        self.ao_gravar = ao_gravar
        self.ao_confirmar_pin = ao_confirmar_pin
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
        self.sincronizacao_serial_pendente = False
        self.proxima_tentativa_serial = 0
        self._buffer_serial = ""
        self._erro_serial_logado = False
        self.estabilizador_alertas = EstabilizadorAlertas()
        os.makedirs(PASTA, exist_ok=True)

    def iniciar(self):
        self.maquininha = self._abrir_maquininha()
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
                    aceito = bool(self.ao_confirmar_pin(pin))
                    self.maquininha.write(b"O" if aceito else b"X")

    def _atualizar_protecao_maquininha(self, espiao_detectado):
        if self.maquininha is None:
            agora = time.monotonic()
            if agora < self.proxima_tentativa_serial:
                return
            self.maquininha = self._abrir_maquininha()
            self.proxima_tentativa_serial = time.monotonic() + SERIAL_RETRY_SECONDS
            if self.maquininha is None:
                return
            self.sincronizacao_serial_pendente = True

        try:
            dados = self.maquininha.read_all()
            if dados:
                self._processar_entrada_maquininha(dados)
            if self.sincronizacao_serial_pendente or espiao_detectado != self.protecao_ativa:
                self.maquininha.write(b"S" if espiao_detectado else b"N")
        except serial.SerialException:
            LOGGER.exception("Falha na comunicação serial com a maquininha.")
            self.maquininha.close()
            self.maquininha = None
            self.porta_maquininha = None
            self._buffer_serial = ""
            self.sincronizacao_serial_pendente = True
            self.proxima_tentativa_serial = time.monotonic() + SERIAL_RETRY_SECONDS
            return

        self.protecao_ativa = espiao_detectado
        self.sincronizacao_serial_pendente = False

    def _abrir_writer(self, w, h):
        base = datetime.now().strftime("incidente_%Y%m%d_%H%M%S")
        for fourcc, ext in CODECS:
            nome = f"{base}.{ext}"
            wr = cv2.VideoWriter(os.path.join(PASTA, nome), cv2.VideoWriter_fourcc(*fourcc), 20, (w, h))
            if wr.isOpened():
                return wr, nome
        return None, None

    def _loop(self):
        cam = cv2.VideoCapture(CAMERA_INDEX)
        modelo = YuNetModel(threshold=0.6)
        writer = nome = dono = None
        inicio = ultimo_alerta = 0
        while True:
            ok, img = cam.read()
            if not ok:
                time.sleep(0.5)
                continue
           
            rostos = sorted(modelo.detect(img), key=lambda r: r[2] * r[3], reverse=True)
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

            agora = time.time()
            alerta_espiao_critico, alerta_possivel_espiao = self.estabilizador_alertas.atualizar(
                espioes, alerta_espiao_critico, time.monotonic()
            )
            alerta = alerta_espiao_critico or alerta_possivel_espiao
            self._atualizar_protecao_maquininha(espioes > 0)
            if alerta:
                ultimo_alerta = agora
            if writer is None and alerta and self.usuario:
                writer, nome = self._abrir_writer(img.shape[1], img.shape[0])
                inicio, dono = agora, self.usuario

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
                    self.ao_gravar(dono["usuario_id"], nome)
                    writer = None

            self.status = {
                "rostos": len(rostos),
                "espioes": espioes,
                "alerta": alerta,
                "gravando": writer is not None,
                "maquininha_conectada": self.maquininha is not None,
                "porta_maquininha": self.porta_maquininha,
            }
            self.jpeg = cv2.imencode(".jpg", img)[1].tobytes()
