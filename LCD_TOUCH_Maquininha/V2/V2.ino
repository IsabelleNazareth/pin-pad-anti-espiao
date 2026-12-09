/*______Importar Bibliotecas_______*/
#include <Adafruit_GFX.h>    // Biblioteca gráfica principal (textos, formas, cores)
#include <MCUFRIEND_kbv.h>   // Biblioteca específica de hardware (driver da tela)
#include <TouchScreen.h>     // Biblioteca de leitura do toque (touch)
/*______Fim das Bibliotecas_______*/

/*______Definir pinos do LCD_______*/
#define LCD_CS A3
#define LCD_CD A2
#define LCD_WR A1
#define LCD_RD A0
#define LCD_RESET A4
/*_______Fim das definições______*/

/*______Definir pinos do Touch (ID = 0x9797)_______*/
const int XP = 6, XM = A2, YP = A1, YM = 7; // 240x320 ID=0x9797
/*_______Fim dos pinos do Touch______*/

/*______Atribuir nomes às cores e à pressão (painel invertido)_______*/
#define WHITE          0x0000 // Preto -> Branco
#define YELLOW         0x001F // Azul -> Amarelo
#define CYAN           0xF800 // Vermelho -> Ciano
#define PINK           0x07E0 // Verde -> Rosa
#define RED            0x07FF // Ciano -> Vermelho
#define GREEN          0xF81F // Rosa -> Verde 
#define BLUE           0xFFE0 // Amarelo -> Azul
#define BLACK          0xFFFF // Branco -> Preto
#define MINPRESSURE 20
#define MAXPRESSURE 1000
/*_______Atribuídos______*/

/*____Calibrar TFT LCD (PORTRAIT 240 x 320, ID = 0x9797)_____*/
const int TS_LEFT = 250, TS_RT = 900, TS_TOP = 904, TS_BOT = 129;
#define RX_OHMS 300
/*______Fim da Calibração______*/

TouchScreen ts = TouchScreen(XP, YP, XM, YM, RX_OHMS);
MCUFRIEND_kbv tft;

String symbolOriginal[4][4] = {
  { "7", "8", "9", "D" },
  { "4", "5", "6", "C" },
  { "1", "2", "3", "E" },
  { "-", "0", "M", ""  }
};

String symbol[4][4] = {
  { "7", "8", "9", "D" },
  { "4", "5", "6", "C" },
  { "1", "2", "3", "E" },
  { "-", "0", "M", ""  }
};

int X, Y;
String entrada = ""; // Armazena os caracteres digitados na maquininha

bool embaralhado = false;
bool protecaoEspiaoAtiva = false;
unsigned long tempoEmbaralhado = 0;
const unsigned long TEMPO_DESEMBARALHAR = 10000;

String mensagemStatus = "";
uint16_t corMensagemStatus = RED;
unsigned long mensagemStatusAte = 0;

void mostrarMensagemStatus(const char* texto, uint16_t cor, unsigned long duracaoMs) {
  mensagemStatus = texto;
  corMensagemStatus = cor;
  mensagemStatusAte = millis() + duracaoMs;
  DisplayInput();
}

void checarMensagemStatus() {
  if (mensagemStatus.length() > 0 && (long)(millis() - mensagemStatusAte) >= 0) {
    mensagemStatus = "";
    DisplayInput();
  }
}

void restoreTouchPins() {
  pinMode(XP, OUTPUT);
  pinMode(YP, OUTPUT);
  pinMode(XM, OUTPUT);
  pinMode(YM, OUTPUT);
}

void setup() {
  Serial.begin(9600);    // Usa o monitor serial para depuração (debug)
  tft.reset();           // Sempre reseta ao iniciar

  uint16_t ID = tft.readID(); // Detecta automaticamente o ID do controlador LCD
  Serial.print("LCD ID: 0x");
  Serial.println(ID, HEX);

  // Se o readID retornar 0 ou 0xFFFF (comum em alguns clones), força o 0x9341
  if (ID == 0x0000 || ID == 0xFFFF) {
    ID = 0x9341;
  }

  tft.begin(ID);         // Inicia o display com o ID detectado
  randomSeed(analogRead(A5));
  tft.setRotation(0);    // Orientação retrato (240 x 320)
  tft.fillScreen(WHITE);

  restoreTouchPins();
  IntroScreen();

  draw_BoxNButtons();
  DisplayInput();
}

void loop() {
  processarComandosSerial();
  checarTempoDesembaralhar();
  checarMensagemStatus();

  TSPoint p = waitTouch();
  X = p.x;
  Y = p.y;
  Serial.print("Map X,Y: ");
  Serial.print(X);
  Serial.print(',');
  Serial.println(Y);

  DetectButtons();
  DisplayInput();

  delay(250);
}

