import cv2, os, time, threading
from datetime import datetime
from YuNetModel import YuNetModel

PASTA = "videos"
# o navegador só toca H.264 (avc1) ou VP8 (webm); mp4v é o último recurso
CODECS = [("avc1", "mp4"), ("VP80", "webm"), ("mp4v", "mp4")]
FONTE = cv2.FONT_HERSHEY_SIMPLEX


class Vigia:
    """Dona da webcam: detecta rostos, alimenta o stream e grava clipes de incidente."""

    def __init__(self, ao_gravar):
        self.ao_gravar = ao_gravar  # callback(usuario_id, arquivo)
        self.usuario = None         # {"usuario_id": ..., "nome": ...} após o login
        self.jpeg = None
        self.status = {"rostos": 0, "alerta": False, "gravando": False}
        os.makedirs(PASTA, exist_ok=True)

    def iniciar(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _abrir_writer(self, w, h):
        base = datetime.now().strftime("incidente_%Y%m%d_%H%M%S")
        for fourcc, ext in CODECS:
            nome = f"{base}.{ext}"
            wr = cv2.VideoWriter(os.path.join(PASTA, nome), cv2.VideoWriter_fourcc(*fourcc), 20, (w, h))
            if wr.isOpened():
                return wr, nome
        return None, None

    def _loop(self):
        cam = cv2.VideoCapture(0)
        modelo = YuNetModel(threshold=0.6)
        writer = nome = dono = None
        inicio = ultimo_alerta = 0
        while True:
            ok, img = cam.read()
            if not ok:
                time.sleep(0.5)
                continue
            # mesma regra do main.py: o maior rosto é o usuário; os demais (ou um rosto pequeno) são espiões
            rostos = sorted(modelo.detect(img), key=lambda r: r[2] * r[3], reverse=True)
            alerta = False
            for i, r in enumerate(rostos):
                x, y, w, h = map(int, r[:4])
                usuario = i == 0 and w > 80
                alerta = alerta or not usuario
                cor = (255, 160, 0) if usuario else (0, 0, 255)
                cv2.rectangle(img, (x, y), (x + w, y + h), cor, 2)
                cv2.putText(img, "Usuario" if usuario else "ESPIAO", (x, y - 10), FONTE, 0.5, cor, 2)

            agora = time.time()
            if alerta:
                ultimo_alerta = agora
            if writer is None and alerta and self.usuario:
                writer, nome = self._abrir_writer(img.shape[1], img.shape[0])
                inicio, dono = agora, self.usuario
            if writer is not None:
                cv2.putText(img, "REC", (20, 40), FONTE, 0.9, (0, 0, 255), 2)
                writer.write(img)
                if agora - ultimo_alerta > 2 or agora - inicio > 20:  # fecha 2 s sem alerta ou no máx. 20 s
                    writer.release()
                    self.ao_gravar(dono["usuario_id"], nome)
                    writer = None

            self.status = {"rostos": len(rostos), "alerta": alerta, "gravando": writer is not None}
            self.jpeg = cv2.imencode(".jpg", img)[1].tobytes()
