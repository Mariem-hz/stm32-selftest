# STM32 Self-Test Framework: Loopback Validation and Fault Injection

Cahier des charges fonctionnel et technique, et README global du projet.

| | |
|---|---|
| Auteure | Mariem Hizem |
| Carte | STM32F4DISCOVERY (STM32F407VGT6) |
| Période | novembre 2026 (J0 le 23/11, fin avant le 30/11/2026) |
| Statut | En cours. Les valeurs entre crochets `[..]` sont des mesures à remplir avec les résultats réels. |

---

## 1. Présentation

### 1.1 Objectif
Prouver, par des tests automatiques, qu'un firmware STM32 se comporte correctement. La carte est câblée en boucle (ses sorties alimentent ses propres entrées) : la même puce est à la fois le système testé et l'instrument de mesure. Un PC pilote l'ensemble en Python/pytest via UART et produit un rapport où chaque test est relié à une exigence.

### 1.2 Ce que le projet démontre
- Une chaîne de test complète : exigences, cas de test, exécution, rapport.
- Des tests négatifs et de l'injection de pannes (trames corrompues, commandes inconnues, trames tronquées).
- Des mesures réelles sur le matériel (latence, linéarité, rapport cyclique), sans chiffre inventé.

### 1.3 Périmètre
Dans le projet : firmware de la Discovery F407, bibliothèque Python côté PC, suites pytest, documentation, rapport HTML/JUnit.
Hors périmètre : instrument de mesure externe, banc de test multi-cartes, projet TinyML sur ESP32 (projet 2, plus tard).

