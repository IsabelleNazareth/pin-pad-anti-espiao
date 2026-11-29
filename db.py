from flask import Flask, request, jsonify
from pymongo import MongoClient
from datetime import datetime
# permite que o Flask procure um arquivo numa pasta e o envie para quem fez a requisição.
from flask import send_from_directory

from bson import ObjectId



# Inicia o servidor flask
app = Flask(__name__)

# Cria a conexão com o mongo
cliente = MongoClient(
    "localhost",
    27017
)

# Criação do documento e das coleções
banco = cliente["pinpad"]
usuarios = banco["usuarios"]
incidentes = banco["incidentes"]


# Início
@app.route("/")
def inicio():

    return "Backend PIN Pad Anti-Espião"

# Rota para o login (Ainda analisar se seguimos com este raciocínio)
@app.route("/login", methods=["POST"])
def login():

    dados = request.get_json()

    pin = dados["pin"]

    usuario = usuarios.find_one({

        "pin": pin,

        "ativo": True

    })

    if usuario is not None:

        return jsonify({

            "sucesso": True,

            "usuario_id": str(usuario["_id"]),

            "nome": usuario["nome"]

        })

    return jsonify({

        "sucesso": False,

        "mensagem": "PIN invalido"

    })


# Rota para inserção no banco de dados
@app.route("/usuarios", methods=["POST"])
def criar_usuario():

    dados = request.get_json()

    nome = dados["nome"]

    pin = dados["pin"]

    usuario = {

        "nome": nome,

        "pin": pin,

        "ativo": True

    }

    resultado = usuarios.insert_one(usuario)

    return jsonify({

        "mensagem":
        "Usuario criado com sucesso"

    })

# Rota para consulta no BD
@app.route("/usuarios", methods=["GET"])
def listar_usuarios():

    lista_usuarios = []

    for usuario in usuarios.find():

        usuario["_id"] = str(usuario["_id"])

        lista_usuarios.append(usuario)

    return jsonify(lista_usuarios)

# Rota para registro dos incidentes
@app.route("/incidentes", methods=["POST"])
def criar_incidente():

    dados = request.get_json()

    usuario_id = dados["usuario_id"]

    tipo = dados["tipo"]

    video = dados["video"]

    usuario = usuarios.find_one({

        "_id": ObjectId(usuario_id)

    })

    incidente = {

        "usuario_id": usuario_id,

        "usuario_nome": usuario["nome"],

        "data_hora": datetime.now(),

        "tipo": tipo,

        "video": video

    }

    resultado = incidentes.insert_one(
        incidente
    )

    return jsonify({

        "mensagem":
        "Incidente registrado",

        "id":
        str(resultado.inserted_id)

    })


@app.route("/video/<nome_arquivo>")
def obter_video(nome_arquivo):

    return send_from_directory(

        "videos",

        nome_arquivo

    )


app.run(
    debug = True,
    port = 5000
)
