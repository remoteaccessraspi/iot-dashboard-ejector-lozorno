# CK-7082E — konfigurácia komunikácie

Zdroj: Vr1.1, str. 6–9.

## Modbus RTU
- RS485: svorka 19 `B` (negatívna), svorka 20 `A` (pozitívna).
- Predvolené: **9600 baud, 8N1, slave adresa 1** (str. 8).
- Adresy slave: 1–247; podporované rýchlosti 1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200 bps.
- Manuál spomína zmenu adresy/rýchlosti príkazmi, ale neobsahuje konkrétne zapisovacie registre/príkazy. Bez dokumentácie výrobcu ich nevymýšľaj.

## Modbus TCP
- Dva ethernetové porty s kaskádovaním (str. 7), štandardný Modbus TCP.
- **Predvolená IP adresa, port a postup zmeny IP nie sú v tomto PDF uvedené.** Port 502 je bežný štandard Modbus TCP, nie explicitne potvrdený údaj tohto manuálu.
- Pred pripojením over IP adresu na fyzickom zariadení alebo v dokumentácii výrobcu; nepovažuj `192.168.1.30` za overený údaj CK-7082E.
- Unit ID 1 je použité v ukážke Modbus TCP (str. 9); podľa konkrétnej konfigurácie over na zariadení.

## Príklad YAML (tento systém)

Zapojenie je Modbus RTU na spoločnej RS485. Ethernet z kapitoly vyššie sa nepoužíva. Kľúč `modbus.method` v `config/common.yaml` Python nečíta, klient je vždy RTU. Slave a registre sú v `config/devices/ck_7082e_8ch.yaml`.

```yaml
modbus:
  method: rtu
  slaves:
    "CK-7082E_8CH": 3
  registers:
    "CK-7082E_8CH":
      function: holding_registers
      address: 96
      count: 8
      scale: 0.001
      signed: true
```

Konfiguračný príklad nie je príkaz na zmenu nastavení samotného modulu.
