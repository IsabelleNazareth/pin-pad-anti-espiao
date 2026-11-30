/*______Import Libraries_______*/
#include <SPFD5408_Adafruit_GFX.h>    // Core graphics library
#include <SPFD5408_Adafruit_TFTLCD.h> // Hardware-specific library
#include <SPFD5408_TouchScreen.h>
/*______End of Libraries_______*/

/*______Define LCD pins (I have asigned the default values)_______*/
#define YP A3  // must be an analog pin, use "An" notation!
#define XM A2  // must be an analog pin, use "An" notation!
#define YM 9   // can be a digital pin
#define XP 8   // can be a digital pin
#define LCD_CS A3
#define LCD_CD A2
#define LCD_WR A1
#define LCD_RD A0
#define LCD_RESET A4
/*_______End of defanitions______*/

/*______Assign names to colors and pressure (painel invertido)_______*/
#define WHITE          0x0000 //Black->White
#define YELLOW         0x001F //Blue->Yellow
#define CYAN           0xF800 //Red->Cyan
#define PINK           0x07E0 //Green-> Pink
#define RED            0x07FF //Cyan -> Red
#define GREEN          0xF81F //Pink -> Green 
#define BLUE           0xFFE0 //Yellow->Blue
#define BLACK          0xFFFF //White-> Black
#define MINPRESSURE 10
#define MAXPRESSURE 1000
/*_______Assigned______*/

/*____Calibrate TFT LCD_____*/
#define TS_MINX 118
#define TS_MINY 78
#define TS_MAXX 894
#define TS_MAXY 891
/*______End of Calibration______*/

TouchScreen ts = TouchScreen(XP, YP, XM, YM, 300); //300 is the sensitivity
Adafruit_TFTLCD tft(LCD_CS, LCD_CD, LCD_WR, LCD_RD, LCD_RESET); //Start communication with LCD

String symbol[4][4] = {
  { "7", "8", "9", "D" },
  { "4", "5", "6", "C" },
  { "1", "2", "3", "E" },
  { "-", "0", "M", ""  }
};

int X, Y;
String entrada = ""; // Armazena os caracteres digitados na maquininha

void setup() {
  Serial.begin(9600);    //Use serial monitor for debugging
  tft.reset();           //Always reset at start
  tft.begin(0x9341);     // My LCD uses LIL9341 Interface driver IC
  tft.setRotation(2);    // I just roated so that the power jack faces up - optional
  tft.fillScreen(WHITE);

  IntroScreen();
  
  draw_BoxNButtons();
  DisplayInput();
}

void loop() {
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
    p = ts.getPoint(); 
    pinMode(XM, OUTPUT);
    pinMode(YP, OUTPUT);
  } while ((p.z < MINPRESSURE) || (p.z > MAXPRESSURE));
  p.x = map(p.x, TS_MINX, TS_MAXX, 0, 240);
  p.y = map(p.y, TS_MINY, TS_MAXY, 0, 320);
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

