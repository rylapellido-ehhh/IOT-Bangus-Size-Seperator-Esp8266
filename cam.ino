#include "esp_camera.h"

#define BAUDRATE 2000000
static const uint8_t MAGIC[2] = {0xAA, 0x55};

// AI Thinker pins
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

// ================================
// CURRENT CAMERA STATE
// ================================
framesize_t CURRENT_FRAME_SIZE = FRAMESIZE_QQVGA;
int CURRENT_JPEG_QUALITY = 20;

// brighter defaults
int CURRENT_BRIGHTNESS = 1;   // -2..2
int CURRENT_CONTRAST   = 1;   // -2..2
int CURRENT_SATURATION = 0;   // -2..2
int CURRENT_SHARPNESS  = 1;   // 0..3
int CURRENT_DENOISE    = 0;   // 0..8

bool AWB_ENABLED = true;
bool AEC_ENABLED = true;
bool AGC_ENABLED = true;
bool MIRROR = false;
bool FLIP = false;
bool COLORBAR = false;

int WB_MODE = 0;         // 0 auto, 1 sunny, 2 cloudy, 3 office, 4 home
int AE_LEVEL = 2;        // -5..5
int AGC_GAIN = 8;        // 0..64
int SPECIAL_EFFECT = 0;  // 0 normal, 1 negative, 2 grayscale, 3 red, 4 green, 5 blue, 6 sepia

// ================================
// APPLY ALL SETTINGS
// ================================
bool applySensorTuning(sensor_t *s) {
  if (!s) return false;

  s->set_framesize(s, CURRENT_FRAME_SIZE);
  s->set_quality(s, CURRENT_JPEG_QUALITY);

  s->set_brightness(s, CURRENT_BRIGHTNESS);
  s->set_contrast(s, CURRENT_CONTRAST);
  s->set_saturation(s, CURRENT_SATURATION);
  s->set_sharpness(s, CURRENT_SHARPNESS);
  s->set_denoise(s, CURRENT_DENOISE);

  s->set_whitebal(s, AWB_ENABLED ? 1 : 0);
  s->set_wb_mode(s, WB_MODE);

  s->set_exposure_ctrl(s, AEC_ENABLED ? 1 : 0);
  s->set_ae_level(s, AE_LEVEL);
  s->set_aec2(s, 1); // help low-light scenes

  s->set_gain_ctrl(s, AGC_ENABLED ? 1 : 0);
  s->set_agc_gain(s, AGC_GAIN);

  s->set_hmirror(s, MIRROR ? 1 : 0);
  s->set_vflip(s, FLIP ? 1 : 0);
  s->set_colorbar(s, COLORBAR ? 1 : 0);
  s->set_special_effect(s, SPECIAL_EFFECT);

  return true;
}

// ================================
// PRESETS
// ================================
void presetSpeed(sensor_t *s) {
  CURRENT_FRAME_SIZE = FRAMESIZE_96X96;
  CURRENT_JPEG_QUALITY = 40;
  CURRENT_BRIGHTNESS = 1;
  CURRENT_CONTRAST = 0;
  CURRENT_SATURATION = 0;
  CURRENT_SHARPNESS = 0;
  CURRENT_DENOISE = 0;

  AWB_ENABLED = true;
  AEC_ENABLED = true;
  AGC_ENABLED = true;
  WB_MODE = 0;
  AE_LEVEL = 2;
  AGC_GAIN = 10;
  MIRROR = false;
  FLIP = false;
  COLORBAR = false;
  SPECIAL_EFFECT = 0;

  applySensorTuning(s);
}

void presetBalanced(sensor_t *s) {
  CURRENT_FRAME_SIZE = FRAMESIZE_QQVGA;
  CURRENT_JPEG_QUALITY = 20;
  CURRENT_BRIGHTNESS = 1;
  CURRENT_CONTRAST = 1;
  CURRENT_SATURATION = 0;
  CURRENT_SHARPNESS = 1;
  CURRENT_DENOISE = 0;

  AWB_ENABLED = true;
  AEC_ENABLED = true;
  AGC_ENABLED = true;
  WB_MODE = 0;
  AE_LEVEL = 2;
  AGC_GAIN = 8;
  MIRROR = false;
  FLIP = false;
  COLORBAR = false;
  SPECIAL_EFFECT = 0;

  applySensorTuning(s);
}