TSPoint waitTouch() {
  TSPoint p;
  do {
    processarComandosSerial();
    checarTempoDesembaralhar();
    checarMensagemStatus();
    p = ts.getPoint();
    restoreTouchPins();
  } while ((p.z < MINPRESSURE) || (p.z > MAXPRESSURE));

  Serial.print("Raw X,Y,Z: ");
  Serial.print(p.x);
  Serial.print(',');
  Serial.print(p.y);
  Serial.print(',');
  Serial.println(p.z);

  int mappedX = map(p.x, TS_LEFT, TS_RT, 0, 240);
  int mappedY = map(p.y, TS_TOP, TS_BOT, 0, 320);

  p.x = mappedX;
  p.y = mappedY;
  return p;
}

void appendChar(char c) {
  if (entrada.length() < 10) { // Limite de caracteres no visor
    entrada += c;
  }
}

void deleteOneChar() {
  if (entrada.length() > 0) {
    entrada.remove(entrada.length() - 1);
  }
}

void clearAllChars() {
  entrada = "";
}

bool isNumericChar(const String s) {
  if (s.length() != 1) return false;
  char c = s.charAt(0);
  return (c >= '0' && c <= '9');
}

void addIfNumber(int row, int col) {
  if (row < 0 || row >= 4 || col < 0 || col >= 4) return;

  String tecla = symbol[row][col];
  if (isNumericChar(tecla)) {
    char digito = tecla.charAt(0);
    appendChar(digito);
  }
}

void DetectButtons() {
  if (X < 0 || X >= 240 || Y <= 80 || Y >= 320) return;

  int col = X / 60;        // 0..3
  int row = (Y - 80) / 60; // 0..3

  // Ações especiais mantidas conforme seu código original
  if (symbol[row][col] == "D") { // "D"
    Serial.println("Botao D (Apagar tudo)");
    clearAllChars();
    return;
  }
  if (symbol[row][col] == "C") { // "C"
    Serial.println("Botao C (Corrige 1 caractere)");
    deleteOneChar();
    return;
  }
  if (col == 3 && row >= 2) { // "E" unificado (Y: 200..320)
    Serial.print("Botao E (Confirmar): ");
    Serial.println(entrada);
    if (entrada.length() > 0) {
      Serial.print("PIN:");
      Serial.println(entrada);
      clearAllChars();
    }
    return;
  }
  if (col == 0 && row == 3) { // "-" (Embaralhar)
    Serial.println("Botao - (Embaralhar teclado numerico)");
    RandomMatrix();
    return;
  }

  // Busca na matriz correspondente à posição e adiciona apenas se for número
  addIfNumber(row, col);
}

void DisplayInput() {
  tft.fillRect(0, 0, 240, 80, WHITE);  // Limpa área do visor
  int cursorY = 24;
  if (protecaoEspiaoAtiva) {
    tft.fillRect(0, 0, 240, 24, RED);
    printCenteredX("ESPIAO DETECTADO!", 5, 2, WHITE);
    cursorY = 38;
  } else if (mensagemStatus.length() > 0) {
    tft.fillRect(0, 0, 240, 24, corMensagemStatus);
    printCenteredX(mensagemStatus.c_str(), 5, 2, WHITE);
    cursorY = 38;
  }
  tft.setCursor(10, cursorY);
  tft.setTextSize(3);
  tft.setTextColor(BLACK);
  tft.println(entrada);
}

void printCenteredX(const char* texto, int y, uint8_t size, uint16_t color) {
  // Cada caractere na fonte padrão ocupa 6 pixels de largura * textSize
  int larguraTexto = strlen(texto) * 6 * size;
  int x = (tft.width() - larguraTexto) / 2;
  if (x < 0) x = 0;

  tft.setTextSize(size);
  tft.setTextColor(color);
  tft.setCursor(x, y);
  tft.print(texto);
}

void IntroScreen() {
  printCenteredX("Maquina",  120, 3, RED);
  printCenteredX("Anti-Spy", 160, 3, RED);
  printCenteredX("PUC-Rio",  220, 2, BLUE);
  delay(1800);
}

