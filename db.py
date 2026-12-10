import logging
import secrets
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
CAPTURA_EXPIRACAO_SEGUNDOS = 300
_capturas_pendentes = {}
_sequencia_evento_maquininha = 0
_ultimo_evento_maquininha = None


def _registrar_evento_maquininha(aceito, motivo, mensagem, usuario_id=None, nome=None):
    global _sequencia_evento_maquininha, _ultimo_evento_maquininha
    _sequencia_evento_maquininha += 1
    _ultimo_evento_maquininha = {
        "id": _sequencia_evento_maquininha,
        "aceito": bool(aceito),
        "motivo": motivo,
        "mensagem": mensagem,
        "usuario_id": usuario_id,
        "nome": nome,
    }


def _limpar_evento_maquininha():
    global _ultimo_evento_maquininha
    _ultimo_evento_maquininha = None


def _limpar_capturas_expiradas(agora=None):
    if agora is None:
        agora = time.monotonic()
    expirados = [
        token
        for token, item in _capturas_pendentes.items()
        if (agora - item["criado_em"]) > CAPTURA_EXPIRACAO_SEGUNDOS
    ]
    for token in expirados:
        _capturas_pendentes.pop(token, None)


def _obter_embedding_para_cadastro(face_token=None):
    _limpar_capturas_expiradas()
    if face_token and face_token in _capturas_pendentes:
        item = _capturas_pendentes.pop(face_token)
        return {"sucesso": True, "embedding": item["embedding"], "preview": item.get("preview")}
    return vigia.capturar_face_usuario()


def _montar_sessao_usuario(u):
    return {
        "usuario_id": str(u["_id"]),
        "nome": u["nome"],
        "possui_face": bool(u.get("face_embedding")),
    }


def registrar_incidente(usuario_id, video, tipo="espiao"):
    u = usuarios.find_one({"_id": ObjectId(usuario_id)})
    return incidentes.insert_one({
        "usuario_id": usuario_id, "usuario_nome": u["nome"] if u else "?",
        "data_hora": datetime.now(), "tipo": tipo, "video": video})


