
O tema do grupo é Tema B - PIN pad anti-espião, cujo objetivo é criar um teclado de PIN que detecta quando alguém 
está observando a digitação e toma medidas para proteger o cliente. Os requisitos mínimos definidos pelo professor são: 
teclado numérico com embaralhamento, webcam com OpenCV para contar rostos voltados para a tela, sensor de distância para 
detectar aproximação, reação de proteção (embaralhar, avisar e pausar a digitação) e painel de eventos de risco sem armazenar imagens.

API REST
POST /usuarios
Cria um novo usuário autorizado a utilizar o PIN Pad.

GET /usuarios
Lista todos os usuários cadastrados.

POST /incidentes
Registra uma tentativa de espionagem detectada pelo sistema.

GET /incidentes
Lista todos os incidentes armazenados.

GET /incidentes/<usuario_id>
Retorna apenas os incidentes associados ao usuário informado.


Coleção usuarios
Exemplo de documento:

{ "_id": "...", "nome": "Genesis", "pin": "1234", "ativo": true }


GET /usuarios
Retorna todos os usuários cadastrados.

# Retorna todos os usuários presentes no banco
Exemplo de resposta
[ { "_id":"...", "nome":"Genesis", "pin":"1234", "ativo":true } ]


# Vamos identificar o usuário pelo PIN. Se fosse na vida real precisaríamos de uma foto para reconhecimento facial,mas não é o escopo do nosso projeto.
# Identificamos pelo pin, caso haja a presença de mais uma pessoa captada pela câmera, o vídeo é gravado e enviado para o Banco de Dados. 


Pensando na integração do grupo

Yuri
Faz o teclado e embaralhamento.

Isabelle
Detecta riscos e gera vídeos.

Você
Descobre quem digitou o PIN e registra os incidentes.

Nicolas
Exibe os incidentes associados aos usuários.

# Dùvida
Aqui vem uma questão importante. A maquina precisa saber quem é o usuário para que o possível vídeo de um incidente seja gravado e guardado no DB. Como o teclado vai estar relacionado ao usuário específico?
Fazemos um pin como uma espécie de login do usuário e depois abrimos o layout da senha ?
Precisamos decidir pois o professor pediu que que guardássemos vídeos de incidentes. 


# Rotas implementadas
POST /usuarios

Cadastra um usuário.

GET /usuarios

Lista usuários cadastrados.

POST /login

Recebe um PIN e identifica o usuário correspondente.

POST /Incidentes
Recebe o registo de um incidente que possui nome, id, video
