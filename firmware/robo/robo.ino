#include <Arduino.h>
#include <WiFi.h>
#include <cstring>
#include <initializer_list>
#include <esp_now.h>
#include <esp_wifi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

// Preencher antes de gravar em cada robô. Zero mantém os motores parados.
constexpr uint8_t ID_ROBO = 0;             // mesmo ID de time.papeis em geral.yaml
constexpr uint8_t CANAL_ESPNOW = 0;        // o mesmo canal configurado na base
constexpr uint8_t MAC_BASE[6] = {};        // MAC Wi-Fi STA exibido pela base
constexpr uint8_t LIMITE_PWM_PCT = 0;      // limite_pwm de robos.yaml × 100 (80 ou 50)
constexpr bool INVERTER_ESQUERDO = false;  // conferir na bancada
constexpr bool INVERTER_DIREITO = false;

static_assert(LIMITE_PWM_PCT <= 80, "Limite maximo de 80% para os motores de 6 V");
static_assert(CANAL_ESPNOW <= 13, "Canal ESP-NOW fora do intervalo");

// Pinagem do TB6612FNG, confirmada pelo operador em 02/12/2026.
constexpr uint8_t PIN_PWMA = 0;  // GPIO0
constexpr uint8_t PIN_AIN1 = 1;  // GPIO1
constexpr uint8_t PIN_AIN2 = 3;  // GPIO3
constexpr uint8_t PIN_PWMB = 4;  // GPIO4
constexpr uint8_t PIN_BIN1 = 5;  // GPIO5
constexpr uint8_t PIN_BIN2 = 6;  // GPIO6

// VCC e STBY do TB6612FNG são ligados ao 3V3; STBY não usa GPIO.

constexpr uint32_t TIMEOUT_MS = 100;
constexpr uint32_t FREQUENCIA_PWM = 20000;
constexpr uint8_t BITS_PWM = 8;
constexpr unsigned PWM_MAX = (1U << BITS_PWM) - 1;

struct Comando {
  int8_t esquerda;
  int8_t direita;
  uint32_t recebido_ms;
};

QueueHandle_t fila = nullptr;
Comando ultimo = {};
bool ativo = false;

void motor(uint8_t pwm, uint8_t in1, uint8_t in2, int velocidade) {
  ledcWrite(pwm, 0);
  digitalWrite(in1, velocidade > 0 ? HIGH : LOW);
  digitalWrite(in2, velocidade < 0 ? HIGH : LOW);
  const unsigned duty = abs(velocidade) * LIMITE_PWM_PCT * PWM_MAX / 10000;
  ledcWrite(pwm, duty);
}

void aplicar(int esquerda, int direita) {
  motor(PIN_PWMA, PIN_AIN1, PIN_AIN2, INVERTER_ESQUERDO ? -esquerda : esquerda);
  motor(PIN_PWMB, PIN_BIN1, PIN_BIN2, INVERTER_DIREITO ? -direita : direita);
}

void receber(const esp_now_recv_info_t *info, const uint8_t *dados, int tamanho) {
  if (memcmp(info->src_addr, MAC_BASE, sizeof(MAC_BASE)) != 0 ||
      tamanho < 5 || tamanho > 250 || dados[0] != 0xAA || dados[1] != 0x55 ||
      tamanho != 5 + 3 * dados[3]) {
    return;
  }

  uint8_t checksum = 0;
  for (int i = 2; i < tamanho - 1; ++i) {
    checksum ^= dados[i];
  }
  if (checksum != dados[tamanho - 1]) {
    return;
  }

  Comando comando = {0, 0, millis()};
  bool encontrado = false;
  for (int i = 4; i < tamanho - 1; i += 3) {
    if (dados[i] != ID_ROBO) {
      continue;
    }
    const int8_t esquerda = static_cast<int8_t>(dados[i + 1]);
    const int8_t direita = static_cast<int8_t>(dados[i + 2]);
    if (encontrado || esquerda < -100 || esquerda > 100 || direita < -100 || direita > 100) {
      return;
    }
    comando.esquerda = esquerda;
    comando.direita = direita;
    encontrado = true;
  }
  xQueueOverwrite(fila, &comando);
}

void setup() {
  Serial.begin(115200);
  for (uint8_t pino : {PIN_AIN1, PIN_AIN2, PIN_BIN1, PIN_BIN2, PIN_PWMA, PIN_PWMB}) {
    pinMode(pino, OUTPUT);
    digitalWrite(pino, LOW);
  }
  if (!ledcAttach(PIN_PWMA, FREQUENCIA_PWM, BITS_PWM) ||
      !ledcAttach(PIN_PWMB, FREQUENCIA_PWM, BITS_PWM)) {
    Serial.println("Falha ao configurar PWM");
    return;
  }
  aplicar(0, 0);

  constexpr uint8_t mac_vazio[6] = {};
  if (!ID_ROBO || !CANAL_ESPNOW || !LIMITE_PWM_PCT ||
      memcmp(MAC_BASE, mac_vazio, sizeof(MAC_BASE)) == 0) {
    Serial.println("Defina ID_ROBO, CANAL_ESPNOW, MAC_BASE e LIMITE_PWM_PCT");
    return;
  }

  fila = xQueueCreate(1, sizeof(Comando));
  if (!fila || !WiFi.mode(WIFI_STA) ||
      esp_wifi_set_channel(CANAL_ESPNOW, WIFI_SECOND_CHAN_NONE) != ESP_OK ||
      esp_now_init() != ESP_OK || esp_now_register_recv_cb(receber) != ESP_OK) {
    Serial.println("Falha ao inicializar a recepcao ESP-NOW");
    return;
  }
  Serial.printf("Robo %u pronto no canal %u\n", ID_ROBO, CANAL_ESPNOW);
}

void loop() {
  const bool recebido = fila && xQueueReceive(fila, &ultimo, 0) == pdTRUE;
  if ((ativo || recebido) && millis() - ultimo.recebido_ms >= TIMEOUT_MS) {
    aplicar(0, 0);
    ativo = false;
  } else if (recebido) {
    aplicar(ultimo.esquerda, ultimo.direita);
    ativo = ultimo.esquerda != 0 || ultimo.direita != 0;
  }
  delay(1);
}
