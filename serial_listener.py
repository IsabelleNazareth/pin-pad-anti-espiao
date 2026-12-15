import serial
import time

from datetime import datetime
from pymongo import MongoClient

import camera

from camera import (
    iniciar_gravacao,
    gravar_frame,
    parar_gravacao,
    iniciar_detector
)


# ==========================================
# CONEXAO COM O MONGODB
# ==========================================

cliente = MongoClient(
    "localhost",
    27017
)

banco = cliente["pinpad"]

usuarios = banco["usuarios"]
transacoes = banco["transacoes"]


# ==========================================
# CONEXAO COM O ARDUINO
# ==========================================

porta_serial = serial.Serial(
    port="COM5",
    baudrate=9600,
    timeout=0
)


# ==========================================
# VARIAVEIS DE CONTROLE
# ==========================================

gravando = False

inicio_gravacao = 0

proximo_quadro = 0

TEMPO_MAXIMO = 60

FPS = 20

INTERVALO_QUADRO = 1 / FPS

transacao_id_atual = None

nome_video_atual = None

buffer_serial = ""

usuario_atual = None

# Indica se o usuario esta digitando a senha
operacao_ativa = False

# Indica se ja houve risco durante a sessao
risco_detectado = False

# Conta deteccoes consecutivas de multiplos rostos
contador_risco = 0

# Evita embaralhamentos repetidos
alerta_enviado = False

# ==========================================
# FUNCAO PARA ENCERRAR A GRAVACAO
# ==========================================

def finalizar_gravacao():

    global gravando
    global transacao_id_atual
    global nome_video_atual
    global usuario_atual
    global operacao_ativa
    global risco_detectado
    global contador_risco
    global alerta_enviado
    

    if not gravando:
        return

    parar_gravacao()

    gravando = False

    # Registra o video na transacao existente.
    # A classificacao sera feita posteriormente,
    # quando integrarmos a deteccao facial.
    
    if risco_detectado:
        tipo_evento = "observador_detectado"
    else:
        tipo_evento = "acesso_normal"

    if transacao_id_atual is not None:

        transacoes.update_one(
            {
                "_id": transacao_id_atual
            },
            {
                "$set": {
                    "video": nome_video_atual,
                    "status": "finalizada",
                    "tipo_evento": tipo_evento
                }
            }
        )

        print(
            "Video associado a transacao:",
            transacao_id_atual
        )
    
    operacao_ativa = False
    risco_detectado = False
    contador_risco = 0
    alerta_enviado = False
    transacao_id_atual = None
    nome_video_atual = None
    usuario_atual = None

    print("Gravacao finalizada.")


# ==========================================
# LOOP PRINCIPAL
# ==========================================

detector_pronto = iniciar_detector()

if not detector_pronto:
    print("ERRO: Detector facial indisponivel.")
    raise SystemExit(1)

