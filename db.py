import logging
import time
from datetime import datetime, timedelta
from bson import ObjectId
from flask import Flask, request, jsonify, send_from_directory, Response
from pymongo import MongoClient
from camera import Vigia, PASTA

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)

app = Flask(__name__)
banco = MongoClient("localhost", 27017)["pinpad"]
usuarios, incidentes = banco["usuarios"], banco["incidentes"]


def registrar_incidente(usuario_id, video, tipo="espiao"):
    u = usuarios.find_one({"_id": ObjectId(usuario_id)})
    return incidentes.insert_one({
        "usuario_id": usuario_id, "usuario_nome": u["nome"] if u else "?",
        "data_hora": datetime.now(), "tipo": tipo, "video": video})


def autenticar_pin_maquininha(pin):
    u = usuarios.find_one({"pin": pin, "ativo": True})
    if u is None:
        logging.warning("PIN invalido digitado na maquininha.")
        return False
    vigia.usuario = {"usuario_id": str(u["_id"]), "nome": u["nome"]}
    logging.info("Usuario autenticado pela maquininha: %s", u["nome"])
    return True


vigia = Vigia(registrar_incidente, autenticar_pin_maquininha)


@app.route("/")
def inicio():
    return send_from_directory("web", "index.html")


@app.route("/login", methods=["POST"])
def login():
    u = usuarios.find_one({"pin": request.get_json()["pin"], "ativo": True})
    if u is None:
        return jsonify({"sucesso": False, "mensagem": "PIN invalido"})
    vigia.usuario = {"usuario_id": str(u["_id"]), "nome": u["nome"]}
    return jsonify({"sucesso": True, **vigia.usuario})


@app.route("/logout", methods=["POST"])
def logout():
    vigia.usuario = None
    return jsonify({"sucesso": True})


@app.route("/sessao")
def sessao():
    return jsonify(vigia.usuario or {})


@app.route("/usuarios", methods=["POST"])
def criar_usuario():
    d = request.get_json()
    if usuarios.find_one({"pin": d["pin"]}):  
        return jsonify({"sucesso": False, "mensagem": "PIN ja em uso"}), 409
    usuarios.insert_one({"nome": d["nome"], "pin": d["pin"], "ativo": True})
    return jsonify({"sucesso": True, "mensagem": "Usuario criado com sucesso"})


@app.route("/usuarios", methods=["GET"])
def listar_usuarios():
    return jsonify([{**u, "_id": str(u["_id"])} for u in usuarios.find({}, {"pin": 0})])


@app.route("/incidentes", methods=["POST"])
def criar_incidente():
    d = request.get_json()
    try:
        r = registrar_incidente(d["usuario_id"], d["video"], d.get("tipo", "espiao"))
    except Exception:
        return jsonify({"mensagem": "usuario_id invalido"}), 400
    return jsonify({"mensagem": "Incidente registrado", "id": str(r.inserted_id)})


def listar(usuario_id=None):
    """Mais recentes primeiro. Filtros: ?horas=24 (período) e ?limite=10."""
    filtro = {"usuario_id": usuario_id} if usuario_id else {}
    horas = request.args.get("horas", type=int)
    if horas:
        filtro["data_hora"] = {"$gte": datetime.now() - timedelta(hours=horas)}
    docs = incidentes.find(filtro).sort("data_hora", -1).limit(request.args.get("limite", 10, type=int))
    return jsonify([{**d, "_id": str(d["_id"]), "data_hora": d["data_hora"].isoformat()} for d in docs])


@app.route("/incidentes", methods=["GET"])
def todos_incidentes():
    return listar(request.args.get("usuario_id"))


@app.route("/incidentes/<usuario_id>")
def incidentes_do_usuario(usuario_id):
    return listar(usuario_id)


@app.route("/video/<nome_arquivo>")
def obter_video(nome_arquivo):
    return send_from_directory(PASTA, nome_arquivo)


@app.route("/status")
def status():
    return jsonify({**vigia.status, "usuario": vigia.usuario})


@app.route("/stream")
def stream():
    def quadros():
        while True:
            if vigia.jpeg:
                yield b"--q\r\nContent-Type: image/jpeg\r\n\r\n" + vigia.jpeg + b"\r\n"
            time.sleep(0.05)
    return Response(quadros(), mimetype="multipart/x-mixed-replace; boundary=q")


if __name__ == "__main__":
    vigia.iniciar()
    
    app.run(port=5000, threaded=True)
