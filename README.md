# 🛡️ PIN Pad Anti-Espião (Tema B)

Projeto desenvolvido para a disciplina de **Microcontroladores**, com o objetivo de criar um teclado de PIN seguro que detecta tentativas de espionagem visual (*shoulder surfing*) ou aproximação indevida durante a digitação e aplica medidas ativas de proteção ao usuário.

---

## 📋 Requisitos Mínimos do Projeto

- **Teclado Numérico Dinâmico:** Layout com embaralhamento aleatório das teclas.
- **Visão Computacional:** Uso de webcam com **OpenCV** para detectar e contar rostos voltados para a tela.
- **Sensor de Proximidade:** Sensor de distância para identificar aproximação indevida de terceiros.
- **Reação de Proteção:** Embaralhar novamente o teclado, emitir alerta visual/sonoro e pausar a digitação ao detectar risco.
- **Painel de Monitoramento:** Interface para exibição de eventos de risco (*Nota: verificar alinhamento entre o requisito original de "não armazenar imagens" e a solicitação recente de gravação de vídeos de incidentes*).

---

## ⚙️ Arquitetura e Fluxo de Funcionamento

1. **Identificação do Usuário:** Como o reconhecimento facial está fora do escopo deste protótipo, o usuário é identificado diretamente pelo **PIN** digitado.
2. **Monitoramento Contínuo:** Durante a operação, a câmera (OpenCV) e o sensor de distância monitoram o ambiente em busca de mais de uma pessoa ou aproximação suspeita.
3. **Detecção e Registro de Risco:** Caso seja detectada a presença de outra pessoa observando a tela, o sistema aciona as contramedidas de proteção, grava o registro do incidente e o envia para o banco de dados vinculado ao usuário identificado.

---

## 👥 Divisão de Tarefas e Integração

| Integrante | Responsabilidade | Escopo Técnico |
| :--- | :--- | :--- |
| **Yuri** | Hardware / Interface de Entrada | Implementação do teclado numérico e lógica de embaralhamento. |
| **Isabelle** | Visão Computacional / Sensores | Detecção de riscos (OpenCV + sensor de distância) e captura de vídeo. |
| **Genesis** | Backend / Regras de Negócio | Identificação do usuário via PIN e registro de incidentes no banco. |
| **Nicolas** | Frontend / Dashboard | Exibição dos incidentes associados a cada usuário cadastrado. |

---

## 🌐 Documentação da API REST

### Endpoints Planejados

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `POST` | `/usuarios` | Cria um novo usuário autorizado a utilizar o PIN Pad. |
| `GET` | `/usuarios` | Lista todos os usuários cadastrados no banco. |
| `POST` | `/login` | Recebe um PIN e identifica o usuário correspondente. |
| `POST` | `/incidentes` | Registra uma tentativa de espionagem detectada pelo sistema. |
| `GET` | `/incidentes` | Lista todos os incidentes armazenados. |
| `GET` | `/incidentes/<usuario_id>` | Retorna apenas os incidentes associados ao usuário informado. |

---

### Status de Implementação

- [x] `POST /usuarios` — Cadastra um usuário.
- [x] `GET /usuarios` — Lista usuários cadastrados.
- [x] `POST /login` — Recebe um PIN e identifica o usuário correspondente.
- [x] `POST /incidentes` — Recebe o registro de um incidente contendo `nome`, `id` e `video` *(padronizar letra minúscula na rota `/incidentes`)*.
- [ ] `GET /incidentes` — Listagem geral de incidentes.
- [ ] `GET /incidentes/<usuario_id>` — Listagem filtrada por usuário.

---

## 🗄️ Estrutura do Banco de Dados

### Coleção `usuarios`

**Exemplo de documento:**
```json
{
  "_id": "...",
  "nome": "Genesis",
  "pin": "1234",
  "ativo": true
}

```

---

## ▶️ Como rodar o painel

1. Suba o MongoDB local e instale as dependências: `pip install -r requirements.txt`
2. `python db.py` (abre a webcam, detecta rostos, grava os incidentes e serve o painel)
3. Abra `http://localhost:5000`, cadastre um usuário e entre com o PIN.

> Não rode `main.py` junto com `db.py`: só um programa pode usar a webcam por vez.

- [x] `GET /incidentes` e `GET /incidentes/<usuario_id>` (filtros `?horas=` e `?limite=`)
- [x] Painel: login por PIN, câmera ao vivo (`/stream`) e gravações do usuário
- [x] Gravação automática de clipe em `videos/` quando um espião é detectado