def autenticar_pin_maquininha(pin):
    sessao = vigia.usuario
    if not sessao or not sessao.get("usuario_id"):
        logging.warning("Tentativa de PIN na maquininha sem usuario identificado no login.")
        _registrar_evento_maquininha(
            aceito=False,
            motivo="sem_sessao",
            mensagem="Identifique-se no login antes de validar a senha na maquininha.",
        )
        return {"aceito": False, "mensagem": "FACA LOGIN PRIMEIRO!"}

    try:
        oid = ObjectId(sessao["usuario_id"])
    except Exception:
        vigia.usuario = None
        _registrar_evento_maquininha(
            aceito=False,
            motivo="sem_sessao",
            mensagem="Sessão inválida. Identifique-se novamente no login.",
        )
        return {"aceito": False, "mensagem": "FACA LOGIN PRIMEIRO!"}

    u = usuarios.find_one({"_id": oid, "ativo": True})
    if u is None:
        vigia.usuario = None
        logging.warning("Sessao ativa aponta para usuario inexistente ou inativo.")
        _registrar_evento_maquininha(
            aceito=False,
            motivo="sem_sessao",
            mensagem="Sessão encerrada. Identifique-se novamente no login.",
        )
        return {"aceito": False, "mensagem": "FACA LOGIN PRIMEIRO!"}

    usuario_id = str(u["_id"])
    nome = u["nome"]
    embedding = u.get("face_embedding")
    if not embedding:
        logging.warning("Usuario %s ainda nao possui face cadastrada.", nome)
        _registrar_evento_maquininha(
            aceito=False,
            motivo="sem_face_cadastrada",
            mensagem=f"Cadastre a face de {nome} no painel antes de validar na maquininha.",
            usuario_id=usuario_id,
            nome=nome,
        )
        return {"aceito": False, "mensagem": "CADASTRE SUA FACE!"}

    verificacao = vigia.verificar_face_usuario(embedding)
    if not verificacao["sucesso"]:
        motivo = verificacao["motivo"]
        logging.warning(
            "Falha na validacao facial da sessao de %s (motivo=%s, similaridade=%.3f).",
            nome,
            motivo,
            verificacao.get("similaridade", 0.0),
        )
        tipo_incidente = (
            "rosto_nao_confere" if motivo == "rosto_nao_confere" else "sem_rosto_no_pin"
        )
        vigia.solicitar_incidente(usuario_id, tipo=tipo_incidente)
        if motivo == "rosto_nao_confere":
            _registrar_evento_maquininha(
                aceito=False,
                motivo="rosto_nao_confere",
                mensagem=f"Bloqueado na maquininha: o rosto não confere com {nome}.",
                usuario_id=usuario_id,
                nome=nome,
            )
            return {"aceito": False, "mensagem": "ROSTO NAO CONFERE!"}
        if motivo == "rosto_distante":
            _registrar_evento_maquininha(
                aceito=False,
                motivo="rosto_distante",
                mensagem=f"Aproxime o rosto de {nome} da câmera para validar.",
                usuario_id=usuario_id,
                nome=nome,
            )
            return {"aceito": False, "mensagem": "APROXIME O ROSTO!"}
        _registrar_evento_maquininha(
            aceito=False,
            motivo=motivo,
            mensagem=f"Posicione o rosto de {nome} em frente à câmera para validar.",
            usuario_id=usuario_id,
            nome=nome,
        )
        return {"aceito": False, "mensagem": "POSICIONE O ROSTO!"}

    if pin != u.get("pin"):
        logging.warning("PIN incorreto digitado na maquininha para a sessao de %s.", nome)
        _registrar_evento_maquininha(
            aceito=False,
            motivo="pin_invalido",
            mensagem=f"Bloqueado na maquininha: PIN inválido para a sessão de {nome}.",
            usuario_id=usuario_id,
            nome=nome,
        )
        return {"aceito": False, "mensagem": "PIN INVALIDO!"}

    _registrar_evento_maquininha(
        aceito=True,
        motivo="ok",
        mensagem=f"Senha e face de {nome} validadas com sucesso! Sessão encerrada.",
        usuario_id=usuario_id,
        nome=nome,
    )
    vigia.usuario = None
    logging.info(
        "Senha e face validadas na maquininha para %s (similaridade=%.3f). Reiniciando login.",
        nome,
        verificacao.get("similaridade", 0.0),
    )
    return {"aceito": True, "nome": nome, "mensagem": f"Bem-Vindo {nome}"}


vigia = Vigia(registrar_incidente, autenticar_pin_maquininha)


@app.route("/")
def inicio():
    return send_from_directory("web", "index.html")


@app.route("/login", methods=["POST"])
def login():
    d = request.get_json(silent=True) or {}
    u = usuarios.find_one({"pin": d.get("pin"), "ativo": True})
    if u is None:
        return jsonify({"sucesso": False, "mensagem": "PIN invalido"})
    if vigia.usuario and vigia.usuario.get("usuario_id") and vigia.usuario["usuario_id"] != str(u["_id"]):
        return jsonify({"sucesso": False, "mensagem": "Ja existe uma sessao ativa"})
    _limpar_evento_maquininha()
    vigia.usuario = _montar_sessao_usuario(u)
    return jsonify({"sucesso": True, **vigia.usuario})


