import cv2
import os

from datetime import datetime


# ==========================================
# CONFIGURACOES
# ==========================================

PASTA_PROJETO = os.path.dirname(
    os.path.abspath(__file__)
)

PASTA_VIDEOS = os.path.join(
    PASTA_PROJETO,
    "videos"
)

os.makedirs(
    PASTA_VIDEOS,
    exist_ok=True
)

FPS = 20

camera = None
gravador = None
detector = None

quantidade_rostos = 0


# ==========================================
# CARREGAMENTO DO DETECTOR FACIAL
# ==========================================

def iniciar_detector():

    global detector

    caminho_modelo = os.path.join(
        PASTA_PROJETO,
        "face_detection_yunet_2023mar.onnx"
    )

    if not os.path.exists(caminho_modelo):

        print("ERRO: Modelo YuNet nao encontrado.")
        print("Caminho esperado:", caminho_modelo)

        return False

    detector = cv2.FaceDetectorYN.create(
        caminho_modelo,
        "",
        (320, 320),
        0.6,
        0.3,
        5000
    )

    print("Detector facial iniciado.")

    return True


# ==========================================
# DETECCAO FACIAL
# ==========================================

def contar_rostos(frame):

    global detector

    if detector is None:
        return 0

    altura, largura = frame.shape[:2]

    detector.setInputSize(
        (largura, altura)
    )

    _, rostos = detector.detect(frame)

    if rostos is None:
        return 0

    return len(rostos)


# ==========================================
# INICIO DA GRAVACAO
# ==========================================

def iniciar_gravacao():

    global camera, gravador, quantidade_rostos

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():

        print("Erro ao abrir a camera.")

        return None

    nome_video = datetime.now().strftime(
        "%Y%m%d_%H%M%S.avi"
    )

    caminho_video = os.path.join(
        PASTA_VIDEOS,
        nome_video
    )

    largura = int(
        camera.get(cv2.CAP_PROP_FRAME_WIDTH)
    )

    altura = int(
        camera.get(cv2.CAP_PROP_FRAME_HEIGHT)
    )

    codec = cv2.VideoWriter_fourcc(*"XVID")

    gravador = cv2.VideoWriter(
        caminho_video,
        codec,
        FPS,
        (largura, altura)
    )

    if not gravador.isOpened():

        print("Erro ao iniciar gravacao.")

        camera.release()

        camera = None
        gravador = None

        return None

    quantidade_rostos = 0

    print("Gravacao iniciada:", nome_video)

    return nome_video


# ==========================================
# CAPTURA, GRAVACAO E DETECCAO
# ==========================================

def gravar_frame():

    global camera, gravador, quantidade_rostos

    if camera is None or gravador is None:
        return False

    sucesso, frame = camera.read()

    if not sucesso:
        return False

    # Grava o quadro normalmente
    gravador.write(frame)

    # Analisa o mesmo quadro
    quantidade_rostos = contar_rostos(frame)

    return True


# ==========================================
# ENCERRAMENTO DA GRAVACAO
# ==========================================

def parar_gravacao():

    global camera, gravador

    if gravador is not None:

        gravador.release()
        gravador = None

    if camera is not None:

        camera.release()
        camera = None

    print("Gravacao encerrada.")