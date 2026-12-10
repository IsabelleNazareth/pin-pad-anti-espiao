
  #include <Adafruit_GFX.h>  
  #include <MCUFRIEND_kbv.h>   
  #include <TouchScreen.h> 


  #define YP A3  // deve ser um pino analógico, use notação "An"!
  #define XM A2  // deve ser um pino analógico, use notação "An"!
  #define YM 9   // pode ser um pino digital
  #define XP 8   // pode ser um pino digital
  #define LCD_CS A3
  #define LCD_CD A2
  #define LCD_WR A1
  #define LCD_RD A0
  #define LCD_RESET A4



  #define WHITE          0x0000 // Preto -> Branco
  #define YELLOW         0x001F // Azul -> Amarelo
  #define CYAN           0xF800 // Vermelho -> Ciano
  #define PINK           0x07E0 // Verde -> Rosa
  #define RED            0x07FF // Ciano -> Vermelho
  #define GREEN          0xF81F // Rosa -> Verde 
  #define BLUE           0xFFE0 // Amarelo -> Azul
  #define BLACK          0xFFFF // Branco -> Preto
  #define MINPRESSURE 10
  #define MAXPRESSURE 1000



  #define TS_MINX 118
  #define TS_MINY 78
  #define TS_MAXX 894
  #define TS_MAXY 891
 

  TouchScreen ts = TouchScreen(XP, YP, XM, YM, 300); 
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
  String entrada = "";

  bool embaralhado = false;
  bool protecaoEspiaoAtiva = false;
  unsigned long tempoEmbaralhado = 0;
  const unsigned long TEMPO_DESEMBARALHAR = 10000;

  String mensagemStatus = "";
  String mensagemStatusLinha2 = "";
  uint16_t corMensagemStatus = RED;
  unsigned long mensagemStatusAte = 0;

  char tipoMensagemSerial = 0;
  String bufferMensagemSerial = "";
  unsigned long inicioMensagemSerial = 0;

  void DisplayInput();
  void printCenteredX(const char* texto, int y, uint8_t size, uint16_t color);

  void definirLinhasStatus(const String& textoBruto) {
    String texto = textoBruto;
    texto.trim();
    if (texto.length() <= 20) {
      mensagemStatus = texto;
      mensagemStatusLinha2 = "";
      return;
    }
    if (texto.startsWith("Bem-Vindo ")) {
      mensagemStatus = "Bem-Vindo";
      mensagemStatusLinha2 = texto.substring(10);
      mensagemStatusLinha2.trim();
      if (mensagemStatusLinha2.length() > 20) {
        mensagemStatusLinha2 = mensagemStatusLinha2.substring(0, 20);
      }
      return;
    }
    int corte = -1;
    for (int i = 0; i <= 20 && i < (int)texto.length(); i++) {
      if (texto.charAt(i) == ' ') corte = i;
    }
    if (corte > 0) {
      mensagemStatus = texto.substring(0, corte);
      mensagemStatusLinha2 = texto.substring(corte + 1);
    } else {
      mensagemStatus = texto.substring(0, 20);
      mensagemStatusLinha2 = texto.substring(20);
    }
    mensagemStatusLinha2.trim();
    if (mensagemStatusLinha2.length() > 20) {
      mensagemStatusLinha2 = mensagemStatusLinha2.substring(0, 20);
    }
  }

  void mostrarMensagemStatus(const char* texto, uint16_t cor, unsigned long duracaoMs) {
    definirLinhasStatus(String(texto));
    corMensagemStatus = cor;
    mensagemStatusAte = millis() + duracaoMs;
    DisplayInput();
  }

  void checarMensagemStatus() {
    if (mensagemStatus.length() > 0 && (long)(millis() - mensagemStatusAte) >= 0) {
      mensagemStatus = "";
      mensagemStatusLinha2 = "";
      DisplayInput();
    }
  }

  void setup() {
    Serial.begin(9600);    
    tft.reset();           

    uint16_t ID = tft.readID();
    Serial.print("LCD ID: 0x");
    Serial.println(ID, HEX);

  
    if (ID == 0x0000 || ID == 0xFFFF) {
      ID = 0x9341;
    }

    tft.begin(ID);         
    randomSeed(analogRead(A5));
    tft.setRotation(0);    
    tft.fillScreen(WHITE);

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
      pinMode(XM, OUTPUT);
      pinMode(YP, OUTPUT);
    } while ((p.z < MINPRESSURE) || (p.z > MAXPRESSURE));
    p.x = map(p.x, TS_MINX, TS_MAXX, 0, 240);
    p.y = map(p.y, TS_MINY, TS_MAXY, 0, 320);
    return p;
  }

  void appendChar(char c) {
    if (entrada.length() < 10) { 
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

    int col = X / 60;        
    int row = (Y - 80) / 60; 

   
    if (symbol[row][col]=="D") {
      Serial.println("Botao D (Apagar tudo)");
      clearAllChars();
      return;
    }
    if (symbol[row][col]=="C") {
      Serial.println("Botao C (Corrige 1 caractere)");
      deleteOneChar();
      return;
    }
    if (col == 3 && row >= 2) { 
      Serial.print("Botao E (Confirmar): ");
      Serial.println(entrada);
      if (entrada.length() > 0) {
        Serial.print("PIN:");
        Serial.println(entrada);
        clearAllChars();
      }
      return;
    }
    if (col == 0 && row == 3) { 
      Serial.println("Botao - (Embaralhar teclado numerico)");
      RandomMatrix();
      return;
    }

    
    addIfNumber(row, col);
  }

  void DisplayInput()
  {
    tft.fillRect(0, 0, 240, 80, WHITE); 
    int cursorY = 24;
    if (mensagemStatus.length() > 0) {
      if (mensagemStatusLinha2.length() > 0) {
        tft.fillRect(0, 0, 240, 44, corMensagemStatus);
        printCenteredX(mensagemStatus.c_str(), 4, 2, WHITE);
        printCenteredX(mensagemStatusLinha2.c_str(), 24, 2, WHITE);
        cursorY = 50;
      } else {
        tft.fillRect(0, 0, 240, 26, corMensagemStatus);
        printCenteredX(mensagemStatus.c_str(), 5, 2, WHITE);
        cursorY = 38;
      }
    } else if (protecaoEspiaoAtiva) {
      tft.fillRect(0, 0, 240, 24, RED);
      printCenteredX("ESPIAO DETECTADO!", 5, 2, WHITE);
      cursorY = 38;
    }
    tft.setCursor(10, cursorY);
    tft.setTextSize(3);
    tft.setTextColor(BLACK);
    tft.println(entrada);
  }

  void printCenteredX(const char* texto, int y, uint8_t size, uint16_t color)
  {
    int larguraTexto = strlen(texto) * 6 * size;
    int x = (tft.width() - larguraTexto) / 2;
    if (x < 0) x = 0;

    tft.setTextWrap(false);
    tft.setTextSize(size);
    tft.setTextColor(color);
    tft.setCursor(x, y);
    tft.print(texto);
    tft.setTextWrap(true);
  }

  void IntroScreen()
  {
    printCenteredX("Maquina",  120, 3, RED);
    printCenteredX("Anti-Spy", 160, 3, RED);
    printCenteredX("PUC-Rio",  220, 2, BLUE);
    delay(1800);
  }
  void draw_BoxNButtons()
  {

    tft.fillRect(0, 0, 240, 80, WHITE);

  
    tft.fillRect(0, 260, 60, 60, BLACK);
    tft.fillRect(0, 200, 60, 60, BLACK);
    tft.fillRect(0, 140, 60, 60, BLACK);
    tft.fillRect(0, 80, 60, 60, BLACK);

    tft.fillRect(120, 260, 60, 60, BLACK);
    tft.fillRect(120, 200, 60, 60, BLACK);
    tft.fillRect(120, 140, 60, 60, BLACK);
    tft.fillRect(120, 80, 60, 60, BLACK);


    for (int b = 260; b >= 80; b -= 60)
    {
      tft.fillRect(60, b, 60, 60, BLACK);
    }

   
    tft.fillRect(180, 80, 60, 60, CYAN);
    tft.fillRect(180, 140, 60, 60, BLUE);
    tft.fillRect(180, 200, 60, 120, PINK);


    for (int h = 80; h <= 320; h += 60)
    {
      if (h == 260)
        tft.drawFastHLine(0, h, 180, WHITE);
      else
        tft.drawFastHLine(0, h, 240, WHITE);
    }

    //Draw Vertical Lines
    for (int v = 0; v <= 240; v += 60)
      tft.drawFastVLine(v, 80, 240, WHITE);

   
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

   
    String txtE = symbol[2][3];
    if (txtE.length() > 0) {
      int textW = txtE.length() * 6 * 3;
      int textH = 8 * 3;
      tft.setCursor(180 + (60 - textW) / 2, 200 + (120 - textH) / 2);
      tft.print(txtE);
    }
  }

void RandomMatrix() {
  int posNums[10]; 
  int count = 0;


  for (int r = 0; r < 4; r++) {
    for (int c = 0; c < 4; c++) {
      if (isNumericChar(symbol[r][c])) {
        posNums[count++] = r * 4 + c;
      }
    }
  }

 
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

  void NotRandomMatrix()
  {

    for (int linha = 0; linha < 4; linha++) {
      for (int col = 0; col < 4; col++) {
        symbol[linha][col] = symbolOriginal[linha][col];
      }
    }
    embaralhado=false;
    draw_BoxNButtons();
    DisplayInput();
  }

  void processarComandosSerial()
  {
    if (tipoMensagemSerial != 0 && (millis() - inicioMensagemSerial > 500)) {
      tipoMensagemSerial = 0;
      bufferMensagemSerial = "";
    }
    while (Serial.available() > 0) {
      char comando = Serial.read();
      if (tipoMensagemSerial != 0) {
        if (comando == '\r') {
          continue;
        }
        if (comando == '\n') {
          if (bufferMensagemSerial.length() > 0) {
            uint16_t cor = (tipoMensagemSerial == 'B') ? GREEN : RED;
            mostrarMensagemStatus(bufferMensagemSerial.c_str(), cor, 3500);
          }
          tipoMensagemSerial = 0;
          bufferMensagemSerial = "";
        } else if (bufferMensagemSerial.length() < 42) {
          bufferMensagemSerial += comando;
        }
        continue;
      }

      if (comando == 'S') {
        protecaoEspiaoAtiva = true;
        RandomMatrix();
      } else if (comando == 'P') {
        if (!protecaoEspiaoAtiva) {
          protecaoEspiaoAtiva = true;
          DisplayInput();
        }
      } else if (comando == 'N' && protecaoEspiaoAtiva) {
        protecaoEspiaoAtiva = false;
        DisplayInput();
      } else if (comando == 'B' || comando == 'E') {
        tipoMensagemSerial = comando;
        bufferMensagemSerial = "";
        inicioMensagemSerial = millis();
      } else if (comando == 'O') {
        mostrarMensagemStatus("PIN ACEITO!", GREEN, 2500);
      } else if (comando == 'X') {
        mostrarMensagemStatus("PIN INVALIDO!", RED, 2500);
      }
    }
  }

  void checarTempoDesembaralhar()
  {
    if (!protecaoEspiaoAtiva && embaralhado && (millis() - tempoEmbaralhado >= TEMPO_DESEMBARALHAR)) {
      NotRandomMatrix();
    }
  }