void DetectButtons()
{
  // Coluna 1 (X: 0..60) -> linhas visuais na grade:
  // Y 80..140 -> "7" | Y 140..200 -> "4" | Y 200..260 -> "1" | Y 260..320 -> "-"
  if (X > 0 && X < 60)
  {
    if (Y > 80 && Y < 140)
    { Serial.println("Botao 7"); appendChar('7'); }
    else if (Y > 140 && Y < 200)
    { Serial.println("Botao 4"); appendChar('4'); }
    else if (Y > 200 && Y < 260)
    { Serial.println("Botao 1"); appendChar('1'); }
    else if (Y > 260 && Y < 320)
    { Serial.println("Botao -"); appendChar('-'); }
  }

  // Coluna 2 (X: 60..120) -> "8", "5", "2", "0"
  if (X >= 60 && X < 120)
  {
    if (Y > 80 && Y < 140)
    { Serial.println("Botao 8"); appendChar('8'); }
    else if (Y > 140 && Y < 200)
    { Serial.println("Botao 5"); appendChar('5'); }
    else if (Y > 200 && Y < 260)
    { Serial.println("Botao 2"); appendChar('2'); }
    else if (Y > 260 && Y < 320)
    { Serial.println("Botao 0"); appendChar('0'); }
  }

  // Coluna 3 (X: 120..180) -> "9", "6", "3", "M"
  if (X >= 120 && X < 180)
  {
    if (Y > 80 && Y < 140)
    { Serial.println("Botao 9"); appendChar('9'); }
    else if (Y > 140 && Y < 200)
    { Serial.println("Botao 6"); appendChar('6'); }
    else if (Y > 200 && Y < 260)
    { Serial.println("Botao 3"); appendChar('3'); }
    else if (Y > 260 && Y < 320)
    { Serial.println("Botao M"); appendChar('M'); }
  }

  // Coluna 4 (X: 180..240) -> "D" (apaga tudo), "C" (apaga 1 caractere), "E" unificado (Y: 200..320)
  if (X >= 180 && X < 240)
  {
    if (Y > 80 && Y < 140)
    {
      Serial.println("Botao D (Apagar tudo)");
      clearAllChars();
    }
    else if (Y > 140 && Y < 200)
    {
      Serial.println("Botao C (Corrige 1 caractere)");
      deleteOneChar();
    }
    else if (Y > 200 && Y < 320)
    {
      Serial.print("Botao E (Confirmar): ");
      Serial.println(entrada);
    }
  }
}

void DisplayInput()
{
  tft.fillRect(0, 0, 240, 80, WHITE);  // Limpa area do visor
  tft.setCursor(10, 24);
  tft.setTextSize(3);
  tft.setTextColor(BLACK);
  tft.println(entrada);
}

void printCenteredX(const char* texto, int y, uint8_t size, uint16_t color)
{
  // Cada caractere na fonte padrao ocupa 6 pixels de largura * textSize
  int larguraTexto = strlen(texto) * 6 * size;
  int x = (tft.width() - larguraTexto) / 2;
  if (x < 0) x = 0;

  tft.setTextSize(size);
  tft.setTextColor(color);
  tft.setCursor(x, y);
  tft.print(texto);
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
  //Draw the Result/Input Box
  tft.fillRect(0, 0, 240, 80, WHITE);

  //Draw First Column
  tft.fillRect(0, 260, 60, 60, BLACK);
  tft.fillRect(0, 200, 60, 60, BLACK);
  tft.fillRect(0, 140, 60, 60, BLACK);
  tft.fillRect(0, 80, 60, 60, BLACK);

  //Draw Third Column  
  tft.fillRect(120, 260, 60, 60, BLACK);
  tft.fillRect(120, 200, 60, 60, BLACK);
  tft.fillRect(120, 140, 60, 60, BLACK);
  tft.fillRect(120, 80, 60, 60, BLACK);

  //Draw Second Column
  for (int b = 260; b >= 80; b -= 60)
  {
    tft.fillRect(60, b, 60, 60, BLACK);
  }

  //Draw Fourth Column (D e C normais + E unificado de Y=200 a Y=320)
  tft.fillRect(180, 80, 60, 60, CYAN);
  tft.fillRect(180, 140, 60, 60, BLUE);
  tft.fillRect(180, 200, 60, 120, PINK);

  //Draw Horizontal Lines (sem linha horizontal em Y=260 na 4a coluna)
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

  //Display keypad lables (exceto o E unificado)
  for (int j = 0; j < 4; j++) {
    for (int i = 0; i < 4; i++) {
      if (i == 3 && j >= 2) continue;
      tft.setCursor(22 + (60 * i), 100 + (60 * j));
      tft.setTextSize(3);
      tft.setTextColor(WHITE);
      tft.println(symbol[j][i]);
    }
  }

  // Centraliza o "E" no bloco unificado (X: 180..240, Y: 200..320)
  tft.setCursor(202, 250);
  tft.setTextSize(3);
  tft.setTextColor(WHITE);
  tft.println("E");
}