import cv2

from camera import iniciar_detector, contar_rostos


# Inicializa o detector facial
if iniciar_detector():

    camera = cv2.VideoCapture(0)

    if not camera.isOpened():

        print("Erro ao abrir webcam.")

    else:

        print("Teste iniciado.")
        print("Pressione ESC para encerrar.")

        while True:

            sucesso, frame = camera.read()

            if not sucesso:
                break

            quantidade = contar_rostos(frame)

            # Mostra a quantidade detectada
            cv2.putText(
                frame,
                f"Rostos: {quantidade}",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2
            )

            cv2.imshow(
                "Teste de deteccao facial",
                frame
            )

            if cv2.waitKey(1) & 0xFF == 27:
                break

        camera.release()
        cv2.destroyAllWindows()
        