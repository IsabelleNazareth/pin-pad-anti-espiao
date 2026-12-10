import os
import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_YUNET_MODEL = os.path.join(BASE_DIR, "face_detection_yunet_2023mar.onnx")
DEFAULT_SFACE_MODEL = os.path.join(BASE_DIR, "face_recognition_sface_2021dec_int8.onnx")
LIMIAR_COSENO_FACE = 0.363
LIMIAR_LOGIN_FACIAL = 0.40


class YuNetModel:
    def __init__(self, model_path=DEFAULT_YUNET_MODEL, threshold=0.6):
        # Inicializa o modelo
        self.model = cv2.FaceDetectorYN.create(
            model_path,   # Caminho do modelo
            "",           # Config (vazio)
            [320, 320],   # Tamanho de entrada inicial
            threshold,    # Score threshold
            0.3,          # NMS threshold
            5000          # Top K
        )

    def detect(self, frame):
        # Atualiza o tamanho de entrada do modelo para bater com a resolução da câmera
        height, width, _ = frame.shape
        self.model.setInputSize([width, height])

        # Executa a detecção no frame
        _, faces = self.model.detect(frame)
        return faces if faces is not None else []


class SFaceRecognizer:
    def __init__(self, model_path=DEFAULT_SFACE_MODEL, limiar_coseno=LIMIAR_COSENO_FACE):
        self.limiar_coseno = limiar_coseno
        self.model = cv2.FaceRecognizerSF.create(model_path, "")

    def extrair_embedding(self, frame, rosto):
        rosto_arr = np.asarray(rosto, dtype=np.float32)
        alinhado = self.model.alignCrop(frame, rosto_arr)
        vetor = self.model.feature(alinhado)
        return vetor.flatten().astype(float).tolist(), alinhado

    def comparar(self, embedding_cadastrado, embedding_atual, limiar=None):
        alvo = self.limiar_coseno if limiar is None else limiar
        v1 = np.asarray(embedding_cadastrado, dtype=np.float32).reshape(1, -1)
        v2 = np.asarray(embedding_atual, dtype=np.float32).reshape(1, -1)
        similaridade = float(self.model.match(v1, v2, cv2.FaceRecognizerSF_FR_COSINE))
        return similaridade >= alvo, similaridade