void draw_BoxNButtons() {
  // Draw the Result/Input Box
  tft.fillRect(0, 0, 240, 80, WHITE);

  // Draw First Column
  tft.fillRect(0, 260, 60, 60, BLACK);
  tft.fillRect(0, 200, 60, 60, BLACK);
  tft.fillRect(0, 140, 60, 60, BLACK);
  tft.fillRect(0, 80, 60, 60, BLACK);

  // Draw Third Column
  tft.fillRect(120, 260, 60, 60, BLACK);
  tft.fillRect(120, 200, 60, 60, BLACK);
  tft.fillRect(120, 140, 60, 60, BLACK);
  tft.fillRect(120, 80, 60, 60, BLACK);

  // Draw Second Column
  for (int b = 260; b >= 80; b -= 60) {
    tft.fillRect(60, b, 60, 60, BLACK);
  }

  // Draw Fourth Column (D e C normais + E unificado de Y=200 a Y=320)
  tft.fillRect(180, 80, 60, 60, CYAN);
  tft.fillRect(180, 140, 60, 60, BLUE);
  tft.fillRect(180, 200, 60, 120, PINK);

  // Draw Horizontal Lines (sem linha horizontal em Y=260 na 4a coluna)
  for (int h = 80; h <= 320; h += 60) {
    if (h == 260)
      tft.drawFastHLine(0, h, 180, WHITE);
    else
      tft.drawFastHLine(0, h, 240, WHITE);
  }

  // Draw Vertical Lines
  for (int v = 0; v <= 240; v += 60)
    tft.drawFastVLine(v, 80, 240, WHITE);

  // Display keypad labels com base na matriz symbol[j][i]
  tft.setTextSize(3);
  tft.setTextColor(WHITE);

  for (int j = 0; j < 4; j++) {
    for (int i = 0; i < 4; i++) {
      if (i == 3 && j >= 2) continue;

      String txt = symbol[j][i];
      if (txt.length() > 0) {
        int textW = txt.length() * 6 * 3;
        int textH = 8 * 3;
        int boxX = i * 60;
        int boxY = 80 + (j * 60);

        tft.setCursor(boxX + (60 - textW) / 2, boxY + (60 - textH) / 2);
        tft.print(txt);
      }
    }
  }

  // Centraliza o "E" (ou o valor em symbol[2][3]) no bloco unificado (X: 180..240, Y: 200..320)
  String txtE = symbol[2][3];
  if (txtE.length() > 0) {
    int textW = txtE.length() * 6 * 3;
    int textH = 8 * 3;
    tft.setCursor(180 + (60 - textW) / 2, 200 + (120 - textH) / 2);
    tft.print(txtE);
  }
}

void RandomMatrix() {
  int posNums[10]; // Máximo de 10 dígitos ('0'..'9')
  int count = 0;

  // Coleta apenas as posições da matriz que contêm números
  for (int r = 0; r < 4; r++) {
    for (int c = 0; c < 4; c++) {
      if (isNumericChar(symbol[r][c])) {
        posNums[count++] = r * 4 + c;
      }
    }
  }

  // Embaralha apenas os valores dentro das posições numéricas
  for (int i = count - 1; i > 0; i--) {
    int j = random(0, i + 1);

    int r1 = posNums[i] / 4;
    int c1 = posNums[i] % 4;
    int r2 = posNums[j] / 4;
    int c2 = posNums[j] % 4;

    String temp = symbol[r1][c1];
    symbol[r1][c1] = symbol[r2][c2];
    symbol[r2][c2] = temp;
  }

  embaralhado = true;
  tempoEmbaralhado = millis();

  draw_BoxNButtons();
  DisplayInput();
}

void NotRandomMatrix() {
  // Restaura os valores originais da matriz
  for (int linha = 0; linha < 4; linha++) {
    for (int col = 0; col < 4; col++) {
      symbol[linha][col] = symbolOriginal[linha][col];
    }
  }
  embaralhado = false;
  draw_BoxNButtons();
  DisplayInput();
}

void processarComandosSerial() {
  while (Serial.available() > 0) {
    char comando = Serial.read();
    if (comando == 'S' && !protecaoEspiaoAtiva) {
      protecaoEspiaoAtiva = true;
      RandomMatrix();
    } else if (comando == 'N' && protecaoEspiaoAtiva) {
      protecaoEspiaoAtiva = false;
      NotRandomMatrix();
    } else if (comando == 'O') {
      mostrarMensagemStatus("PIN ACEITO!", GREEN, 2500);
    } else if (comando == 'X') {
      mostrarMensagemStatus("PIN INVALIDO!", RED, 2500);
    }
  }
}

void checarTempoDesembaralhar() {
  if (!protecaoEspiaoAtiva && embaralhado && (millis() - tempoEmbaralhado >= TEMPO_DESEMBARALHAR)) {
    NotRandomMatrix();
  }
}