# Digitálne dvojča pre autonómnu / kooperatívnu dopravu

## Prehľad
Tento repozitár obsahuje moju aktuálnu implementáciu digitálneho dvojčaťa vytváraného v rámci diplomovej práce. Model je postavený nad kombináciou VaN3Twin / ns-3 / SUMO a je zameraný na príjem telemetrie zo simulovaných vozidiel, výpočet bezpečnostných metrík a experimentovanie s jednoduchými zásahmi digitálneho dvojčaťa do správania vozidiel.

Aktuálna verzia sa sústreďuje najmä na longitudinal safety v jednom jazdnom pruhu, konkrétne na:
- headway,
- TTC,
- DRAC,
- celkové riziko

## Architektúra riešenia
Implementácia pozostáva z troch hlavných častí:

1. **Python DT server**
   - prijíma mapu cez HTTP,
   - následne prechádza do UDP režimu,
   - prijíma telemetriu od vozidiel,
   - udržiava aktuálny stav vozidiel,
   - počíta bezpečnostné metriky,
   - vyhodnocuje riziko,
   - odosiela jednoduché riadiace správy späť vozidlám. 

2. **ns-3 / VaN3Twin klientská aplikácia vo vozidle**
   - získava stav vozidla zo SUMO/TraCI,
   - posiela telemetriu digitálnemu dvojčaťu cez UDP,
   - prijíma riadiace príkazy zo servera,
   - aktuálne podporuje správu typu `SLOW`, ktorá aplikuje rýchlostný override cez TraCI `setSpeed(...)`. 



## Obsah repozitára
- `python_dt/` – Python implementácia digitálneho dvojčaťa
- `ns3_files/` – upravené alebo doplnené ns-3 / VaN3Twin súbory
- `sumo/` – SUMO sieť, route súbory a voliteľne ukážkové výstupy
- `docs/` – pomocná dokumentácia k architektúre a experimentom

## Súbory v repozitári
### Python časť
- `python_dt/digital_twin_server.py`  
  Hlavný Python server digitálneho dvojčaťa. Obsahuje triedy `Vehicle` a `DigitalTwin`, logiku príjmu telemetrie, výpočet metrík a odosielanie príkazov vozidlám. 

### ns-3 / VaN3Twin časť
- `ns3_files/digital-twin-client-app.cpp`
- `ns3_files/digital-twin-client-app.h`  
  Klientská aplikácia typu `Application`, ktorá beží vo vozidle, komunikuje s DT serverom a využíva TraCI na získanie stavu vozidla a aplikáciu zásahov. Tieto súbory je potrebné vložiť do VaN3Twin/ns-3-dev/src/automotive/model.
  

- `ns3_files/v2v-cam-exchange-sionna-nrv2x.cc`  
  Hlavný experimentálny scenár používaný na spúšťanie simulácie.

### SUMO časť
- `sumo/bidirectional_intersection.net.xml`
- `sumo/bidirectional_intersection.rou.xml`
- `sumo/bidirectional_intersection.sumocfg`  
  SUMO sieť, routovanie a konfigurácia scenára. V aktuálnom nastavení sa sieť a route načítavajú z cesty `src/automotive/examples/sumo_files_v2v_map/...`.


