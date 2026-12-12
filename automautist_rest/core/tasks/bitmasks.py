#################### ########### ######## ####### ####### ###### ## * ..
####### AutoMAutist - Digital Autism Assistant, Coach and Caretaker       d..
######       .                                                        *  d8..
##### e            d8 *            e    e  .   e        +   8   ,e  d8   d8 *
#### d8b   88__88_d88__ e88~-_    d8b  d8b    d8b__ 88 ____d8____"_d88 __d8__
### /Y88b  88  88 888  d888   i  d888bdY88b  /Y8b   88  88 88   88 C8    88 .
## /  Y88b 88  88 888  8888   | / Y88Y Y888b/  Y8b  88  88 88   88 Y8b   88 *
# /____Y88b88  88 888  Y888   '/   YY   Y8b/____Y8b 88  88 88   88  88D  88 .
#/      Y88"8_-88 "88_/ "88_-~/      *   Y/8b    \Yb"8_-88 "8_/ 8\_8P   "8_/
#        \        +          /           /.......
#
#        +                       https://github.com/gowildchild/AutoMAutist
#               Copyright (c)2009-2026 by Gunther Voet, All Rights Reserved
############################################################## #  #   #  *  .
# Released under strict Non-Commercial Open-Source License Terms.
from dataclasses import dataclass
from enum import IntFlag
import zlib


class TaskSnoozeParameters(IntFlag):
    NO_EXTRA_DETAILS    = 0
    SNOOZE_ALLOWED      = 1 << 0   # 1
    SNOOZE_AUTOMATIC    = 1 << 1   # 2
    SNOOZE_MAXIMUM      = 1 << 2   # 4
    SNOOZE_NAG          = 1 << 3   # 8
    SNOOZE_LOCKED       = 1 << 4   # 16
    ALERT_MAX_NAGGING   = 1 << 5   # 32
    ALERT_MAX_SECONDARY = 1 << 6   # 64
    ALERT_REQUIRES_2FA  = 1 << 7   # 128
    ALERT_REQUIRES_3FA  = 1 << 8   # 256
    ALERT_LOG_ACTIONS   = 1 << 9   # 512
    ALERT_KEEP_HIGH     = 1 << 10  # 1024
    ALERT_CLEAR_ACK     = 1 << 11  # 2048
    ALERT_DISCRETE_ACK  = 1 << 12  # 4096
    ALERT_ON_DASHBOARD  = 1 << 13  # 8192
    ALERT_DELIVERY_ERR  = 1 << 14  # 16384
    SNOOZE_SUPER        = 1 << 15  # 32768: Allow extended SuperSnooze pause
    ALERT_RECURRING     = 1 << 16  # 65536: Auto-requeue next cycle after clear/retire
    ALERT_RETIRE_ACK    = 1 << 17  # 131072: Retire current overdue cycle cleanly on ack
    ALERT_CLEAR_CONFIRM = 1 << 18  # 262144: Require explicit second confirmation before clearing


class TaskAlertChannel(IntFlag):
    NONE            = 0
    ALERT_VISUAL    = 1 << 0   # 1: lights
    ALERT_HMI       = 1 << 1   # 2: displays and devices
    ALERT_TEXT      = 1 << 2   # 4: pushover / text provider
    ALERT_AUDIAL    = 1 << 3   # 8: sound file
    ALERT_VOICE     = 1 << 4   # 16: voice / TTS message
    ALERT_REST      = 1 << 5   # 32: REST API (e.g. Home Assistant)
    ALERT_WEBHOOK   = 1 << 6   # 64: outbound webhook
    ALERT_MQTT      = 1 << 7   # 128: MQTT / Zigbee2MQTT
    ALERT_DELIVERED = 1 << 8   # 256: delivery confirmed flag
    TRIGGER_SRC     = 1 << 9   # 512: source trigger entities/events
    TRIGGER_DST     = 1 << 10  # 1024: destination target entities/actions
    TRIGGER_ACK     = 1 << 11  # 2048: acknowledgment trigger sources


