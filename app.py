from flask import Flask, request, jsonify, send_from_directory
from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId
from datetime import datetime
import os


# ==========================================
# CONFIGURACAO DO FLASK
# ==========================================

app = Flask(__name__)

PASTA_PROJETO = os.path.dirname(
    os.path.abspath(__file__)
)

PASTA_WEB = os.path.join(PASTA_PROJETO, "web")
PASTA_VIDEOS = os.path.join(PASTA_PROJETO, "videos")


# ==========================================
# CONEXAO COM O MONGODB
# ==========================================

cliente = MongoClient("localhost", 27017)

banco = cliente["pinpad"]

usuarios = banco["usuarios"]
transacoes = banco["transacoes"]


# ==========================================
# PAGINA INICIAL
# ==========================================

@app.route("/")
def inicio():

    return send_from_directory(
        PASTA_WEB,
        "index.html"
    )


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["POST"])
def login():

    dados = request.get_json(silent=True) or {}

    pin = str(dados.get("pin", ""))

    usuario = usuarios.find_one({
        "pin": pin,
        "ativo": True
    })

    if usuario is None:

        return jsonify({
            "sucesso": False,
            "mensagem": "PIN invalido"
        }), 401

    return jsonify({
        "sucesso": True,
        "usuario_id": str(usuario["_id"]),
        "nome": usuario["nome"]
    })


# ==========================================
# CADASTRO DE USUARIOS
# ==========================================

@app.route("/usuarios", methods=["POST"])
def criar_usuario():

    dados = request.get_json(silent=True) or {}

    nome = str(dados.get("nome", "")).strip()
    pin = str(dados.get("pin", "")).strip()

    if not nome or not pin:

        return jsonify({
            "sucesso": False,
            "mensagem": "Nome e PIN sao obrigatorios"
        }), 400

    if not pin.isdigit() or len(pin) != 4:

        return jsonify({
            "sucesso": False,
            "mensagem": "O PIN deve conter 4 digitos"
        }), 400

    usuario_existente = usuarios.find_one({
        "pin": pin
    })

    if usuario_existente is not None:

        return jsonify({
            "sucesso": False,
            "mensagem": "PIN ja cadastrado"
        }), 409

    usuario = {
        "nome": nome,
        "pin": pin,
        "ativo": True
    }

    resultado = usuarios.insert_one(usuario)

    return jsonify({
        "sucesso": True,
        "mensagem": "Usuario cadastrado com sucesso",
        "usuario_id": str(resultado.inserted_id)
    }), 201


# ==========================================
# LISTAGEM DE USUARIOS
# ==========================================

@app.route("/usuarios", methods=["GET"])
def listar_usuarios():

    lista = []

    for usuario in usuarios.find({}, {"pin": 0}):

        usuario["_id"] = str(usuario["_id"])

        lista.append(usuario)

    return jsonify(lista)


# ==========================================
# ATIVAR OU DESATIVAR USUARIO
# ==========================================

@app.route("/usuarios/<usuario_id>/status", methods=["PATCH"])
def alterar_status_usuario(usuario_id):

    # Recebe o novo status enviado pelo dashboard
    dados = request.get_json(silent=True) or {}

    novo_status = dados.get("ativo")

    # Verifica se o valor recebido e booleano
    if not isinstance(novo_status, bool):

        return jsonify({
            "sucesso": False,
            "mensagem": "Status invalido"
        }), 400

    # Verifica se o ID e valido
    try:
        id_usuario = ObjectId(usuario_id)

    except (InvalidId, TypeError):

        return jsonify({
            "sucesso": False,
            "mensagem": "ID de usuario invalido"
        }), 400

    # Atualiza somente o campo ativo
    resultado = usuarios.update_one(
        {"_id": id_usuario},
        {"$set": {"ativo": novo_status}}
    )

    if resultado.matched_count == 0:

        return jsonify({
            "sucesso": False,
            "mensagem": "Usuario nao encontrado"
        }), 404

    return jsonify({
        "sucesso": True,
        "mensagem": (
            "Usuario ativado com sucesso"
            if novo_status
            else "Usuario desativado com sucesso"
        )
    })

# ==========================================
# CONSULTA DE TRANSACOES
# ==========================================

@app.route("/transacoes", methods=["GET"])
def listar_transacoes():

    lista = []

    for transacao in transacoes.find().sort(
        "data_hora_login", -1
    ):

        usuario = None

        try:
            usuario = usuarios.find_one({
                "_id": ObjectId(transacao["usuario_id"])
            })
        except (InvalidId, KeyError, TypeError):
            pass

        transacao["_id"] = str(transacao["_id"])

        transacao["usuario"] = (
            usuario["nome"]
            if usuario is not None
            else "Usuario nao encontrado"
        )

        lista.append(transacao)

    return jsonify(lista)


# ==========================================
# TRANSACOES POR USUARIO
# ==========================================

@app.route(
    "/transacoes/usuario/<usuario_id>",
    methods=["GET"]
)
def listar_transacoes_usuario(usuario_id):

    lista = []

    consulta = transacoes.find({
        "usuario_id": usuario_id
    }).sort("data_hora_login", -1)

    for transacao in consulta:

        transacao["_id"] = str(transacao["_id"])

        lista.append(transacao)

    return jsonify(lista)


# ==========================================
# DISPONIBILIZACAO DOS VIDEOS
# ==========================================

@app.route("/video/<nome_arquivo>")
def obter_video(nome_arquivo):

    return send_from_directory(
        PASTA_VIDEOS,
        nome_arquivo
    )


# ==========================================
# INICIALIZACAO
# ==========================================

if __name__ == "__main__":

    app.run(
        port=5000,
        debug=True
    )