### 1.4 Matériel et outils
| Élément | Détail |
|---|---|
| Carte | STM32F4DISCOVERY (le ST-LINK embarqué sert au débogage, il n'a pas de port COM virtuel) |
| Lien PC | Module USB-UART FT232RL réglé en 3,3 V, relié à USART2 (PA2/PA3) |
| Fils | 3 cavaliers de boucle (GPIO, PWM, DAC/ADC) |
| Firmware | C, STM32CubeIDE/CubeMX, HAL |
| PC | Python 3, pyserial, pytest, pytest-html |

---

## 2. Architecture

```
 PC (Python, pytest, pyserial)
        |  UART 115200 8N1 (trames binaires + CRC16)
        v
 STM32F407 (firmware sous test + boucles de câblage)
   GPIO out  PD0 ---------> PD1 (EXTI1)      : état et latence d'interruption
   PWM       PE9 (TIM1_CH1) -> PE5 (TIM9_CH1) : fréquence et rapport cyclique
   DAC       PA4 ---------> PA1 (ADC1_IN1)   : linéarité, offset, gain
   UART      PA2/PA3 <-----> FT232RL <-----> PC
```
Câblage détaillé et configuration CubeMX : [docs/WIRING.md](docs/WIRING.md).
Le protocole : [docs/PROTOCOL.md](docs/PROTOCOL.md).

Principe de fonctionnement : le PC envoie une commande, le firmware l'exécute sur le matériel, mesure le résultat par la boucle et renvoie une réponse. pytest compare cette réponse à l'attendu.

---

## 3. Cahier des charges fonctionnel

### 3.1 Fonctions du firmware
| ID | Fonction | Commande |
|---|---|---|
| F1 | Donner la version du firmware | GET_VERSION (0x01) |
| F2 | Écrire un niveau sur la sortie GPIO | GPIO_WRITE (0x02) |
| F3 | Relire le niveau par la boucle | GPIO_READ (0x03) |
| F4 | Mesurer la latence d'interruption EXTI | GPIO_LATENCY (0x04) |
| F5 | Générer un PWM (fréquence, rapport cyclique) | PWM_SET (0x10) |
| F6 | Mesurer le rapport cyclique reçu en capture | PWM_MEASURE (0x11) |
| F7 | Écrire une valeur sur le DAC (12 bits) | DAC_SET (0x20) |
| F8 | Lire l'ADC (12 bits) | ADC_READ (0x21) |
| F9 | Réinitialiser le firmware | RESET (0x30) |
| F10 | Rejeter proprement toute trame invalide avec un code de statut | toutes |

### 3.2 Fonctions côté PC
| ID | Fonction |
|---|---|
| P1 | Coder et décoder les trames (module `host/frame.py`) |
| P2 | Gérer la liaison série, la numérotation SEQ et les timeouts (`host/link.py`) |
| P3 | Exécuter les suites de test et marquer chaque test avec son exigence |
| P4 | Générer un rapport HTML et JUnit avec la correspondance exigence / test / résultat |
| P5 | Envoyer des octets bruts pour l'injection de pannes |

### 3.3 Exigences testables (traçabilité)
Les seuils marqués `[..]` sont à fixer après les premières mesures réelles, puis écrits ici avant la campagne finale.

| ID | Exigence | Suite |
|---|---|---|
| REQ-PROTO-01 | Une trame avec CRC invalide est rejetée avec BAD_CRC. | Protocole |
| REQ-PROTO-02 | Une commande inconnue renvoie UNKNOWN_CMD. | Protocole |
| REQ-PROTO-03 | Une longueur hors de 1..64 renvoie BAD_LEN. | Protocole |
| REQ-PROTO-04 | La réponse reprend le SEQ de la requête et CMD OR 0x80. | Protocole |
| REQ-GPIO-01 | GPIO_READ relit le dernier niveau écrit par GPIO_WRITE (boucle). | GPIO |
| REQ-GPIO-02 | La latence EXTI est mesurée et renvoyée en microsecondes. | GPIO |
| REQ-PWM-01 | Le rapport cyclique mesuré est dans ±[..] % du rapport demandé. | PWM |
| REQ-PWM-02 | Les rapports 0 % et 100 % sont détectés (absence de fronts). | PWM |
| REQ-PWM-03 | Un paramètre PWM hors plage renvoie BAD_PARAM. | PWM |
| REQ-ADC-01 | La lecture ADC suit la valeur DAC à ±[..] LSB. | ADC/DAC |
| REQ-ADC-02 | Offset et gain sont mesurés sur toute la plage et rapportés. | ADC/DAC |
| REQ-ROB-01 | Après une trame tronquée, le firmware se resynchronise (timeout RX). | Robustesse |
| REQ-ROB-02 | Après une rafale de trames invalides, une trame valide est traitée. | Robustesse |

### 3.4 Techniques de test utilisées
Analyse des valeurs limites (PWM 0, 1, 50, 99, 100 % ; DAC 0 et 4095), classes d'équivalence, tests négatifs, injection de pannes, répétition pour la stabilité.
Note : certains termes viennent du programme ISTQB que j'ai préparé. Je n'ai pas passé l'examen de certification.

---

## 4. Cahier des charges technique

### 4.1 Protocole UART
Trame : `SOF 0xA5 | LEN | SEQ | CMD | DATA | CRC16`

| Champ | Taille | Description |
|---|---|---|
| SOF | 1 | 0xA5 |
| LEN | 1 | longueur de CMD + DATA, 1..64 |
| SEQ | 1 | numéro de séquence, repris dans la réponse |
| CMD | 1 | identifiant de commande |
| DATA | 0..63 | arguments |
| CRC16 | 2 | CRC-16/CCITT-FALSE, octet de poids fort en premier |

- CRC : polynôme 0x1021, init 0xFFFF, calculé sur LEN..DATA. Valeur de contrôle pour `"123456789"` : 0x29B1.
- Réponse : CMD = requête OR 0x80. Le premier octet de DATA est le statut.
- Statuts : OK 0, BAD_CRC 1, BAD_LEN 2, UNKNOWN_CMD 3, BAD_PARAM 4, BUSY 5.
- Liaison : 115200 bauds, 8N1, sans contrôle de flux.

| Commande | ID | DATA de la requête | DATA de la réponse (après le statut) |
|---|---|---|---|
| GET_VERSION | 0x01 | aucune | major, minor |
| GPIO_WRITE | 0x02 | niveau (0/1) | aucune |
| GPIO_READ | 0x03 | aucune | niveau |
| GPIO_LATENCY | 0x04 | aucune | latence en µs (u16) |
| PWM_SET | 0x10 | freq_hz (u16), duty_permille (u16) | aucune |
| PWM_MEASURE | 0x11 | aucune | duty_permille mesuré (u16) |
| DAC_SET | 0x20 | valeur (12 bits) | aucune |
| ADC_READ | 0x21 | aucune | valeur (12 bits) |
| RESET | 0x30 | aucune | aucune |

Le format exact des champs multi-octets (ordre des octets) est fixé dans `docs/PROTOCOL.md` et doit y rester la référence unique.

### 4.2 Firmware
- `firmware/protocol.{h,c}` : parseur et encodeur de trames, sans dépendance au HAL. Il se compile aussi sur PC (gcc) pour être comparé octet par octet au codec Python.
- Réception UART par interruption avec tampon circulaire. Un timeout de réception remet le parseur à zéro (`proto_reset`) pour les trames tronquées.
- Interpréteur de commandes : une table associe chaque CMD à une fonction. Toute erreur renvoie un statut, jamais de silence ni de blocage.
- Mesure de latence : compteur DWT CYCCNT à 168 MHz (résolution 5,95 ns), de l'écriture de PD0 jusqu'à l'entrée dans le handler EXTI1.
- PWM : TIM1_CH1 en sortie. Capture sur TIM9 en mode PWM-input (période et largeur d'impulsion). À 0 % et 100 % il n'y a pas de fronts : le firmware détecte l'absence de fronts et lit le niveau de PE5.
- DAC/ADC : DAC 12 bits sur PA4, ADC1 canal 1 sur PA1, conversion unique par logiciel.
- Horloge : HSE 8 MHz, PLL à 168 MHz.

### 4.3 Côté PC
- `host/protocol.py` : constantes partagées (commandes, statuts).
- `host/frame.py` : encodage, décodage, CRC, exceptions de trame.
- `host/link.py` : liaison pyserial, SEQ automatique, `send_raw` pour l'injection de pannes. À valider sur la vraie carte.
- `tests/` : un fichier par suite. `conftest.py` ajoute l'option `--port` et copie le marqueur `req` dans le rapport.

### 4.4 Contraintes
- Niveaux logiques 3,3 V uniquement (module FT232 en 3,3 V).
- Tension de référence de l'ADC : à mesurer au multimètre et à noter, sans la supposer égale à 3,3 V.
- Broches à éviter sur la Discovery : LEDs (PD12-15), codec audio (PB6, PB9, PC7, PC10, PC12), microphone (PB10), bouton (PA0).
- Pas de dépendance externe au-delà de pyserial, pytest et pytest-html.

### 4.5 Limite connue
PWM, capture, DAC et ADC partagent la même horloge puce, donc la précision absolue de fréquence n'est pas vérifiée de façon indépendante. Le projet valide le rapport cyclique, la linéarité, la latence et le comportement du protocole. Pour une référence absolue, il faudrait un analyseur logique externe.

---

## 5. Plan de test

| Suite | Contenu | Techniques |
|---|---|---|
| Protocole | trames valides et invalides, CRC, LEN, commande inconnue, SEQ | tests négatifs, injection de pannes |
| GPIO | écriture/relecture, latence EXTI | valeurs limites |
| PWM | rapport 0/1/50/99/100 %, plage de fréquence, paramètres invalides | valeurs limites, classes d'équivalence |
| ADC/DAC | linéarité, offset et gain sur la plage complète | valeurs limites, statistiques |
| Robustesse | trame tronquée, rafale invalide, reprise après RESET | stress, injection de pannes |

Critères d'acceptation : toutes les exigences du §3.3 ont au moins un test, tous les tests passent, une campagne de stabilité est répétée 10 fois sans échec aléatoire.

---

## 6. Métriques (mesurées, jamais inventées)
| Métrique | Valeur |
|---|---|
| Nombre de cas de test / taux de réussite | [..] |
| Latence EXTI max / moyenne | [..] µs |
| Erreur de linéarité DAC → ADC | [..] LSB |
| Erreur de rapport cyclique PWM | [..] % |
| Taux d'erreur UART à 115200 bauds | [..] |
| Bugs trouvés et corrigés dans le firmware | [..] |

---

## 7. Planning
| Jour | Contenu |
|---|---|
| J0 (23/11) | Protocole Python/C, 40 tests PC réussis (3 tests matériel ignorés) |
| J1 (24/11) | Carte et UART, projet CubeIDE, premier commit, écho USART |
| J2 (25/11) | Intégration du protocole, interpréteur, 3 tests matériel, journal des bugs |
| J3 (26/11) | Boucle GPIO, GPIO_WRITE/READ, GPIO_LATENCY, tests |
| J4 (27/11) | PWM_SET, PWM_MEASURE, tests |
| J5 (28/11) | DAC_SET, ADC_READ, tests de linéarité |
| J6 (29/11) | Injection de pannes, corrections, rapport HTML/JUnit, stabilité × 10 |
| J7 (30/11) | Métriques, README final, vidéo de démo, nettoyage GitHub |

Ordre de coupe en cas de retard : stabilité × 10, puis suite DAC/ADC, puis vidéo (remplacée par des captures d'écran).

### Risques
| Risque | Parade |
|---|---|
| UART ne répond pas | écho USART d'abord, vérifier le croisement TX/RX et le niveau 3,3 V |
| PA4 chargé par le codec audio | utiliser PA5 (DAC_OUT2) |
| Capture PWM faussée à 0 % / 100 % | détection d'absence de fronts |
| Retard | ordre de coupe ci-dessus |

---

## 8. Structure du dépôt
```
firmware/      projet STM32CubeIDE (interpréteur, pilotes de boucle) + protocol.{h,c}
host/          package Python : liaison série, codec de trames
tests/         suites pytest + marqueurs d'exigences
docs/          PROTOCOL.md, WIRING.md
reports/       rapports HTML / JUnit générés
```

## 9. Exécution
```
pip install pyserial pytest pytest-html
pytest tests/                                            # tests sans carte
pytest tests/ --port COM5 --html=reports/report.html     # avec la carte
```
COM5 est à remplacer par le port du module FT232 sur le PC.