void presetClear(sensor_t *s) {
  CURRENT_FRAME_SIZE = FRAMESIZE_QVGA;
  CURRENT_JPEG_QUALITY = 10;
  CURRENT_BRIGHTNESS = 1;
  CURRENT_CONTRAST = 1;
  CURRENT_SATURATION = 0;
  CURRENT_SHARPNESS = 2;
  CURRENT_DENOISE = 0;

  AWB_ENABLED = true;
  AEC_ENABLED = true;
  AGC_ENABLED = true;
  WB_MODE = 0;
  AE_LEVEL = 2;
  AGC_GAIN = 8;
  MIRROR = false;
  FLIP = false;
  COLORBAR = false;
  SPECIAL_EFFECT = 0;

  applySensorTuning(s);
}

// ================================
// CAMERA INIT
// ================================
bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;

  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;

  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;

  config.xclk_freq_hz = 16000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size   = CURRENT_FRAME_SIZE;
  config.jpeg_quality = CURRENT_JPEG_QUALITY;

  if (psramFound()) {
    config.fb_count    = 3;
    config.grab_mode   = CAMERA_GRAB_LATEST;
    config.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    config.fb_count    = 1;
    config.grab_mode   = CAMERA_GRAB_WHEN_EMPTY;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) return false;

  sensor_t *s = esp_camera_sensor_get();
  return applySensorTuning(s);
}

// ================================
// SEND FRAME
// ================================
void sendFrame(camera_fb_t *fb) {
  if (!fb || !fb->buf || fb->len == 0) return;

  uint8_t header[6];
  header[0] = MAGIC[0];
  header[1] = MAGIC[1];
  header[2] = (uint8_t)(fb->len & 0xFF);
  header[3] = (uint8_t)((fb->len >> 8) & 0xFF);
  header[4] = (uint8_t)((fb->len >> 16) & 0xFF);
  header[5] = (uint8_t)((fb->len >> 24) & 0xFF);

  Serial.write(header, 6);
  Serial.write(fb->buf, fb->len);
}