@app.route("/login-facial", methods=["POST"])
def login_facial():
    if vigia.usuario and vigia.usuario.get("usuario_id"):
        return jsonify({"sucesso": True, "origem": "sessao", **vigia.usuario})

    dados = request.get_json(silent=True) or {}
    ignorar_id = dados.get("ignorar_usuario_id")

    candidatos = list(usuarios.find({"ativo": True}))
    resultado = vigia.identificar_usuario_por_face(candidatos)
    if not resultado["sucesso"]:
        return jsonify({
            "sucesso": False,
            "motivo": resultado["motivo"],
            "similaridade": resultado.get("similaridade", 0.0),
        })

    u = resultado["usuario"]
    if ignorar_id and str(u["_id"]) == str(ignorar_id):
        return jsonify({
            "sucesso": False,
            "motivo": "aguardando_proximo_usuario",
            "nome": u["nome"],
            "similaridade": resultado.get("similaridade", 0.0),
        })

    _limpar_evento_maquininha()
    vigia.usuario = _montar_sessao_usuario(u)
    logging.info(
        "Login facial automatico no painel (%s, similaridade=%.3f).",
        u["nome"],
        resultado.get("similaridade", 0.0),
    )
    return jsonify({
        "sucesso": True,
        "origem": "face",
        "similaridade": resultado.get("similaridade", 0.0),
        **vigia.usuario,
    })


@app.route("/logout", methods=["POST"])
def logout():
    vigia.usuario = None
    _limpar_evento_maquininha()
    return jsonify({"sucesso": True})


@app.route("/sessao")
def sessao():
    return jsonify(vigia.usuario or {})


@app.route("/capturar-face", methods=["POST"])
def capturar_face():
    resultado = vigia.capturar_face_usuario()
    if not resultado["sucesso"]:
        return jsonify(resultado), 400
    _limpar_capturas_expiradas()
    token = secrets.token_urlsafe(16)
    _capturas_pendentes[token] = {
        "embedding": resultado["embedding"],
        "preview": resultado.get("preview"),
        "criado_em": time.monotonic(),
    }
    return jsonify({
        "sucesso": True,
        "face_token": token,
        "preview": resultado.get("preview"),
    })


@app.route("/usuarios", methods=["POST"])
def criar_usuario():
    d = request.get_json() or {}
    nome = (d.get("nome") or "").strip()
    pin = (d.get("pin") or "").strip()
    if not nome or not pin:
        return jsonify({"sucesso": False, "mensagem": "Informe nome e PIN."}), 400
    if usuarios.find_one({"pin": pin}):
        return jsonify({"sucesso": False, "mensagem": "PIN ja em uso"}), 409

    captura = _obter_embedding_para_cadastro(d.get("face_token"))
    if not captura["sucesso"]:
        return jsonify({
            "sucesso": False,
            "mensagem": captura.get("mensagem", "Não foi possível capturar a face."),
        }), 400

    usuarios.insert_one({
        "nome": nome,
        "pin": pin,
        "ativo": True,
        "face_embedding": captura["embedding"],
    })
    return jsonify({"sucesso": True, "mensagem": "Usuario criado com sucesso"})


@app.route("/minha-face", methods=["POST"])
def atualizar_minha_face():
    if not vigia.usuario or not vigia.usuario.get("usuario_id"):
        return jsonify({"sucesso": False, "mensagem": "Sessao expirada."}), 401
    d = request.get_json(silent=True) or {}
    captura = _obter_embedding_para_cadastro(d.get("face_token"))
    if not captura["sucesso"]:
        return jsonify({
            "sucesso": False,
            "mensagem": captura.get("mensagem", "Não foi possível capturar a face."),
        }), 400

    usuarios.update_one(
        {"_id": ObjectId(vigia.usuario["usuario_id"])},
        {"$set": {"face_embedding": captura["embedding"]}},
    )
    vigia.usuario = {**vigia.usuario, "possui_face": True}
    return jsonify({
        "sucesso": True,
        "mensagem": "Face cadastrada com sucesso!",
        "possui_face": True,
        "preview": captura.get("preview"),
    })


@app.route("/usuarios", methods=["GET"])
def listar_usuarios():
    lista = []
    for u in usuarios.find({}, {"pin": 0}):
        possui_face = bool(u.get("face_embedding"))
        u.pop("face_embedding", None)
        lista.append({**u, "_id": str(u["_id"]), "possui_face": possui_face})
    return jsonify(lista)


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
    return jsonify({
        **vigia.status,
        "usuario": vigia.usuario,
        "evento_maquininha": _ultimo_evento_maquininha,
    })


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
