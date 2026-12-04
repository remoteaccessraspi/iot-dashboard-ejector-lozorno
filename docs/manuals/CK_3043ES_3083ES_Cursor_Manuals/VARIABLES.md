# Variables and mapping — suggested software contract

The names below are **our integration convention**, not register names specified by Chengkong.

| Name | Type | Meaning |
|---|---|---|
| `rtd_temp_0_c` … `rtd_temp_3_c` | float or null | CK-3043ES channels 0–3 |
| `rtd_temp_0_c` … `rtd_temp_7_c` | float or null | CK-3083ES channels 0–7 |
| `rtd_raw_0` … `rtd_raw_7` | int or null | Original 16-bit register data |
| `rtd_comm_ok` | bool | Last Modbus request succeeded |
| `rtd_last_success_utc` | datetime or null | Timestamp of last successful poll |
| `rtd_error` | str or null | Latest communication/validation error |

Example YAML **application-level configuration**, not device registers:

This plant uses Modbus RTU on the shared RS485 bus. Ethernet is not used. `modbus.method` in `config/common.yaml` is not read; the client is always RTU. The slave and registers are in `config/devices/ck_3083es_8ch.yaml`.

```yaml
modbus:
  method: rtu
  slaves:
    "CK-3083ES_8CH": 2
  registers:
    "CK-3083ES_8CH":
      function: holding_registers
      address: 2
      count: 8
      scale: 0.1
      signed: true
```

## Decoder

```python
def signed16(raw: int) -> int:
    if not 0 <= raw <= 0xFFFF:
        raise ValueError('Not a 16-bit register')
    return raw - 0x10000 if raw & 0x8000 else raw

def decode_temperature_c(raw: int) -> float:
    return signed16(raw) / 10.0
```

Keep register index and physical sensor label separately configurable. On communication error, set current measurement to null/invalid and do not silently reuse an old value as current.