// ================================
// COMMAND HANDLER
// ================================
void handleCommands() {
  sensor_t *s = esp_camera_sensor_get();
  if (!s) return;

  while (Serial.available() > 0) {
    char c = (char)Serial.read();

    switch (c) {
    // resolution
    case '1':
      CURRENT_FRAME_SIZE = FRAMESIZE_96X96;
      s->set_framesize(s, CURRENT_FRAME_SIZE);
      break;
    case '2':
      CURRENT_FRAME_SIZE = FRAMESIZE_QQVGA;
      s->set_framesize(s, CURRENT_FRAME_SIZE);
      break;
    case '8':
      CURRENT_FRAME_SIZE = FRAMESIZE_QVGA;
      s->set_framesize(s, CURRENT_FRAME_SIZE);
      break;

    // jpeg quality
    case '3':
      CURRENT_JPEG_QUALITY = 10;
      s->set_quality(s, CURRENT_JPEG_QUALITY);
      break;
    case '4':
      CURRENT_JPEG_QUALITY = 20;
      s->set_quality(s, CURRENT_JPEG_QUALITY);
      break;
    case '5':
      CURRENT_JPEG_QUALITY = 40;
      s->set_quality(s, CURRENT_JPEG_QUALITY);
      break;

    // sharpness
    case '6':
      CURRENT_SHARPNESS = 2;
      s->set_sharpness(s, CURRENT_SHARPNESS);
      break;
    case '7':
      CURRENT_SHARPNESS = 0;
      s->set_sharpness(s, CURRENT_SHARPNESS);
      break;

    // brightness
    case '9':
      if (CURRENT_BRIGHTNESS < 2) CURRENT_BRIGHTNESS++;
      s->set_brightness(s, CURRENT_BRIGHTNESS);
      break;
    case 'a':
      if (CURRENT_BRIGHTNESS > -2) CURRENT_BRIGHTNESS--;
      s->set_brightness(s, CURRENT_BRIGHTNESS);
      break;

    // contrast
    case 'b':
      if (CURRENT_CONTRAST < 2) CURRENT_CONTRAST++;
      s->set_contrast(s, CURRENT_CONTRAST);
      break;
    case 'c':
      if (CURRENT_CONTRAST > -2) CURRENT_CONTRAST--;
      s->set_contrast(s, CURRENT_CONTRAST);
      break;

    // saturation
    case 'd':
      if (CURRENT_SATURATION < 2) CURRENT_SATURATION++;
      s->set_saturation(s, CURRENT_SATURATION);
      break;
    case 'e':
      if (CURRENT_SATURATION > -2) CURRENT_SATURATION--;
      s->set_saturation(s, CURRENT_SATURATION);
      break;

    // denoise
    case 'f':
      if (CURRENT_DENOISE < 2) CURRENT_DENOISE++;
      s->set_denoise(s, CURRENT_DENOISE);
      break;
    case 'g':
      if (CURRENT_DENOISE > 0) CURRENT_DENOISE--;
      s->set_denoise(s, CURRENT_DENOISE);
      break;

    // presets
    case 'h':
      presetSpeed(s);
      break;
    case 'i':
      presetBalanced(s);
      break;
    case 'j':
      presetClear(s);
      break;

    // mirror / flip / colorbar
    case 'k':
      MIRROR = !MIRROR;
      s->set_hmirror(s, MIRROR);
      break;
    case 'l':
      FLIP = !FLIP;
      s->set_vflip(s, FLIP);
      break;
    case 'm':
      COLORBAR = !COLORBAR;
      s->set_colorbar(s, COLORBAR);
      break;

    // auto controls
    case 'n':
      AWB_ENABLED = !AWB_ENABLED;
      s->set_whitebal(s, AWB_ENABLED);
      break;
    case 'o':
      AEC_ENABLED = !AEC_ENABLED;
      s->set_exposure_ctrl(s, AEC_ENABLED);
      break;
    case 'p':
      AGC_ENABLED = !AGC_ENABLED;
      s->set_gain_ctrl(s, AGC_ENABLED);
      break;

    // white balance mode
    case 'q':
      WB_MODE = 0;
      s->set_wb_mode(s, WB_MODE);
      break;
    case 'r':
      WB_MODE = 1;
      s->set_wb_mode(s, WB_MODE);
      break;
    case 's':
      WB_MODE = 2;
      s->set_wb_mode(s, WB_MODE);
      break;
    case 't':
      WB_MODE = 3;
      s->set_wb_mode(s, WB_MODE);
      break;
    case 'u':
      WB_MODE = 4;
      s->set_wb_mode(s, WB_MODE);
      break;

    // AE level
    case 'v':
      if (AE_LEVEL < 5) AE_LEVEL++;
      s->set_ae_level(s, AE_LEVEL);
      break;
    case 'w':
      if (AE_LEVEL > -5) AE_LEVEL--;
      s->set_ae_level(s, AE_LEVEL);
      break;

    // AGC gain
    case 'x':
      if (AGC_GAIN < 30) AGC_GAIN++;
      s->set_agc_gain(s, AGC_GAIN);
      break;
    case 'y':
      if (AGC_GAIN > 0) AGC_GAIN--;
      s->set_agc_gain(s, AGC_GAIN);
      break;

    // extra quick brightening controls
    case 'G':
      if (AGC_GAIN < 20) AGC_GAIN += 2;
      s->set_agc_gain(s, AGC_GAIN);
      break;
    case 'H':
      if (AGC_GAIN > 0) AGC_GAIN -= 2;
      s->set_agc_gain(s, AGC_GAIN);
      break;
    case 'I':
      if (AE_LEVEL < 5) AE_LEVEL++;
      s->set_ae_level(s, AE_LEVEL);
      break;
    case 'J':
      if (AE_LEVEL > -5) AE_LEVEL--;
      s->set_ae_level(s, AE_LEVEL);
      break;

    // special effects
    case 'z':
      SPECIAL_EFFECT = 0;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'A':
      SPECIAL_EFFECT = 1;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'B':
      SPECIAL_EFFECT = 2;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'C':
      SPECIAL_EFFECT = 3;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'D':
      SPECIAL_EFFECT = 4;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'E':
      SPECIAL_EFFECT = 5;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;
    case 'F':
      SPECIAL_EFFECT = 6;
      s->set_special_effect(s, SPECIAL_EFFECT);
      break;

    // full reset
    case 'R':
      CURRENT_FRAME_SIZE = FRAMESIZE_QQVGA;
      CURRENT_JPEG_QUALITY = 20;
      CURRENT_BRIGHTNESS = 1;
      CURRENT_CONTRAST = 1;
      CURRENT_SATURATION = 0;
      CURRENT_SHARPNESS = 1;
      CURRENT_DENOISE = 0;
      AWB_ENABLED = true;
      AEC_ENABLED = true;
      AGC_ENABLED = true;
      MIRROR = false;
      FLIP = false;
      COLORBAR = false;
      WB_MODE = 0;
      AE_LEVEL = 2;
      AGC_GAIN = 8;
      SPECIAL_EFFECT = 0;
      applySensorTuning(s);
      break;

      default:
        break;
    }
  }
}

// ================================
// SETUP / LOOP
// ================================
void setup() {
  Serial.begin(BAUDRATE);
  Serial.setTxBufferSize(1024);

  if (!initCamera()) {
    ESP.restart();
  }
}

void loop() {
  handleCommands();

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return;

  sendFrame(fb);
  esp_camera_fb_return(fb);
  yield();
}
