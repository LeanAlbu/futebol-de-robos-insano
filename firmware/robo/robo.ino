#include <Arduino.h>

// Pinagem do TB6612FNG, confirmada pelo operador em 02/12/2026.
constexpr uint8_t PIN_PWMA = 0;  // GPIO0
constexpr uint8_t PIN_AIN1 = 1;  // GPIO1
constexpr uint8_t PIN_AIN2 = 3;  // GPIO3
constexpr uint8_t PIN_PWMB = 4;  // GPIO4
constexpr uint8_t PIN_BIN1 = 5;  // GPIO5
constexpr uint8_t PIN_BIN2 = 6;  // GPIO6

// VCC e STBY do TB6612FNG são ligados ao 3V3; STBY não usa GPIO.
