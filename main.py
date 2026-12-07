import cv2
from YuNetModel import YuNetModel

def main():
    # Inicializa a câmera 0 (padrão do Windows) e carrega o modelo
    camera = cv2.VideoCapture(0)
    modelo = YuNetModel(threshold=0.6)
    digitar_senha = False 

    if not camera.isOpened():
        print("Erro ao acessar a webcam.")
        return

    while True:
        sucesso, img = camera.read()
        if not sucesso:
            break

        # Faz a detecção de rostos
        rostos = modelo.detect(img)
        alerta_espiao_critico = False
        alerta_possivel_espiao = False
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
            
            # Extrai os 3 landmarks: Olho Dir, Olho Esq, Nariz
            landmarks = list(map(int, rosto[4:14]))
            olho_dir_x, olho_dir_y = landmarks[0], landmarks[1]
            olho_esq_x, olho_esq_y = landmarks[2], landmarks[3]
            nariz_x, nariz_y = landmarks[4], landmarks[5]

            #Eixo X: Centro dos olhos para saber se o rosto está virado
            centro_olhos_x = (olho_dir_x + olho_esq_x) // 2
            desvio_nariz_x = abs(nariz_x - centro_olhos_x)
            
            for i in range(3):
                cv2.circle(img, (landmarks[i*2], landmarks[i*2+1]), 2, (0, 0, 255), -1)

            if indice == 0 and largura_rosto > 80:
                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), (255, 255, 0), 2)  # imagem, ponto inicial, ponto final, cor em RGB, espesura do retângulo preenchido 

                if desvio_nariz_x < (largura_rosto * 0.2):
                    estado_usuario = "Usuario: Olhando para Frente"
                    digitar_senha = True
                else:
                    estado_usuario = "Usuario: Olhando para o Lado"
                    
                cv2.putText(img, estado_usuario, (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            
            # Qualquer outro rosto no fundo, ou rostos muito pequenos, são potenciais espiões
            else:
                # Se a pessoa ao fundo também olhar para cÂmera e se aproximar, é um espião!
                if desvio_nariz_x < (largura_rosto * 0.2) and largura_rosto > 50:
                    alerta_espiao_critico = True
                    cor = (0, 0, 255) # Vermelho (Alerta Máximo)
                    estado_espiao = "ESPIAO: Olhando pro PIN Pad!"
                else:
                    alerta_possivel_espiao = True
                    cor = (0, 255, 255) # amarelo (Possível Risco)
                    estado_espiao = "Possivel Espiao"

                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), cor, 2)
                cv2.putText(img, estado_espiao, (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, cor, 2)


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