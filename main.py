import cv2
from YuNetModel import YuNetModel

def main():
    # Inicializa a câmera 0 (padrão do Windows) e carrega o modelo
    camera = cv2.VideoCapture(0)
    modelo = YuNetModel(threshold=0.6)

    if not camera.isOpened():
        print("Erro ao acessar a webcam.")
        return

    while True:
        sucesso, img = camera.read()
        if not sucesso:
            break

        # Faz a detecção de rostos
        rostos = modelo.detect(img)
        alerta_espiao = False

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
            # Eixo Y: Distância vertical do nariz para a linha dos olhos
            centro_olhos_y = (olho_dir_y + olho_esq_y) // 2
            distancia_nariz_y = nariz_y - centro_olhos_y
            
            # for i in range(3):
            #     cv2.circle(img, (landmarks[i*2], landmarks[i*2+1]), 2, (0, 0, 255), -1)

            if indice == 0 and largura_rosto > 80:
                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), (255, 255, 0), 2)  # imagem, ponto inicial, ponto final, cor em RGB, espesura do retângulo preenchido 

                if desvio_nariz_x > (largura_rosto * 0.20):
                    estado = "Usuario: Rosto Virado"
                elif distancia_nariz_y < (altura_rosto * 0.18):
                    estado = "Usuario: Olhando pro PIN Pad" # É permitido para o usuário
                else:
                    estado = "Usuario: Olhando pra Frente"
                    
                cv2.putText(img, estado, (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)
            
            # Qualquer outro rosto no fundo, ou rostos muito pequenos, são potenciais espiões
            else:
                alerta_espiao = True
                cv2.rectangle(img, (caixa[0], caixa[1]), (caixa[0] + largura_rosto, caixa[1] + altura_rosto), (0, 0, 255), 2)
                cv2.putText(img, "ESPIAO DETECTADO!", (caixa[0], caixa[1] - 10), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)


        # Dispara o aviso geral na tela se a flag de espião ficou verdadeira
        if alerta_espiao:
            cv2.putText(img, "ALERTA: OMISSAO DE PRIVACIDADE!", (20, 80), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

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