try:

    print("Aguardando mensagens do Arduino...")

    while True:

        agora = time.monotonic()

        # ----------------------------------
        # CONTROLE DA GRAVACAO
        # ----------------------------------

        if gravando:

            tempo_decorrido = agora - inicio_gravacao

            # Encerra automaticamente
            # apos 60 segundos.

            if tempo_decorrido >= TEMPO_MAXIMO:

                print(
                    "Limite de 60 segundos atingido."
                )

                finalizar_gravacao()

                porta_serial.write(
                    b"SESSAO_ENCERRADA\n"
                )

            # Captura um quadro quando chega
            # o momento da proxima captura.

            elif agora >= proximo_quadro:

                gravar_frame()
                
                if operacao_ativa:

                    quantidade = camera.quantidade_rostos

                    if quantidade > 1:

                        contador_risco += 1

                    else:

                        contador_risco = 0
                        alerta_enviado = False

                    # Exige 3 quadros consecutivos
                    # com mais de um rosto.
                    if contador_risco >= 3 and not alerta_enviado:

                        risco_detectado = True

                        alerta_enviado = True

                        porta_serial.write(
                        b"EMBARALHAR\n"
                        )

                        print(
                            "ALERTA: Multiplos rostos detectados!"
                        )

                        print(
                            "Comando EMBARALHAR enviado."
                        )

                proximo_quadro += INTERVALO_QUADRO

                # Evita tentar recuperar todos
                # os quadros atrasados.

                if proximo_quadro < time.monotonic():

                    proximo_quadro = (
                        time.monotonic()
                        + INTERVALO_QUADRO
                    )

        # ----------------------------------
        # LEITURA SERIAL
        # ----------------------------------

        quantidade = porta_serial.in_waiting

        if quantidade > 0:

            dados = porta_serial.read(quantidade)

            buffer_serial += dados.decode(
                "utf-8",
                errors="replace"
            )

        # Processa apenas linhas completas.

        while "\n" in buffer_serial:

            mensagem, buffer_serial = (
                buffer_serial.split("\n", 1)
            )

            mensagem = mensagem.strip()

            if mensagem == "":
                continue

            print("Recebido:", mensagem)
            
            if mensagem == "INICIAR_OPERACAO":

                if gravando:

                    operacao_ativa = True

                    contador_risco = 0

                    alerta_enviado = False

                    print("Monitoramento da senha iniciado.")
                continue

            # ------------------------------
            # ENCERRAMENTO MANUAL
            # ------------------------------
            if mensagem in (
                "ENCERRAR_SESSAO",
                "OPERACAO_FINALIZADA"
            ):
                if gravando:

                    finalizar_gravacao()

                    porta_serial.write(
                        b"SESSAO_ENCERRADA\n"
                    )

                    print(
                        "Sessao encerrada pelo usuario."
                    )

                else:

                    print(
                        "Nenhuma gravacao ativa."
                    )

                continue

            # ------------------------------
            # AUTENTICACAO DO PIN
            # ------------------------------

            if (
                mensagem.startswith("PIN:")
                or mensagem.startswith(
                    "Botao E (Confirmar):"
                )
            ):

                # Nao permite outro login
                # durante uma gravacao.

                if gravando:

                    print(
                        "Ja existe uma sessao ativa."
                    )

                    continue

                # Extrai o PIN recebido.

                if mensagem.startswith("PIN:"):

                    pin = mensagem.replace(
                        "PIN:",
                        "",
                        1
                    ).strip()

                else:

                    pin = mensagem.replace(
                        "Botao E (Confirmar):",
                        "",
                        1
                    ).strip()

                print(
                    "PIN recebido para autenticacao."
                )

                # Consulta o usuario no MongoDB.

                usuario = usuarios.find_one({
                    "pin": pin,
                    "ativo": True
                })

                if usuario is not None:

                    print(
                        "Usuario autenticado:",
                        usuario["nome"]
                    )

                    # ----------------------
                    # CRIACAO DA TRANSACAO
                    # ----------------------

                    nova_transacao = {

                        "usuario_id": str(
                            usuario["_id"]
                        ),

                        "data_hora_login": datetime.now(),

                        "status": "em_analise",

                        "tipo_evento": None,

                        "video": None
                    }

                    resultado = transacoes.insert_one(
                        nova_transacao
                    )

                    transacao_id_atual = (
                        resultado.inserted_id
                    )

                    print(
                        "Transacao criada:",
                        transacao_id_atual
                    )

                    # ----------------------
                    # INICIO DA GRAVACAO
                    # ----------------------

                    nome_video_atual = (
                        iniciar_gravacao()
                    )

                    if nome_video_atual is not None:

                        usuario_atual = str(
                            usuario["_id"]
                        )

                        inicio_gravacao = (
                            time.monotonic()
                        )

                        proximo_quadro = (
                            inicio_gravacao
                        )

                        gravando = True
                        operacao_ativa = False
                        risco_detectado = False
                        contador_risco = 0
                        alerta_enviado = False

                        print(
                            "Monitoramento iniciado."
                        )

                        print(
                            "Video:",
                            nome_video_atual
                        )

                        mensagem_resposta = (
                            "LOGIN_OK:" + usuario["nome"] + "\n"
                        )

                        porta_serial.write(
                            mensagem_resposta.encode("utf-8")
                        )

                    else:

                        print(
                            "Falha ao iniciar a camera."
                        )

                        # A transacao permanece
                        # registrada para indicar
                        # que houve falha.

                        transacoes.update_one(
                            {
                                "_id": transacao_id_atual
                            },
                            {
                                "$set": {
                                    "status": "erro_gravacao"
                                }
                            }
                        )

                        transacao_id_atual = None

                        porta_serial.write(
                            b"ERRO_CAMERA\n"
                        )

                else:

                    print("PIN invalido.")

                    porta_serial.write(
                        b"LOGIN_ERRO\n"
                    )

        # Pequena pausa para evitar
        # uso excessivo do processador.

        time.sleep(0.001)


# ==========================================
# ENCERRAMENTO DO PROGRAMA
# ==========================================

except KeyboardInterrupt:

    print(
        "\nPrograma interrompido pelo usuario."
    )

finally:

    if gravando:

        finalizar_gravacao()

    porta_serial.close()

    cliente.close()

    print("Conexoes encerradas.")