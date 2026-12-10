import time
import cv2
from camera import CAMERA_INDEX, EstabilizadorAlertas, classificar_rosto
from YuNetModel import YuNetModel

def main():
    camera = cv2.VideoCapture(CAMERA_INDEX)
    modelo = YuNetModel(threshold=0.6)
    digitar_senha = False 
    estabilizador_alertas = EstabilizadorAlertas()

    if not camera.isOpened():
        print("Erro ao acessar a webcam.")
        camera.release()
        return

    while True:
        sucesso, img = camera.read()
        if not sucesso:
            print("Erro ao capturar imagem da webcam.")
            break

        # Faz a detecção de rostos
        rostos = modelo.detect(img)
        alerta_espiao_critico = False
        alerta_possivel_espiao = False
        espioes = 0
        quantidade_rostos_detectados = len(rostos)

        # Ordena os rostos por tamanho (Área da caixa = largura * altura)
        # O rosto mais próximo da câmera será sempre o índice 0
        if len(rostos) > 0:
            rostos = sorted(rostos, key=lambda r: r[2] * r[3], reverse=True)

        # Desenha as marcações para cada rosto detectado
        for indice, rosto in enumerate(rostos):
            # Extrai a caixa delimitadora (x, y, largura, altura)
            caixa = list(map(int, rosto[:4]))
            largura_rosto = caixa[2]
            altura_rosto = caixa[3]
            
            landmarks = list(map(int, rosto[4:14]))
            
            for i in range(3):
                cv2.circle(img, (landmarks[i*2], landmarks[i*2+1]), 2, (0, 0, 255), -1)

            classificacao, estado = classificar_rosto(indice, rosto)
            if classificacao == "usuario":
                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), (255, 255, 0), 2)  # imagem, ponto inicial, ponto final, cor em RGB, espesura do retângulo preenchido 

                if estado == "Usuario: Olhando para Frente":
                    digitar_senha = True
                    
                cv2.putText(img, estado, (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            
            else:
                if classificacao == "critico":
                    espioes += 1
                    alerta_espiao_critico = True
                    cor = (0, 0, 255) # Vermelho (Alerta Máximo)
                else:
                    espioes += 1
                    alerta_possivel_espiao = True
                    cor = (0, 255, 255) # amarelo (Possível Risco)

                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), cor, 2)
                cv2.putText(img, estado, (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, cor, 2)

        alerta_espiao_critico, alerta_possivel_espiao = estabilizador_alertas.atualizar(
            espioes, alerta_espiao_critico, time.monotonic()
        )

        # Dispara o aviso geral na tela se a flag de espião ficou verdadeira
        if alerta_espiao_critico:
            cv2.putText(img, "ALERTA: ESPIAO NO PIN PAD!", (20, 80), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
        # Se tem gente ao fundo, dá apenas um aviso amarelo
        elif alerta_possivel_espiao:
            cv2.putText(img, "CUIDADO: Pessoa no fundo", (20, 80), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 3)

        cv2.putText(img, f"Rostos detectados: {len(rostos)}", (20, 40), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 0), 2)

        cv2.imshow("PIN Pad Anti-Espiao", img)
        

        # Pressione 'esc' para encerrar
        tecla = cv2.waitKey(1)
        if tecla == 27:
            break
    camera.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()