class TaskSnoozeTime(IntFlag):
    NONE              = 0
    NAG_TIME_MIN      = 1 << 0   # 1: 0 = (bits * 4) sec | 1 = (bits * 10) min (10..150m)
    NAG_TIME_BIT1     = 1 << 1   # 2  (1)
    NAG_TIME_BIT2     = 1 << 2   # 4  (2)
    NAG_TIME_BIT3     = 1 << 3   # 8  (4)
    NAG_TIME_BIT4     = 1 << 4   # 16 (8)
    NAG_MAX_BIT1      = 1 << 5   # 32 (1) -> 4-bit max count 0..15 (0 = infinite)
    NAG_MAX_BIT2      = 1 << 6   # 64 (2)
    NAG_MAX_BIT3      = 1 << 7   # 128 (4)
    NAG_MAX_BIT4      = 1 << 8   # 256 (8)
    SNOOZE_RESET_HOUR = 1 << 9   # 512: 0 = 15m units | 1 = 1h units (1..24h)
    SNOOZE_RESET_BIT1 = 1 << 10  # 1024 (1)
    SNOOZE_RESET_BIT2 = 1 << 11  # 2048 (2)
    SNOOZE_RESET_BIT3 = 1 << 12  # 4096 (4)
    SNOOZE_RESET_BIT4 = 1 << 13  # 8192 (8)
    SNOOZE_RESET_BIT5 = 1 << 14  # 16384 (16)

    @property
    def nag_interval_seconds(self) -> int:
        raw = (int(self) >> 1) & 0x0F
        if raw == 0:
            return 0
        return (raw * 10 * 60) if (self & TaskSnoozeTime.NAG_TIME_MIN) else (raw * 4)

    @property
    def max_snoozes(self) -> int:
        return (int(self) >> 5) & 0x0F  # 0 = infinite, 1..15 = cap

    @property
    def cooldown_minutes(self) -> int:
        raw = (int(self) >> 10) & 0x1F
        if self & TaskSnoozeTime.SNOOZE_RESET_HOUR:
            hours = min(raw, 24)
            return hours * 60
        return raw * 15

def format_human_duration(seconds: int) -> str:
    """Returns '<1m', '24m', '1h 15m', or '2d 3h 10m'."""
    secs = max(0, int(seconds))
    if secs < 60:
        return "<1m"
    total_mins, _ = divmod(secs, 60)
    days, rem_mins = divmod(total_mins, 1440)
    hours, mins = divmod(rem_mins, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins or not parts:
        parts.append(f"{mins}m")
    return " ".join(parts)



@dataclass
class SnoozeTokenData:
    last_alert_ts: int = 0
    snooze_params: int = 0
    last_ack_ts: int = 0
    last_snooze_ts: int = 0
    snooze_time: int = 0
    ch_alarm: int = 0
    ch_snooze: int = 0
    ch_maximum: int = 0
    ch_secondary: int = 0
    cooldown_raw: int = 0
    delivered_nibble: int = 0   # Y1 (0..15)
    acked_nibble: int = 0       # Y2 (0..15)

    @staticmethod
    def _calc_checksum(body: str) -> int:
        return zlib.crc32(body.encode("ascii")) & 0xFF

    def encode(self) -> str:
        body = (
            f"{self.last_alert_ts & 0xFFFFFFFF:08X}-"
            f"{self.snooze_params & 0xFFFFFFFF:08X}-"
            f"{self.last_ack_ts & 0xFFFFFFFF:08X}-"
            f"{self.last_snooze_ts & 0xFFFFFFFF:08X}-"
            f"{self.snooze_time & 0xFFFF:04X}-"
            f"{self.ch_alarm & 0xFFF:03X}-"
            f"{self.ch_snooze & 0xFFF:03X}-"
            f"{self.ch_maximum & 0xFFF:03X}-"
            f"{self.ch_secondary & 0xFFF:03X}-"
            f"{self.cooldown_raw & 0xFFFF:04X}"
        )
        xx = self._calc_checksum(body)
        y1 = self.delivered_nibble & 0x0F
        y2 = self.acked_nibble & 0x0F
        return f"{body}-{xx:02X}{y1:01X}{y2:01X}"

    @classmethod
    def decode(cls, token: str) -> "SnoozeTokenData":
        parts = token.strip().upper().split("-")
        if len(parts) != 11 or len(parts[10]) != 4:
            raise ValueError("Malformed snooze token structure")
        body = "-".join(parts[:10])
        tail = parts[10]
        expected_xx = cls._calc_checksum(body)
        actual_xx = int(tail[:2], 16)
        if expected_xx != actual_xx:
            raise ValueError(f"Snooze token checksum mismatch (expected {expected_xx:02X}, got {actual_xx:02X})")
        return cls(
            last_alert_ts=int(parts[0], 16),
            snooze_params=int(parts[1], 16),
            last_ack_ts=int(parts[2], 16),
            last_snooze_ts=int(parts[3], 16),
            snooze_time=int(parts[4], 16),
            ch_alarm=int(parts[5], 16),
            ch_snooze=int(parts[6], 16),
            ch_maximum=int(parts[7], 16),
            ch_secondary=int(parts[8], 16),
            cooldown_raw=int(parts[9], 16),
            delivered_nibble=int(tail[2], 16),
            acked_nibble=int(tail[3], 16),
        )
