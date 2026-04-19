# Digitálne dvojča pre autonómnu / kooperatívnu dopravu

## Prehľad
Tento repozitár obsahuje aktuálnu implementáciu digitálneho dvojčaťa vytváraného v rámci diplomovej práce. Riešenie je postavené nad kombináciou **VaN3Twin / ns-3 / SUMO** a je zamerané na príjem telemetrie zo simulovaných vozidiel, výpočet bezpečnostných metrík a experimentovanie so zásahmi digitálneho dvojčaťa do správania vozidiel.

Aktuálna verzia sa sústreďuje najmä na **longitudinal safety** v jednom jazdnom pruhu, konkrétne na:
- headway,
- TTC,
- DRAC,
- celkové riziko,
- detekciu look-ahead hazardu,
- experimentovanie s preventívnymi a núdzovými zásahmi digitálneho dvojčaťa.

---

## Architektúra riešenia
Implementácia pozostáva z troch hlavných častí:

1. **Python DT server**
   - prijíma mapu cez HTTP,
   - následne prechádza do UDP režimu,
   - prijíma telemetriu od vozidiel,
   - udržiava aktuálny stav vozidiel,
   - počíta bezpečnostné metriky,
   - vyhodnocuje riziko,
   - deteguje situácie typu look-ahead hazard,
   - odosiela jednoduché riadiace správy späť vozidlám.

2. **ns-3 / VaN3Twin klientská aplikácia vo vozidle**
   - získava stav vozidla zo SUMO/TraCI,
   - posiela telemetriu digitálnemu dvojčaťu cez UDP,
   - prijíma riadiace príkazy zo servera,
   - aplikuje zásahy cez TraCI.

3. **SUMO scenáre**
   - definujú cestnú sieť, typy vozidiel a ich pohyb,
   - slúžia na testovanie rôznych modelových situácií,
   - aktuálne sa používajú najmä scenáre:
     - náhle brzdenie / reťazový konflikt,
     - pomalé vozidlo na ceste.

---

## Obsah repozitára
- `python_dt/` – Python implementácia digitálneho dvojčaťa
- `ns3_files/` – upravené alebo doplnené ns-3 / VaN3Twin súbory
- `sumo/` – SUMO siete, route súbory a konfigurácie scenárov
- `docs/` – pomocná dokumentácia k architektúre a experimentom

---

## Súbory v repozitári

### Python časť
Python server bol refaktorovaný z jedného veľkého súboru na modulárnu štruktúru:

```text
python_dt/digital_twin/
├── main.py
├── config.py
├── vehicle.py
├── digital_twin.py
├── http_server.py
└── udp_server.py
