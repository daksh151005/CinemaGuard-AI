#ifndef PROTOCOL_H
#define PROTOCOL_H

#include <Arduino.h>
#include "hardware.h"

struct InboundMessage {
  String type;
  String state;
  String event_id;
  String device;
  String seat;
  float confidence;
  bool buzzer;
  bool valid;
};

void protocolInit(unsigned long baudrate = 115200);
bool readInboundMessage(InboundMessage& msg);

void sendStatus(SystemState state, bool irActive = false);
void sendButtonEvent(const char* buttonName);
void sendIREvent(bool irActive, int rawVal);
void sendHeartbeat();
void sendError(const char* errorCode);

#endif
